# Quickstart: validar o agente A2A

Este é o guia para provar, ponta a ponta, que a feature funciona. Os formatos esperados estão em
[contracts/](contracts/README.md), e as regras e transições em [data-model.md](data-model.md). Salvo
indicação, cada cenário parte dos **dois processos recém-iniciados**, porque as reservas de um cenário
mudam o resultado do seguinte.

## Pré-requisitos

- `uv` 0.13 ou superior. O Python 3.10 é baixado pelo uv, conforme os `.python-version`.
- Python 3.10 ou superior no sistema, para o validador e para `scripts/`, que só usam a biblioteca
  padrão.
- Todos os comandos partem da raiz do repo, salvo indicação.

## Preparação (uma vez)

```bash
(cd servidor-mcp && uv sync)
(cd agente && uv sync)            # mcp, starlette, uvicorn, httpx2 e pydantic, travados no uv.lock
```

Gere uma chave para o servidor MCP e reaproveite-a nos restarts (Q11):

```bash
export REQUEST_STATE_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
```

```powershell
$env:REQUEST_STATE_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
```

## Subir os dois processos

Terminal 1, servidor MCP, com o stderr num arquivo para as conferências de log:

```bash
cd servidor-mcp && uv run python -m servidor_mcp 2> ../servidor.log
```

Terminal 2, agente:

```bash
cd agente && uv run python -m agente
```

**Esperado**: o stderr do agente mostra
`central-de-salas agente ouvindo em http://127.0.0.1:7300 (servidor MCP em http://127.0.0.1:7301/mcp)`,
e o processo fica em primeiro plano. A URL do servidor MCP vem de `MCP_URL`, que tem esse valor como
padrão. A porta de escuta vem de `AGENTE_PORT`, com padrão `7300`; ela serve para ensaios numa porta
livre e não muda a URL do card. O agente sobe mesmo com o servidor MCP desligado.

## Ferramenta de ensaio

Os cenários usam `scripts/cenarios_a2a.py`, que só usa a biblioteca padrão. Por padrão ele fala com
`http://127.0.0.1:7300` (`--agente URL` muda) e, no `replay` e no `ciclo-mcp`, com
`http://127.0.0.1:7301/mcp` (`--mcp URL` muda, com o endpoint completo). Cada `SendMessage` leva um
`messageId` novo e `role` `ROLE_USER`, como o validador. A exceção à biblioteca padrão é o `ciclo-mcp`:
ele importa o pacote do agente e roda com o ambiente dele,
`uv run --project agente python scripts/cenarios_a2a.py …`. Os subcomandos são:

| Subcomando | Efeito |
|------------|--------|
| `ciclo-mcp <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]` | o ciclo de pausa e retry direto no servidor MCP, com o cliente MCP do agente e sem o agente no ar: descoberta, chamada, a resposta à pausa lida da entrada padrão (`escolha=<sala>` ou `escolha=recusar`) e o retry numa sessão nova |
| `card` | `GET /.well-known/agent-card.json`, com a comparação campo a campo com o W07 |
| `pedir <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]` | `SendMessage` sem `taskId`, com o texto `reservar sala=… inicio=2026-11-03Thh:mm:00-03:00 fim=… responsavel=…` |
| `enviar <texto> [--task ID] [--context ID] [--traceparent TP]` | `SendMessage` com um texto livre |
| `consultar <task>` | `GetTask` |
| `bruto <corpo> [--header NOME:VALOR ...]` | `POST /a2a` com o corpo exatamente como dado |
| `concorrer <task> <texto>` | duas continuações com o mesmo `taskId`, disparadas ao mesmo tempo |
| `replay` | a sequência do SC-003: W02, W03 e W04 direto ao servidor MCP, com o requestState e a chave reais, e depois W08, W09 e W10 ao agente, com a comparação campo a campo |

Todos imprimem o status HTTP e o corpo JSON. Nas Tasks, imprimem também, em resumo, o `id`, o
`state`, o texto da mensagem de status e o texto do artifact.

## Cenários

### Q1. Agent Card (US1, V21 a V23, SC-002)

1. Com o agente recém-iniciado e o servidor MCP **desligado**, rode `cenarios_a2a.py card`.
2. Suba o servidor MCP, faça um pedido qualquer e rode `card` de novo.
3. Meça a latência pelos dois nomes (FR-001):
   `curl -s -o /dev/null -w "%{time_total}\n" http://localhost:7300/.well-known/agent-card.json`, e o
   mesmo com `127.0.0.1`.

**Esperado**: HTTP 200 e nenhuma divergência com o W07 nas duas buscas, com o mesmo corpo. As duas
medições ficam abaixo de 0,1 s, sem os cerca de 2 s de quando só `127.0.0.1` está em escuta
(research A6).

### Q2. `_meta` completo e headers espelhados (FR-023, FR-024 e SC-004)

Este cenário usa o servidor espião do spike, que é o servidor da feature 001 com uma linha extra por
request (research, Convenções):

```bash
MCP_PORT=7311 servidor-mcp/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/servidor_espiao.py . 2> espiao.log
(cd agente && MCP_URL=http://127.0.0.1:7311/mcp uv run python -m agente)
python3 scripts/cenarios_a2a.py pedir sala-porao 09:00 10:00 Doc
```

**Esperado** em `espiao.log`: três pares de linhas, nesta ordem, cada par com uma linha `mcp method=…`
e uma `espiao …`.

| Request | Linha `mcp` | Linha `espiao` |
|---------|-------------|----------------|
| 1 | `method=tools/list` | `mcp-protocol-version=2026-07-28 mcp-method=tools/list mcp-name=-` |
| 2 | `method=resources/read alvo=politica://uso` | `mcp-method=resources/read mcp-name=politica://uso` |
| 3 | `method=tools/call alvo=reservar_sala` | `mcp-method=tools/call mcp-name=reservar_sala` |

Nas três:

- `meta={"protocolVersion":"2026-07-28","clientInfo":{"name":"agente-central-de-salas","version":"1.0.0"},"clientCapabilities":{"elicitation":{"form":{}}}}`;
- três ids diferentes;
- nenhum `-32020` nem `-32602` de envelope.

### Q3. Reserva livre (US2, V24 a V26)

1. `pedir sala-porao 09:00 10:00 Doc`. **Esperado**:
   - `TASK_STATE_COMPLETED`, com `Reserva res-0003 confirmada na sala-porao.`;
   - um artifact `reserva` com o texto exato
     `{"reserva": "res-0003", "sala": "sala-porao", "inicio": "2026-11-03T09:00:00-03:00", "fim": "2026-11-03T10:00:00-03:00", "responsavel": "Doc", "politica": "2026-11-01"}`;
   - `history` com a mensagem do usuário como foi enviada e a do agente com o mesmo `messageId` da
     mensagem de status;
   - ids com os formatos `task-`, `ctx-`, `msg-` e `art-` seguidos de 12 hex.
2. `consultar <task>`. **Esperado**: a mesma Task, com o mesmo histórico e o mesmo artifact.
3. `pedir sala-aquario 09:00 10:00 Doc`. **Esperado**: outra Task, com `id` e `contextId` novos, e no
   `servidor.log` mais um `tools/list` antes do `tools/call` dela.

### Q4. Falhas da tool (US3, cenários 1 a 3 e 6; V35)

| Pedido | Esperado (`TASK_STATE_FAILED`, sem artifact) |
|--------|-----------------------------------------------|
| `pedir sala-delorean 09:00 10:00 Doc` | `Sala inexistente: sala-delorean` |
| `pedir sala-aquario 07:00 08:00 Doc` | `Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00` |
| `pedir sala-aquario 09:00 12:00 Doc` | `Duracao acima do limite: a politica permite no maximo 2 horas` |
| `pedir sala-aquario 10:00 09:00 Doc` | `Intervalo invalido: fim deve ser posterior a inicio` |
| `pedir sala-mirante 11:00 12:00 A` e depois o mesmo pedido com `B` | o primeiro conclui; o segundo dá `Sem alternativas disponiveis no intervalo`, sem passar por `TASK_STATE_INPUT_REQUIRED` |

Um `consultar` de cada uma devolve o mesmo estado e a mesma mensagem.

### Q5. Falhas da ponte (US3, cenários 4 e 5)

1. `enviar "reservar a garagem amanha cedo"`. **Esperado**: `TASK_STATE_FAILED` com
   `Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>`, e o
   `servidor.log` sem nenhuma linha nova.
2. Pare o servidor MCP e rode `pedir sala-porao 09:00 10:00 Doc`. **Esperado**: `TASK_STATE_FAILED` com
   `Servidor MCP indisponivel` em poucos segundos (cerca de 2 s no Windows, e sempre abaixo de 30 s).
3. Suba o servidor MCP de novo, **sem** reiniciar o agente, e repita o pedido. **Esperado**:
   `TASK_STATE_COMPLETED`.

### Q6. Pausa e retomada (US4, cenários 1 a 5 e 9; V27 a V30)

1. `pedir sala-garagem 14:00 15:00 Marty`. **Esperado**:
   - `TASK_STATE_INPUT_REQUIRED`, com a mensagem exata `alternativas: sala-fusca, sala-mirante`;
   - `artifacts` vazio, e o histórico com duas mensagens.
2. `consultar <task>`. **Esperado**: a mesma Task pausada.
3. Envie com `enviar <texto> --task <task>`, um de cada vez, os textos `escolha=sala-aquario`,
   `escolha=SALA-FUSCA`, `sim`, `escolha=` e
   `reservar sala=sala-porao inicio=2026-11-03T09:00:00-03:00 fim=2026-11-03T10:00:00-03:00 responsavel=Doc`.
   **Esperado**, a cada um:
   - a Task continua em `TASK_STATE_INPUT_REQUIRED`, com a mensagem de status idêntica à do passo 1;
   - o histórico ganha duas mensagens;
   - o `servidor.log` não ganha nenhuma linha.
4. `enviar escolha=sala-fusca --task <task>`. **Esperado**:
   - `TASK_STATE_COMPLETED`, com `Reserva res-0003 confirmada na sala-fusca.`;
   - o artifact em `sala-fusca`, das 14:00 às 15:00, para Marty, com `politica` `2026-11-01`.
5. **Esperado** no `servidor.log`, para essa Task:
   - um `tools/list`, um `resources/read` e dois `tools/call`, todos com ids diferentes;
   - o segundo `tools/call` com `retry=sim`;
   - nenhum `tools/list` depois da pausa.

### Q7. Tasks simultâneas, determinismo e disputa (US4, cenários 6 a 8; V33 e V36)

1. `pedir sala-fusca 16:00 17:00 Lorraine` e `pedir sala-garagem 14:00 15:00 George`. As duas pausam.
   Responda `escolha=sala-mirante` a cada uma. **Esperado**: as duas em `TASK_STATE_COMPLETED`, com ids
   de reserva diferentes, cada uma no intervalo do próprio pedido.
2. Com processos recém-iniciados, faça duas vezes `pedir sala-garagem 14:00 15:00 Marty`, sem
   responder. **Esperado**: as duas Tasks com exatamente a mesma linha de alternativas.
3. Responda `escolha=sala-fusca` à primeira e depois à segunda. **Esperado**: a primeira conclui; a
   segunda termina em `TASK_STATE_FAILED` com `Sala escolhida indisponivel no intervalo`.

### Q8. Recusa (US5; V32)

1. `pedir sala-garagem 14:30 15:30 Biff` e `enviar escolha=recusar --task <task>`. **Esperado**:
   - `TASK_STATE_CANCELED`, com `Reserva recusada: nenhuma sala foi reservada.` e sem artifact;
   - no `servidor.log`, o segundo `tools/call` com `retry=sim`.
2. `pedir sala-fusca 14:30 15:30 Biff`. **Esperado**: `TASK_STATE_COMPLETED`, o que mostra que a recusa
   não reservou nada.

### Q9. Estado terminal e erros JSON-RPC (US6; V31; contracts/erros-jsonrpc.md)

Use as Tasks concluída, cancelada e falha dos cenários anteriores.

| Comando | Esperado |
|---------|----------|
| `enviar escolha=sala-mirante --task <concluida>` (o mesmo para a cancelada e a falha) | `-32004`, `Task em estado terminal nao aceita novas mensagens`, `data` com `UNSUPPORTED_OPERATION`; um `consultar` mostra a Task igual; o `servidor.log` não ganha nenhuma linha |
| `consultar task-000000000000` | `-32001`, `Task nao encontrada`, `data` com `TASK_NOT_FOUND` |
| `enviar escolha=sala-fusca --task task-000000000000` | `-32001`, e nenhuma Task criada |
| `enviar escolha=sala-fusca --task <pausada> --context ctx-000000000000` | `-32602`, `Parametros invalidos: contextId nao corresponde a Task`, e a Task continua pausada |
| `bruto '{nao json'` | `-32700`, `id` `null` |
| `bruto '[]'` | `-32600` |
| `bruto '{"jsonrpc":"2.0","id":1,"method":"message/send","params":{}}'` | `-32601` |
| `bruto '{"jsonrpc":"2.0","id":2,"method":"SendMessage","params":{"message":{"messageId":"m","role":"ROLE_AGENT","parts":[]}}}'` | `-32602`, `Parametros invalidos: message exige …` |
| `bruto '{"jsonrpc":"2.0","id":3,"method":"GetTask","params":{}}'` | `-32602`, `Parametros invalidos: GetTask exige id` |
| `bruto '{"jsonrpc":"2.0","id":4,"method":"GetTask","params":{"id":"x"}}' --header A2A-Version:0.3` | `-32009`, `data` com `VERSION_NOT_SUPPORTED` |
| o mesmo com `--header A2A-Version:1.0` | `-32001` (a versão foi aceita) |

Todas as respostas têm HTTP 200. `curl -X GET http://127.0.0.1:7300/a2a` responde 405.

### Q10. Propagação do traceparent (US7; SC-005)

Use `T=4bf92f3577b34da6a3ce929d0e0e4736`, `S=00f067aa0ba902b7`,
`T2=0af7651916cd43dd8448eb211c80319c` e `S2=b7ad6b7169203331`.

| Passo | Esperado no `servidor.log` |
|-------|----------------------------|
| `pedir sala-porao 09:00 10:00 Doc --traceparent 00-$T-$S-01` | os três requests com `traceparent=00-$T-<span>-01`, três spans diferentes entre si e diferentes de `$S` |
| `pedir sala-garagem 14:00 15:00 Marty --traceparent 00-$T-$S-01`, e depois `enviar escolha=sala-fusca --task <task>` sem header | o retry com `$T` |
| nova pausa com `$T`, e depois `enviar escolha=sala-mirante --task <task> --traceparent 00-$T2-$S2-01` | o retry com `$T2` |
| dois `pedir` sem header | cada Task com um trace-id próprio e novo, o mesmo em todos os requests dela, com flags `01` |
| `pedir … --traceparent 00-$(T maiúsculo)-$S-01`, e também com `ff-$T-$S-01` e `00-000…0-$S-01` | header tratado como ausente: um trace-id novo |
| duas Tasks pausadas, com `$T` e `$T2`, e as duas continuações sem header | cada retry com o trace da própria Task |

O trace-id que o validador imprime na primeira linha também aparece no `servidor.log` (Q14).

### Q11. Restart do servidor MCP entre a pausa e o retry (Verificação de Conformidade, item 8)

1. `pedir sala-garagem 14:00 15:00 Marty`. **Esperado**: a pausa.
2. Pare o servidor MCP (Ctrl+C) e suba de novo **com a mesma** `REQUEST_STATE_SECRET`.
3. `enviar escolha=sala-fusca --task <task>`. **Esperado**: `TASK_STATE_COMPLETED` em `sala-fusca`.
   O `servidor.log` do processo novo mostra o `tools/call` com `retry=sim` e nenhum `tools/list`.

### Q12. Duas continuações ao mesmo tempo (research A7)

Pause uma Task e rode `concorrer <task> escolha=sala-fusca`.

**Esperado**:

- uma resposta `TASK_STATE_COMPLETED` e outra `-32004` com `Task em processamento: consulte o estado com GetTask`;
- no `servidor.log`, um único `tools/call` com `retry=sim` para essa Task.

### Q13. Replay do contrato A2A (SC-003)

Com os dois processos recém-iniciados, rode `cenarios_a2a.py replay`.

**Esperado**:

- W02, W03 e W04 saem como na feature 001;
- W08 responde igual ao contrato, com `alternativas: sala-mirante`;
- W09 responde igual ao contrato;
- W10 responde igual ao contrato, com `Reserva res-0005 confirmada na sala-mirante.` e o artifact do W10.

As únicas divergências relatadas são os ids `task-`, `ctx-`, `msg-` e `art-`.

### Q14. Aceite: validador completo (SC-001 e SC-004 a SC-007)

Com os dois processos recém-iniciados e o stderr do servidor em `servidor.log`:

```bash
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

**Esperado**:

- `PASS 01` a `PASS 36`, com `resumo: 36 passaram, 0 falharam`, e código de saída 0;
- `grep <trace-id impresso> servidor.log` encontra as linhas dos requests das verificações 24, 27 e 30;
- cada Task do agente tem um `tools/list` antes do primeiro `tools/call` dela;
- `grep -c "v1\." servidor.log` dá 0.

Como o agente escuta também em `::1`, a execução pelo nome `localhost` não paga os cerca de 2 s por
request do agente. Os requests ao servidor MCP continuam pagando: ele escuta só em `127.0.0.1`, como
fixou a feature 001.

### Q15. Conformidade do repositório (Verificação de Conformidade, itens 3 a 6)

```bash
git grep -nE 'FR-[0-9]{3}|SC-[0-9]{3}|T[0-9]{3}|V[0-9]{2}\b|W[0-9]{2}\b' -- agente scripts/cenarios_a2a.py   # nada
grep -rnE '^\s*(from|import)\s+servidor_mcp' agente                                                       # nenhum import
grep -A10 '^dependencies' agente/pyproject.toml                                                           # só "=="
git diff --stat 263f17e -- dados exemplos validador                                                       # vazio
```
