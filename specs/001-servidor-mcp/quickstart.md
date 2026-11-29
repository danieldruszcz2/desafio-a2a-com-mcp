# Quickstart: validar o servidor MCP

Este é o guia para provar, ponta a ponta, que a feature funciona. Os formatos esperados estão em
[contracts/](contracts/README.md) e as regras em [data-model.md](data-model.md).

## Pré-requisitos

- `uv` 0.13 ou superior. O Python 3.10 é baixado pelo uv, conforme `servidor-mcp/.python-version`.
- Repositório clonado. Todos os comandos partem da raiz do repo, salvo indicação.

## Preparação (uma vez)

```bash
cd servidor-mcp
uv sync                      # instala mcp, uvicorn e pydantic, mais o pytest do grupo dev
```

Gere a chave do requestState. O valor nunca vai para o repositório nem para o README.

```bash
# bash
export REQUEST_STATE_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```

```powershell
# PowerShell
$env:REQUEST_STATE_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
```

## Subir o servidor

```bash
cd servidor-mcp
uv run python -m servidor_mcp          # padrões: MCP_PORT=7301, MCP_PATH=/mcp
```

**Esperado**: o stderr mostra uma linha de boot com a URL `http://127.0.0.1:7301/mcp`, e o processo
fica em primeiro plano. Para os cenários abaixo, suba um processo novo cada vez que este guia disser
"servidor recém-iniciado".

## Ferramenta de ensaio

Os cenários manuais usam `scripts/cenarios.py`, que só usa a biblioteca padrão. Ele envia requests com o `_meta` completo e os headers
`MCP-Protocol-Version`, `Mcp-Method` e `Mcp-Name`, como o validador. Os subcomandos são:

| Subcomando | Efeito |
|------------|--------|
| `reservar <sala> <hh:mm> <hh:mm> <resp> [--sem-caps]` | `reservar_sala` no dia 2026-11-03 em -03:00. Com `--sem-caps`, envia `clientCapabilities: {}`. Se vier pausa, grava argumentos, chave e requestState num arquivo de pausa no diretório temporário do sistema |
| `retry <n> <sala\|decline\|cancel>` | refaz o pedido da pausa `n` com os mesmos argumentos, `inputResponses` e o requestState gravado |
| `retry-adulterado <n>` | o mesmo retry com o último caractere do requestState trocado |
| `replay` | reenvia W01, W02, W03, W04, W05, a pausa de `sala-fusca` das 16:00 às 17:00 pedida por Jennifer e o W11, substituindo o requestState e a chave pelos reais, e compara campo a campo (SC-002) |

Todos imprimem o status HTTP e o corpo JSON.

## Cenários

### C1. Testes de domínio (Verificação de Conformidade, item 2)

```bash
cd servidor-mcp && uv run pytest
```

**Esperado**: todos passam. Os testes cobrem só a janela (inclusive 08:00 e 20:00 exatos, `Z` e
22:00–00:00), a duração (2 h exatas passa, e 2 h 01 min falha), a sobreposição semiaberta
(intervalos encostados não conflitam) e a ordem das alternativas (capacidade, depois id, no
máximo 3).

### C2. Aceite: validador, verificações 1 a 20 (SC-001)

Com o servidor recém-iniciado e o agente desligado:

```bash
python validador/validar.py --mcp http://localhost:7301 --agente http://localhost:7300
```

**Esperado**: `PASS 01` a `PASS 20`. As verificações 21 a 36 falham por falta do agente, e por isso
o código de saída é 1 nesta feature. A primeira linha imprime o `trace-id` usado em C9.

### C3. Replay do contrato (SC-002)

Com o servidor recém-iniciado: `python3 scripts/cenarios.py replay`.

**Esperado**:

- W01, W02, W04, W05 e W11 coincidem campo a campo.
- W03 coincide, salvo o valor do requestState e a chave do `inputRequests`
  (`servidor_mcp.servidor:escolha_de_sala`).
- W06 coincide em código `-32021`, HTTP 400 e `data`.

### C4. Boot sem chave válida (SC-008, Verificação de Conformidade, item 7)

| Ambiente | Esperado |
|----------|----------|
| sem `REQUEST_STATE_SECRET` | código de saída 1 e stderr com `REQUEST_STATE_SECRET ausente: …`. Nada escuta na 7301 |
| `REQUEST_STATE_SECRET=xyz` | código de saída 1 e `REQUEST_STATE_SECRET invalido: …` |
| `REQUEST_STATE_SECRET` com 62 caracteres hex (31 bytes) | código de saída 1 e `REQUEST_STATE_SECRET curto: … vieram 31` |

Como montar cada ambiente em PowerShell:

- sem a variável: `Remove-Item Env:REQUEST_STATE_SECRET`;
- valor curto: `$env:REQUEST_STATE_SECRET = "ab" * 31`.

### C5. Retry depois de restart (SC-003, Verificação de Conformidade, item 8)

1. Com o servidor recém-iniciado, rode `cenarios.py reservar sala-garagem 14:00 15:00 Marty`.
   **Esperado**: `input_required`, gravado como pausa 1.
2. Pare o servidor (Ctrl+C) e suba de novo **com a mesma** `REQUEST_STATE_SECRET`.
3. Rode `cenarios.py retry 1 sala-fusca`. **Esperado**: `complete`, reserva em `sala-fusca` das
   14:00 às 15:00 para Marty.
4. Repita os passos 1 a 3 trocando a chave no restart. **Esperado** no retry: `-32602`,
   `Invalid or expired requestState`, HTTP 400.

### C6. Expiração (SC-005)

1. Pause duas vezes, gerando as pausas 1 e 2.
2. Rode `retry 1 sala-fusca` em seguida. **Esperado**: `complete`.
3. Espere mais de 10 minutos e rode `retry 2 sala-mirante`. **Esperado**: `-32602`, HTTP 400, e o
   stderr mostra `requestState rejected on tools/call: expired`.

### C7. Adulteração (SC-004)

Depois de uma pausa, rode `retry-adulterado 1`. **Esperado**: `-32602`, HTTP 400, e nada é
reservado. Repita trocando um caractere do meio e um do início: o resultado é o mesmo.

### C8. Sala ofertada que deixou de estar livre (FR-032, US4 cenário 9)

1. Com o servidor recém-iniciado, rode `reservar sala-garagem 14:00 15:00 Marty` duas vezes, o que
   gera as pausas 1 e 2.
2. Rode `retry 1 sala-fusca`. **Esperado**: `complete` em `sala-fusca`.
3. Rode `retry 2 sala-fusca`. **Esperado**: `isError`, `Sala escolhida indisponivel no intervalo`,
   sem nova pausa.
4. Rode `retry 1 sala-fusca` de novo, reapresentando o mesmo estado. **Esperado**: o mesmo
   `isError`.

### C9. Conflito que sumiu no restart (FR-031)

1. Com o servidor recém-iniciado, rode `reservar sala-porao 10:00 11:00 Ocupante`. **Esperado**:
   reserva criada.
2. Rode `reservar sala-porao 10:00 11:00 Doc`. **Esperado**: pausa com
   `["sala-fusca", "sala-garagem", "sala-mirante"]`.
3. Reinicie com a mesma chave. A reserva do Ocupante se perde.
4. Rode `retry <n> sala-garagem`. **Esperado**: `complete` em **`sala-garagem`**, e nunca em
   `sala-porao`.

### C10. Capability só quando pergunta (FR-026, US3 cenário 6)

Rode cada comando abaixo com `--sem-caps`:

| Comando | Esperado |
|---------|----------|
| `reservar sala-porao 09:00 10:00 Doc` | `complete`, reserva criada |
| `reservar sala-delorean 09:00 10:00 Doc` | `isError`, `Sala inexistente: sala-delorean` |
| conflito sem alternativa (`sala-mirante` reservada das 11:00 às 12:00 e pedida de novo) | `isError`, `Sem alternativas disponiveis no intervalo` |
| `reservar sala-garagem 14:00 15:00 Marty` | `-32021`, HTTP 400 |

### C11. Log no stderr (SC-006, FR-036, Verificação de Conformidade, item 8)

Rode o C2 com o stderr do servidor redirecionado para um arquivo:

```bash
uv run python -m servidor_mcp 2> ../servidor.log
```

O stderr deve mostrar:

- o `trace-id` impresso pelo validador: `grep <trace-id> servidor.log` encontra linhas;
- uma linha por request, inclusive os rejeitados das verificações 4 e 5. As linhas seguem o formato
  `mcp method=<m> id=<id> alvo=<name|uri|-> traceparent=<valor|ausente> retry=<sim|nao>`;
- na verificação 16, dois `tools/call` de `reservar_sala` com ids diferentes, o segundo com
  `retry=sim`.

E o stderr não deve mostrar:

- nenhum requestState: `grep -c "v1\." servidor.log` dá 0.

### C12. Conformidade do repositório (Verificação de Conformidade, itens 3 a 6)

```bash
git grep -nE 'FR-[0-9]{3}|SC-[0-9]{3}|T[0-9]{3}' -- servidor-mcp                                  # nada
grep -rnE '^\s*(from|import)\s+agente' servidor-mcp                                               # nenhum import
grep -A10 '^dependencies' servidor-mcp/pyproject.toml                                             # só "=="
git diff --stat 263f17e -- dados exemplos validador                                               # vazio
```
