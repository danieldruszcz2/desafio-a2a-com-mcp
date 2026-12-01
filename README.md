# Central de salas: servidor MCP e agente A2A

## Como rodar

Pré-requisitos:

- [uv](https://docs.astral.sh/uv/) 0.13 ou superior. Ele baixa o Python 3.10 fixado em `servidor-mcp/.python-version` e em `agente/.python-version`.
- Python 3.10 ou superior no sistema, só para o validador e para os scripts de ensaio de `scripts/`.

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

No Git Bash do Windows, o MSYS converte um valor que começa com `/` num caminho do Windows antes de entregá-lo ao Python: `/salas` chega como `C:/Program Files/Git/salas`, e o servidor cai no boot. Lá, prefixe o comando com `MSYS_NO_PATHCONV=1`, ou use o PowerShell:

```bash
MSYS_NO_PATHCONV=1 MCP_PORT=7401 MCP_PATH=/salas uv run python -m servidor_mcp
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

Os corpos de `exemplos/wire/` servem para chamar o servidor direto com `curl`. No retry, porém, a chave do `inputResponses` precisa ser a mesma que veio no `inputRequests` da resposta de conflito. O SDK monta essa chave como `<módulo>:<nome do resolver>`, e este servidor emite `servidor_mcp.servidor:escolha_de_sala`. Os exemplos 04 e 11 trazem `__main__:escolha_de_sala`, porque o servidor que os capturou rodava como script. Com a chave dos exemplos, o servidor não encontra a resposta e faz a pergunta de novo: `input_required`, HTTP 200, sem reserva. Com a chave devolvida pelo servidor, o retry conclui com `resultType` igual a `complete`.

### Agente A2A

Num segundo terminal, a partir da raiz do clone, instale as dependências travadas no `uv.lock` e suba o agente:

```bash
cd agente
uv sync
uv run python -m agente
```

O agente sobe com o servidor MCP no ar ou não, porque só fala com ele quando recebe um pedido. O processo fica em primeiro plano e escreve no stderr:

```text
central-de-salas agente ouvindo em http://127.0.0.1:7300 (servidor MCP em http://127.0.0.1:7301/mcp)
```

Ctrl+C encerra.

| Variável | Padrão | Regra |
|----------|--------|-------|
| `MCP_URL` | `http://127.0.0.1:7301/mcp` | endpoint completo do servidor MCP, com esquema `http` ou `https` e host |
| `AGENTE_PORT` | `7300` | inteiro de 1 a 65535. Muda só a porta de escuta: o Agent Card continua anunciando `http://127.0.0.1:7300/a2a` |

Para usar o servidor do exemplo com `MCP_PORT=7401 MCP_PATH=/salas` e escutar em outra porta, ainda dentro de `agente/`:

```bash
MCP_URL=http://127.0.0.1:7401/salas AGENTE_PORT=7400 uv run python -m agente
```

```powershell
$env:MCP_URL = "http://127.0.0.1:7401/salas"; $env:AGENTE_PORT = "7400"; uv run python -m agente
```

No PowerShell, uma variável definida com `$env:` vale até o terminal ser fechado. `Remove-Item Env:MCP_URL, Env:AGENTE_PORT` volta aos padrões, e o mesmo vale para `MCP_PORT` e `MCP_PATH` no terminal do servidor.

Se a configuração for inválida ou a porta estiver ocupada, o boot escreve uma destas mensagens no stderr e sai com código 1. As duas primeiras saem antes de abrir qualquer porta:

| Situação | Mensagem |
|----------|----------|
| `MCP_URL` sem esquema `http` ou `https`, ou sem host | `MCP_URL invalida: use uma URL http:// ou https:// com host` |
| `AGENTE_PORT` fora da faixa ou não numérica | `AGENTE_PORT invalida: use um numero entre 1 e 65535` |
| a porta já está em uso em `127.0.0.1` | `Nao foi possivel escutar em 127.0.0.1:<porta>: <erro do sistema>` |

O agente escuta em `127.0.0.1` e em `::1`, então `localhost` responde sem espera. Numa máquina sem IPv6 de loopback, ele segue só em `127.0.0.1` e avisa:

```text
Aviso: sem escuta em [::1]:<porta> (<erro do sistema>); clientes que usam localhost podem demorar
```

As Tasks ficam na memória do processo e se perdem quando o agente é reiniciado. O stderr do agente recebe só o boot e as falhas inesperadas, numa linha `Falha inesperada na Task <id>: <tipo da exceção>`. O requestState nunca é escrito.

### Fluxo completo com curl

Com os dois processos recém-iniciados e os valores padrão, este passo a passo percorre o fluxo pelo agente, em bash. Se o validador acabou de rodar, reinicie os dois processos antes: as reservas que ele cria mudam as respostas abaixo, como explicado em [Validador](#validador). Primeiro, defina uma função que envia um corpo JSON-RPC ao agente e formata a resposta. Argumentos extras vão para o `curl`:

```bash
a2a() { curl -s http://127.0.0.1:7300/a2a -H 'Content-Type: application/json' -d "$1" "${@:2}" | python3 -m json.tool; }
```

1. O Agent Card:

   ```bash
   curl -s http://127.0.0.1:7300/.well-known/agent-card.json | python3 -m json.tool
   ```

   Esperado: o card `Central de Salas`, com a skill `reservar-sala` e a interface `http://127.0.0.1:7300/a2a`, `JSONRPC`, versão `1.0`.

2. O pedido de uma sala ocupada, com o header `traceparent` opcional:

   ```bash
   a2a '{"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{"messageId":"msg-000000000001","role":"ROLE_USER","parts":[{"text":"reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Marty"}]}}}' \
     -H 'traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01'
   ```

   Esperado: a Task em `TASK_STATE_INPUT_REQUIRED`, com a mensagem de status `alternativas: sala-fusca, sala-mirante` e `artifacts` vazio. Copie o `id` da Task, no formato `task-` seguido de 12 caracteres hexadecimais. No stderr do servidor MCP, os três requests dessa Task (`tools/list`, `resources/read` e `tools/call`) trazem o trace-id `4bf92f3577b34da6a3ce929d0e0e4736`, cada um com um span novo. Sem o header, o agente gera um trace-id para a Task.

3. A escolha, como continuação da mesma Task. Troque `<taskId>` pelo id copiado:

   ```bash
   a2a '{"jsonrpc":"2.0","id":2,"method":"SendMessage","params":{"message":{"messageId":"msg-000000000002","role":"ROLE_USER","taskId":"<taskId>","parts":[{"text":"escolha=sala-mirante"}]}}}'
   ```

   Esperado: `TASK_STATE_COMPLETED`, com `Reserva res-0003 confirmada na sala-mirante.` e um artifact `reserva` com o texto `{"reserva": "res-0003", "sala": "sala-mirante", "inicio": "2026-11-03T14:00:00-03:00", "fim": "2026-11-03T15:00:00-03:00", "responsavel": "Marty", "politica": "2026-11-01"}`. No stderr do servidor aparece só mais um `tools/call`, com id novo, `retry=sim` e o mesmo trace-id, sem `tools/list` nem `resources/read`.

   Uma resposta que não seja `escolha=` seguido de uma das alternativas, ou `escolha=recusar`, mantém a Task pausada com a mesma pergunta, sem request ao servidor MCP.

4. O mesmo pedido de novo, que agora tem uma alternativa só:

   ```bash
   a2a '{"jsonrpc":"2.0","id":3,"method":"SendMessage","params":{"message":{"messageId":"msg-000000000003","role":"ROLE_USER","parts":[{"text":"reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Marty"}]}}}'
   ```

   Esperado: uma Task nova em `TASK_STATE_INPUT_REQUIRED`, com `alternativas: sala-fusca`, porque a `sala-mirante` foi reservada no passo 3. Com o id dessa Task, recuse:

   ```bash
   a2a '{"jsonrpc":"2.0","id":4,"method":"SendMessage","params":{"message":{"messageId":"msg-000000000004","role":"ROLE_USER","taskId":"<taskId>","parts":[{"text":"escolha=recusar"}]}}}'
   ```

   Esperado: `TASK_STATE_CANCELED`, com `Reserva recusada: nenhuma sala foi reservada.` e sem artifact.

5. Uma sala que não existe:

   ```bash
   a2a '{"jsonrpc":"2.0","id":5,"method":"SendMessage","params":{"message":{"messageId":"msg-000000000005","role":"ROLE_USER","parts":[{"text":"reservar sala=sala-inexistente inicio=2026-11-03T09:00:00-03:00 fim=2026-11-03T10:00:00-03:00 responsavel=Doc"}]}}}'
   ```

   Esperado: `TASK_STATE_FAILED`, com o texto da tool sem alteração: `Sala inexistente: sala-inexistente`.

6. A consulta de uma Task, com o id da Task do passo 3:

   ```bash
   a2a '{"jsonrpc":"2.0","id":6,"method":"GetTask","params":{"id":"<taskId>"}}'
   ```

   Esperado: a mesma Task em `TASK_STATE_COMPLETED`, com o mesmo histórico e o mesmo artifact. Uma nova mensagem para essa Task recebe o erro `-32004`, porque o estado é terminal, e um id desconhecido recebe `-32001` `Task nao encontrada`.

### Testes de domínio

```bash
cd servidor-mcp && uv run pytest
```

Os testes cobrem as regras puras: a janela de 08:00 a 20:00 em -03:00, a duração máxima de 2 horas, a sobreposição de intervalos semiabertos e a ordem das alternativas.

### Validador

Em outro terminal, a partir da raiz do clone, com os dois processos recém-iniciados:

```bash
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

O validador cria reservas, e elas ficam só na memória do servidor MCP. Por isso, suba os dois processos de novo antes de cada rodada.

- Com os dois processos recém-iniciados, as 36 verificações passam e o validador termina com código 0.
- Com só o servidor MCP no ar, passam as verificações 1 a 20. As verificações 21 a 36 dependem do agente e falham, e o código de saída é 1.
- No Windows, `localhost` pode resolver primeiro para `::1`. O agente também escuta em `::1` e responde na hora. O servidor MCP escuta só em `127.0.0.1`, então cada request do validador direto a ele espera cerca de 2 segundos pelo fallback. A rodada passa assim mesmo, só fica mais lenta.

Reinicie os dois processos também depois do validador, antes de seguir para o [fluxo completo com curl](#fluxo-completo-com-curl) ou para qualquer pedido manual. Ao fim de uma rodada, a `sala-fusca` e a `sala-mirante` ficam ocupadas das 14h às 15h de 2026-11-03. Nesse estado, o pedido da `sala-garagem` nesse horário não tem alternativa, e a Task termina em `TASK_STATE_FAILED` com `Sem alternativas disponiveis no intervalo`, em vez de pausar com `alternativas: sala-fusca, sala-mirante`. É a regra do servidor funcionando sobre as reservas que o validador deixou, e não uma falha da ponte.

Com os processos em outras portas, passe as mesmas ao validador em `--agente` e `--mcp`, e o caminho em `--caminho-mcp` se `MCP_PATH` mudou. No Git Bash do Windows, o `--caminho-mcp` também precisa do prefixo `MSYS_NO_PATHCONV=1`, pelo mesmo motivo do servidor.

## Onde a ponte acontece

Um `SendMessage` sem `taskId` cria a Task e abre o primeiro turno: uma sessão MCP nova faz `tools/list`, `resources/read` da política e o `tools/call` de `reservar_sala`. Quando o servidor responde `input_required`, a Task pausa, a sessão fecha e o `SendMessage` responde com a pergunta. Nada fica esperando: a pendência vive só na Task. Quando o cliente A2A responde com o mesmo `taskId`, a ponte confere a escolha e, se ela vale, repete o `tools/call` numa sessão nova, com id novo, a resposta e o requestState guardado. Os pontos, no código:

- **O `input_required` vira `TASK_STATE_INPUT_REQUIRED`**: `agente/agente/ponte.py`, função `pausar`. Antes dela, `_traduzir` recebe o `InputRequiredResult` cru do `tools/call`, e `_pendencia` confere que ele é uma única elicitation por formulário, com um `enum` (ou um `const`) de salas. `pausar` guarda na Task a pendência, com o requestState como veio, a chave do `inputRequests`, as alternativas na ordem recebida e os argumentos do pedido. Em seguida, responde `alternativas: sala-fusca, sala-mirante`. A mensagem da elicitation, a chave e o requestState não vão ao wire A2A nem ao log.
- **A continuação**: `agente/agente/ponte.py`, funções `receber_resposta` e `retomar`, chamadas por `_continuar`, em `agente/agente/a2a.py`. `receber_resposta` confere a resposta contra a pendência, sem `await`. Se a resposta está fora do formato ou fora das alternativas, a pausa se repete com o mesmo texto, sem request MCP. Se ela vale, a Task passa a `TASK_STATE_WORKING`. `retomar` monta o `inputResponses`, com `accept` e a sala escolhida, ou `decline` na recusa, e dispara o retry com os argumentos e o requestState da pendência.
- **O requestState volta ao servidor**: `agente/agente/cliente_mcp.py`, função `chamar`. O retry é o mesmo `tools/call`, com o `inputResponses` e o `requestState` sem alteração, enviado por `send_request`. O id sai do contador do processo, por `DespachanteComIds`, e por isso é diferente do id do `tools/call` que pausou. Nenhum callback de elicitation é instalado. `SessaoAgente` anuncia a capability de formulário sem callback, e por isso nada no processo responde à pergunta sozinho: o `input_required` volta como valor para a ponte.
- **O estado das Tasks**: `agente/agente/tarefas.py`. As Tasks ficam no `dict` `_TAREFAS` do processo. A `Pendencia`, com `request_state`, `chave`, `alternativas` e `argumentos`, é um campo da `Tarefa` e é descartada quando a Task chega a um estado terminal.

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

### Estado das Tasks no agente

As Tasks ficam em memória, no `dict` de `agente/agente/tarefas.py`, sem banco e sem arquivo. Um restart do agente perde todas, inclusive as pausadas, e um `GetTask` depois disso recebe `-32001`.

O agente trata o requestState como opaco. Ele fica só na pendência da Task e volta ao servidor sem alteração. Nunca é aberto, escrito no log ou devolvido ao cliente A2A.

Não há limpeza de Tasks pausadas que nunca recebem resposta: elas ficam até o restart. O requestState delas expira no servidor em 10 minutos, então uma escolha tardia termina em `TASK_STATE_FAILED` com `Erro do servidor MCP: -32602`.

### Uma sessão MCP por turno da Task

Cada turno da Task, seja a abertura ou uma continuação aceita, abre o transporte Streamable HTTP e um `ClientSession`, faz os seus requests e fecha os dois. Nenhum objeto cliente sobrevive à pausa.

Os ids de JSON-RPC saem de um contador único do processo. Um despachante derivado do `JSONRPCDispatcher` passa cada id ao SDK pela opção pública `request_id`. Sem ele, cada sessão nova começaria do id 1, e o retry repetiria o id do `tools/list` da própria Task.

As alternativas caíram por causa da falha de conexão. No SDK, uma queda do transporte derruba a sessão, e ela não volta mais:

- uma sessão para o processo inteiro cairia para todas as Tasks na primeira queda do servidor, e reabri-la faria os ids recomeçarem;
- uma sessão por Task teria de ficar viva durante a pausa, por tempo indeterminado, e a unicidade dos ids passaria a depender desse objeto vivo.

Com uma sessão por turno, a falha fica presa ao turno, e o turno seguinte funciona assim que o servidor volta. Um restart do servidor entre a pausa e o retry não exige nada do agente.

A revisão do protocolo, `2026-07-28`, é fixada localmente com o `adopt` do SDK, sem `server/discover`. Assim, abrir a sessão não gera tráfego, e o agente sobe com o servidor desligado. O SDK carimba `protocolVersion`, `clientInfo` e `clientCapabilities` no `_meta` de cada request, e o agente só acrescenta o `traceparent`.

### O `tools/call` vai por `send_request`

O `call_tool` do `ClientSession` valida o resultado contra o output schema da tool. Numa sessão que ainda não listou as tools, ele faz para isso um `tools/list` extra, sem `traceparent`. Como o retry vai numa sessão nova, isso repetiria a descoberta depois da pausa.

Por isso, o `tools/call` vai pelo `send_request` público, com um `TypeAdapter` de `CallToolResult | InputRequiredResult`. Ele aplica o mesmo carimbo, o mesmo timeout e a mesma validação de tipo. A ponte confere os campos do `structuredContent` que usa.

### Limitações do SDK

Duas limitações do `mcp==2.3.0` afetam o agente. Nenhuma foi contornada reescrevendo o protocolo, e a evidência de cada uma é reproduzível com o spike do cliente. Com `uv sync` feito em `servidor-mcp/` e em `agente/`, a partir da raiz:

```bash
agente/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/spike_cliente.py .
```

No Linux e no macOS, o interpretador é `agente/.venv/bin/python`. O spike sobe o servidor MCP na porta 7311, com uma chave de teste gerada a cada execução, e imprime uma linha por caso. A saída de referência está em `specs/002-agente-a2a/spike/saida.txt`.

**A capability de elicitation só vem com um callback que responde sozinho.** O agente precisa anunciar `{"elicitation": {"form": {}}}`, porque sem ela o servidor recusa o conflito com `-32021`. Ao mesmo tempo, precisa receber o `input_required` cru, para devolver a pergunta ao cliente A2A. O `ClientSession` não tem parâmetro para as duas coisas juntas. Ele só anuncia elicitation quando recebe um `elicitation_callback`, e então anuncia `form` e `url`. Trecho de `_build_capabilities`, em `mcp/client/session.py`:

```python
elicitation = (
    types.ElicitationCapability(form=types.FormElicitationCapability(), url=types.UrlElicitationCapability())
    if self._elicitation_callback is not _default_elicitation_callback
    else None
)
```

Um callback é justamente o que responderia à pergunta sem o cliente A2A. Pôr a capability no `_meta` do request também não adianta, porque o carimbo do SDK sobrescreve a chave. Os casos na saída de referência:

| Linha de `saida.txt` | Caso | Resultado |
|----------------------|------|-----------|
| 2 | `ClientSession` com callback | `{"elicitation": {"form": {}, "url": {}}}` |
| 3 | `ClientSession` sem callback | `{}` |
| 4 | conflito pedido sem a capability | `-32021`, com `requiredCapabilities` igual a `{"elicitation": {"form": {}}}` |
| 5 | capability posta no `_meta` pelo chamador | `{}` |
| 14 | a subclasse do agente | `{"elicitation": {"form": {}}}` |
| 29 | `mcp.Client` com callback | o callback chamado uma vez e a reserva concluída na sala que ele escolheu |

O contorno é `SessaoAgente`, uma subclasse do `ClientSession` que sobrescreve `_build_capabilities` e devolve só `form`. Ela não reescreve o wire: o SDK continua montando o `_meta` e os headers, e a subclasse só restringe o que ele anuncia. O risco é o método ser privado e mudar numa versão futura. A mitigação é a versão travada no `pyproject.toml` e no `uv.lock`, e o validador, cujas verificações da pausa falham se a capability sumir.

**Respostas fora do JSON-RPC viram códigos fabricados pelo SDK.** Quando o servidor devolve HTTP 400 ou maior sem corpo JSON-RPC, o transporte Streamable HTTP do SDK entrega ao agente um erro JSON-RPC `-32603`. Quando o content-type não é JSON nem SSE, entrega um `-32600`. Os dois chegam iguais a um erro real do servidor. Trechos de `mcp/client/streamable_http.py`:

```python
error_data = ErrorData(code=INTERNAL_ERROR, message="Server returned an error response")
```

```python
error_data = ErrorData(code=INVALID_REQUEST, message=f"Unexpected content type: {content_type}")
```

Nesses dois casos, a Task termina com `Erro do servidor MCP: -32603` ou `Erro do servidor MCP: -32600`, e não com `Resposta inesperada do servidor MCP`. Os únicos casos fora do contrato que o agente reconhece são o corpo que não é JSON, que o SDK sinaliza com `-32700`, e o resultado que não cabe nos tipos do SDK. Distinguir os outros exigiria ler a resposta HTTP por fora do SDK, isto é, reimplementar o transporte. Na saída de referência, contra um servidor de teste:

| Linha de `saida.txt` | Resposta do servidor de teste | O que o SDK entrega |
|----------------------|-------------------------------|---------------------|
| 94 | HTTP 200 com corpo que não é JSON | `MCPError` `-32700` |
| 95 | HTTP 500 com HTML | `MCPError` `-32603` |
| 96 | HTTP 200 com `text/plain` | `MCPError` `-32600` |
| 97 | resultado com `resultType` desconhecido | `ValidationError` do pydantic |

### Falhas do servidor MCP

- Cada request MCP tem timeout de 5 segundos, pelo `read_timeout_seconds` do `ClientSession`. A abertura faz no máximo três requests, então o pior caso fica em 15 segundos, abaixo dos 30 que o validador espera por resposta. Os padrões do cliente HTTP do SDK, de 30 e 300 segundos, seriam longos demais.
- Timeout, conexão recusada e conexão fechada terminam a Task em `TASK_STATE_FAILED`, com `Servidor MCP indisponivel`. Com o servidor desligado, isso leva cerca de 2 segundos no Windows, o tempo que o sistema leva para recusar a conexão no loopback.
- Não há retry automático, porque ele esconderia a falha que a Task precisa mostrar. O pedido seguinte abre uma sessão nova e funciona assim que o servidor volta, sem reiniciar o agente.
- Um erro JSON-RPC do servidor aparece como `Erro do servidor MCP: <código>`, só com o código. A mensagem e o `data` do servidor não chegam ao cliente A2A.
- Um resultado com `isError` passa o texto da tool sem alteração, como `Sala inexistente: sala-inexistente`.
- Sem `reservar_sala` no `tools/list`, a Task falha com `Ferramenta reservar_sala indisponivel no servidor MCP`.
- Qualquer outra resposta fora do contrato termina em `Resposta inesperada do servidor MCP`. É o caso de uma pausa em modo URL, de mais de uma pergunta ou de uma política sem a linha `versao:`. Uma exceção não prevista também termina assim, com uma linha no stderr. Nenhuma Task fica presa em `TASK_STATE_WORKING`.

### Erros do A2A

O `/a2a` responde HTTP 200 a todo `POST`, com o resultado ou o erro JSON-RPC no corpo. O binding JSON-RPC do A2A 1.0 não fixa um status HTTP para erros. O mapeamento para 404 e 400 é do binding HTTP+JSON, que o agente não implementa.

Os erros próprios do A2A levam `data` com um `google.rpc.ErrorInfo`, com o `reason` da tabela e o `domain` `a2a-protocol.org`:

| Código | Quando | `reason` |
|--------|--------|----------|
| `-32001` | `taskId` ou `id` de uma Task que não existe | `TASK_NOT_FOUND` |
| `-32004` | mensagem para uma Task em estado terminal ou ainda em processamento | `UNSUPPORTED_OPERATION` |
| `-32009` | header `A2A-Version` com versão diferente de `1.0` | `VERSION_NOT_SUPPORTED` |

Os erros padrão do JSON-RPC, `-32700`, `-32600`, `-32601` e `-32602`, saem sem `data`. Um `contextId` que não corresponde ao da Task recebe `-32602`, e a Task não muda.

Há um desvio registrado: um `A2A-Version` ausente ou vazio é atendido como `1.0`. A especificação do A2A 1.0 manda ler o header vazio como `0.3` e não diz nada sobre o header ausente. O validador não envia o header, e o agente só fala a `1.0`.

### Duas continuações ao mesmo tempo

O próprio estado da Task faz o papel da trava. Os handlers são `async def` e rodam todos no laço do asyncio. Entre ler o corpo, conferir que a Task está em `TASK_STATE_INPUT_REQUIRED` e passá-la a `TASK_STATE_WORKING` não há nenhum `await`, então esse trecho nunca se intercala com outro request.

A segunda continuação encontra `TASK_STATE_WORKING` e recebe `-32004`, com `Task em processamento: consulte o estado com GetTask`. Ela não dispara um segundo retry com o mesmo requestState. Um `asyncio.Lock` por Task faria a segunda esperar a primeira só para receber o mesmo erro, e criaria uma segunda fonte de verdade ao lado do estado.

### Trace W3C

- O header `traceparent` é validado pelas regras do W3C Trace Context: hexadecimal minúsculo, tamanho exato na versão `00`, e versão `ff`, trace-id zerado ou span-id zerado recusados. Um header inválido conta como ausente, e mais de um header também.
- Uma Task nova guarda o trace-id do header ou gera um novo, com `secrets`. Numa continuação, um header válido substitui o trace guardado, e sem header vale o da Task. Como o trace vive na Task, duas Tasks pausadas nunca trocam de trace.
- Cada request MCP leva um span novo, nunca zerado e nunca igual ao span recebido. Das flags, só o bit `sampled` é repassado, porque o W3C manda zerar os outros. O que sai é sempre a versão `00`, e o `tracestate` não é lido.
- Não há OpenTelemetry: o agente só repassa o contexto no `_meta`. A injeção OpenTelemetry do SDK não faz nada sem um SDK OpenTelemetry configurado. Se houvesse um, ela sobrescreveria o `traceparent` do agente.

### Escuta e porta

O agente cria dois sockets na mesma porta:

- `127.0.0.1`, obrigatório, porque é o endereço do card;
- `::1`, opcional, porque no Windows `localhost` resolve primeiro para `::1`. Só com `127.0.0.1`, cada request por `localhost` esperaria cerca de 2 segundos.

Escutar em `::` foi descartado porque abriria todas as interfaces, e `localhost` como host porque dependeria do resolver. O `SO_REUSEADDR` só é ligado fora do Windows: no Windows, ele deixaria outro processo escutar na mesma porta.

O card é fixo e anuncia `http://127.0.0.1:7300/a2a`. `AGENTE_PORT` muda só a porta de escuta, para ensaios numa porta livre.

## Saída do validador

Execução nova, com os dois processos recém-iniciados nos valores padrão, a partir da raiz do clone. O validador terminou com código 0.

```bash
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

```text
trace-id desta execucao: 29c9e647133b0326073552746f61f781
procure esse valor no stderr do servidor MCP para conferir a propagacao do traceparent.

PASS 01 tools/list traz as tres tools
PASS 02 toda tool tem inputSchema de objeto
PASS 03 listar_salas devolve structuredContent e o mesmo JSON em texto
PASS 04 _meta sem protocolVersion devolve -32602 e HTTP 400
PASS 05 _meta sem clientCapabilities devolve -32602 e HTTP 400
PASS 06 tool inexistente e recusada, por -32602 ou por isError
PASS 07 resources/read de politica://uso devolve a politica
PASS 08 resources/read de URI inexistente devolve -32602
PASS 09 sala inexistente devolve isError com a mensagem exata
PASS 10 fora da janela devolve isError com a mensagem exata
PASS 11 duracao acima de 2h devolve isError com a mensagem exata
PASS 12 intervalo invertido devolve isError com a mensagem exata
PASS 13 conflito devolve input_required com inputRequests e requestState
PASS 14 a elicitation e form mode e oferece as alternativas na ordem certa
PASS 15 conflito sem a capability elicitation devolve -32021 e HTTP 400
PASS 16 retry com inputResponses e requestState conclui a reserva
PASS 17 requestState adulterado e rejeitado com -32602
PASS 18 argumentos adulterados no retry nao tomam efeito
PASS 19 recusa conclui sem reservar e sem isError
PASS 20 conflito sem alternativa possivel devolve isError com a mensagem exata

PASS 21 agent card responde 200 no well-known com JSON
PASS 22 o card declara a interface JSON-RPC com url e versao 1.0
PASS 23 o card declara a skill reservar-sala
PASS 24 SendMessage com sala livre conclui a Task
PASS 25 o artifact chama reserva e traz a versao da politica
PASS 26 GetTask devolve id, contextId e estado corrente
PASS 27 SendMessage com sala ocupada pausa a Task
PASS 28 a Task pausada lista as alternativas na ordem certa
PASS 29 escolha fora do enum mantem a Task pausada
PASS 30 a continuacao conclui a Task na sala escolhida
PASS 31 SendMessage em Task terminal e recusado
PASS 32 a recusa termina a Task em CANCELED
PASS 33 duas Tasks pausadas ao mesmo tempo concluem cada uma com a sua reserva
PASS 34 nenhuma resposta A2A carrega o requestState
PASS 35 sala inexistente termina a Task em FAILED com a mensagem da tool
PASS 36 o agente e deterministico: o mesmo pedido produz a mesma pausa

resumo: 36 passaram, 0 falharam, de 36 verificacoes
```
