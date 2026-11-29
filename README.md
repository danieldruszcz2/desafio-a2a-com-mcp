# Central de salas: servidor MCP e agente A2A

## Como rodar

Pré-requisitos:

- [uv](https://docs.astral.sh/uv/) 0.13 ou superior. Ele baixa o Python 3.10 fixado em `servidor-mcp/.python-version`.
- Python 3.10 ou superior no sistema, só para o validador, que não tem dependências externas.

Os comandos estão em bash e partem da raiz do clone. Onde há variável de ambiente, o equivalente em PowerShell vem logo abaixo.

### Servidor MCP

Instale as dependências travadas no `uv.lock`:

```bash
cd servidor-mcp
uv sync
```

Gere a chave que sela o requestState: 32 bytes aleatórios em hexadecimal. Gere um valor seu e não o grave em nenhum arquivo do repositório.

```bash
export REQUEST_STATE_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
```

```powershell
$env:REQUEST_STATE_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
```

Suba o servidor, ainda dentro de `servidor-mcp/`:

```bash
uv run python -m servidor_mcp
```

O processo fica em primeiro plano e escreve no stderr `central-de-salas ouvindo em http://127.0.0.1:7301/mcp`. Ctrl+C encerra. Um requestState emitido antes de um restart continua válido se o servidor subir de novo com a mesma `REQUEST_STATE_SECRET`.

| Variável | Padrão | Regra |
|----------|--------|-------|
| `REQUEST_STATE_SECRET` | nenhum, é obrigatória | hexadecimal, com pelo menos 32 bytes depois de decodificada |
| `MCP_PORT` | `7301` | inteiro de 1 a 65535 |
| `MCP_PATH` | `/mcp` | caminho do endpoint Streamable HTTP |

O servidor escuta só em `127.0.0.1`. O validador espera os valores padrão de porta e caminho. Para mudar os dois, por exemplo:

```bash
MCP_PORT=7401 MCP_PATH=/salas uv run python -m servidor_mcp
```

```powershell
$env:MCP_PORT = "7401"; $env:MCP_PATH = "/salas"; uv run python -m servidor_mcp
```

Se a configuração for inválida, o boot escreve uma destas mensagens no stderr e sai com código 1, antes de abrir a porta:

| Situação | Mensagem |
|----------|----------|
| `REQUEST_STATE_SECRET` ausente ou vazia | `REQUEST_STATE_SECRET ausente: gere 32 bytes aleatorios em hexadecimal (64 caracteres) e exporte a variavel` |
| valor que não é hexadecimal | `REQUEST_STATE_SECRET invalido: o valor precisa ser hexadecimal` |
| menos de 32 bytes | `REQUEST_STATE_SECRET curto: sao exigidos pelo menos 32 bytes (64 caracteres hex), vieram <n>` |
| `MCP_PORT` fora da faixa ou não numérica | `MCP_PORT invalida: use um numero entre 1 e 65535` |

Com o servidor no ar, cada `POST` recebido vira uma linha no stderr, inclusive os requests que o SDK rejeita:

```text
mcp method=<método> id=<id> alvo=<tool ou uri> traceparent=<valor|ausente> retry=<sim|nao>
```

`retry=sim` indica que o request trouxe um requestState. O valor do requestState nunca é escrito no log.

### Testes de domínio

```bash
cd servidor-mcp && uv run pytest
```

Os testes cobrem as regras puras: a janela de 08:00 a 20:00 em -03:00, a duração máxima de 2 horas, a sobreposição de intervalos semiabertos e a ordem das alternativas.

### Validador

Em outro terminal, a partir da raiz do clone, com um servidor recém-iniciado:

```bash
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

O validador cria reservas, e elas ficam só na memória do processo. Por isso, suba um servidor novo antes de cada rodada.

Enquanto só o servidor MCP estiver no ar, passam as verificações 1 a 20. As verificações 21 a 36 dependem do agente A2A e falham, e o validador termina com código 1.

No Windows, `localhost` pode resolver primeiro para `::1`. Como o servidor escuta só em `127.0.0.1`, cada request espera cerca de 2 segundos pelo fallback. A rodada passa assim mesmo, só fica mais lenta.

## Onde a ponte acontece

## Decisões técnicas

### Proteção do requestState

O requestState é selado pelo `RequestStateSecurity` do próprio SDK (`mcp==2.3.0`), configurado em `criar_servidor`, em `servidor-mcp/servidor_mcp/servidor.py`:

- A chave vem de `REQUEST_STATE_SECRET`, decodificada de hexadecimal. O SDK deriva dela, por HKDF-SHA256, a chave de AES-256-GCM. Não há segredo no código, e sem uma chave válida o servidor não sobe.
- O estado é cifrado, e não só assinado. O cliente não consegue ler o conteúdo, e qualquer caractere trocado invalida a tag de autenticação.
- O estado fica ligado à tool e a um digest dos argumentos. Um retry com outro argumento, ou com um estado adulterado, expirado ou selado com outra chave, recebe sempre a mesma resposta: `-32602` `Invalid or expired requestState`, com HTTP 400. O motivo real aparece só no stderr do servidor, por exemplo `requestState rejected on tools/call: expired`.

A lista de alternativas oferecidas na pausa é selada junto. O SDK roda o resolver de novo no retry, e se ele recalculasse o conflito a pergunta do retry poderia mudar: a sala pedida pode ter sido liberada por um restart, ou uma alternativa pode ter sido ocupada nesse meio tempo. Para evitar isso, o middleware `selar_ofertadas` trabalha por dentro do boundary do SDK:

- na saída de um `input_required`, troca o requestState por `{"sdk": <estado do SDK>, "ofertadas": [...]}`, e o SDK sela esse texto;
- na entrada do retry, já verificado pelo SDK, separa os dois campos e devolve ao SDK o estado dele intacto.

Com a lista selada, o resolver `escolha_de_sala` refaz exatamente a mesma pergunta, e o SDK valida a escolha contra o `enum` que o cliente recebeu. Só a tool confere se a sala escolhida continua livre. Se ela tiver sido ocupada, a resposta é `Sala escolhida indisponivel no intervalo`, sem nova pausa. A reserva vai sempre para a sala escolhida, e nunca para a sala pedida originalmente.

O servidor não guarda nada entre a pausa e o retry. A lista de alternativas fica numa `ContextVar` que vale só durante o request, e tudo o que o retry precisa viaja no requestState.

### Validade e restart

- O requestState vale 10 minutos (`RequestStateSecurity(keys=[chave], ttl=600)`). Depois disso, o retry recebe `-32602`.
- Ele sobrevive a um restart do servidor, desde que a chave seja a mesma: a derivação é determinística e não usa nada do processo. Sem uma chave configurada, o SDK geraria uma aleatória no boot, e todo estado emitido antes do restart seria rejeitado. Por isso a chave sempre vem do ambiente. Com outra chave, o retry recebe `-32602`.
- As reservas ficam em memória. Elas são carregadas de `dados/` no boot, e os arquivos nunca são escritos. Depois de um restart, o estado volta ao dos arquivos, e um retry válido confere a sala escolhida contra esse estado atual.

### Capability de elicitation só quando há pergunta

O SDK exige `elicitation.form` em `io.modelcontextprotocol/clientCapabilities` apenas quando o resolver vai de fato perguntar. A reserva em intervalo livre, os erros de validação (sala inexistente, data, janela e duração) e o conflito sem alternativa funcionam com `clientCapabilities: {}`. Um conflito com alternativas, vindo de um cliente sem a capability, recebe `-32021` com HTTP 400 e `data.requiredCapabilities` igual a `{"elicitation": {"form": {}}}`. O servidor não tem checagem própria para isso: o comportamento é o do SDK.

### Risco aceito: middleware provisório do SDK

`selar_ofertadas` usa a API de middleware do `MCPServer`, que o SDK marca como provisória: "Provisional - the signature may change in a 2.x minor release" (`mcp/server/mcpserver/server.py`). É um ponto de extensão documentado, que roda por dentro do boundary do requestState e não reescreve o protocolo. O risco é a assinatura mudar numa versão 2.x futura. A mitigação é a versão travada, `mcp==2.3.0` no `pyproject.toml` e no `uv.lock`, e o validador, que exercita a pausa e o retry.

## Saída do validador
