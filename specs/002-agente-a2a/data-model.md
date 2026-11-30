# Data Model: Agente A2A da central de salas

Todo o estado do agente vive em memória, no processo, e se perde no restart (FR-015). Não há entidade
de domínio: sala, reserva e política são do servidor MCP (princípio II). As entidades abaixo são de
protocolo, as Tasks e o que elas guardam entre a pausa e o retry. O formato de wire de cada uma está no
W07 ao W10, e este documento só referencia esse formato.

## Agent Card (`a2a.py`)

É uma constante `dict` com o conteúdo do W07, campo a campo, servida por
`GET /.well-known/agent-card.json`. Não depende de nenhuma Task nem do servidor MCP (FR-004 e FR-005).
Os textos do card são dados de identidade e não mensagens de erro, por isso ficam junto da rota e não
em `mensagens.py`.

## Task (`tarefas.py`)

### Campos

| Campo | Tipo | Regra |
|-------|------|-------|
| `id` | `str` | `task-` mais 12 hex minúsculos (`secrets.token_hex(6)`), gerado de novo se já existir no store (FR-008) |
| `context_id` | `str` | `ctx-` mais 12 hex, gerado pelo agente. O `contextId` que o cliente envia numa mensagem nova é ignorado |
| `estado` | `str` | uma das constantes de [Estados](#estados) |
| `historico` | `list[dict]` | mensagens em forma de wire, na ordem em que entraram |
| `mensagem_status` | `dict \| None` | a última mensagem do agente em `TASK_STATE_INPUT_REQUIRED` e nos terminais (o mesmo objeto do histórico, com o mesmo `messageId`); `None` em `TASK_STATE_SUBMITTED` e `TASK_STATE_WORKING` (FR-012) |
| `artifacts` | `list[dict]` | vazia até `TASK_STATE_COMPLETED`; então com um único artifact `reserva` |
| `pedido` | `Pedido \| None` | o pedido interpretado; `None` quando o texto está fora do formato |
| `trace` | `Trace` | o contexto de trace corrente da Task (FR-040) |
| `versao_politica` | `str \| None` | lida do resource no turno de abertura (FR-022); usada no artifact, mesmo que a tool devolva outra |
| `pendencia` | `Pendencia \| None` | só em `TASK_STATE_INPUT_REQUIRED`; descartada nos terminais (FR-037) |

Nunca vão ao wire, e nunca ao log: `pedido`, `trace`, `versao_politica` e `pendencia` (FR-038).

### Serialização (`para_wire`)

Para o `SendMessage` e o `GetTask`, a Task vira
`{"id", "contextId", "status": {"state"[, "message"]}, "history", "artifacts"}`, nessa ordem e com
`history` e `artifacts` sempre presentes, como no W08 ao W10 (FR-011). `status.message` só aparece
quando `mensagem_status` não é `None`. Não há `timestamp` (research A10).

### Mensagens do histórico

- **Do usuário**: o `dict` recebido em `params.message`, copiado sem acrescentar nem remover campo
  (FR-012). É por isso que a continuação do W10 aparece no histórico com `taskId` e sem `contextId`.
- **Do agente**: `{"messageId": "msg-<12 hex>", "role": "ROLE_AGENT", "parts": [{"text": <texto>}], "taskId": <id>, "contextId": <context_id>}`,
  com um `messageId` novo em cada mensagem. O texto é sempre uma constante de
  [contracts/mensagens.md](contracts/mensagens.md) ou o texto da tool, sem alteração.

### Artifact `reserva`

`{"artifactId": "art-<12 hex>", "name": "reserva", "parts": [{"text": <json>}]}`. O `<json>` é
`json.dumps({"reserva", "sala", "inicio", "fim", "responsavel", "politica"}, ensure_ascii=False)`, com as
chaves nessa ordem e os separadores padrão `", "` e `": "`, como no W10 (FR-027). Os cinco primeiros
valores vêm do `structuredContent`, e `politica` vem de `versao_politica`.

### Estados

Constantes `str` (research A10): `TASK_STATE_SUBMITTED`, `TASK_STATE_WORKING`,
`TASK_STATE_INPUT_REQUIRED`, `TASK_STATE_COMPLETED`, `TASK_STATE_CANCELED` e `TASK_STATE_FAILED`. Os três
últimos são terminais. `TASK_STATE_INPUT_REQUIRED` é interrompido (A2A §4.1.3).

```text
                 SendMessage sem taskId
                          │
                          ▼
                    ┌───────────┐  (no mesmo handler, sem await)
                    │ SUBMITTED │──────────────┐
                    └───────────┘              ▼
                                         ┌─────────┐ pedido fora do formato,  ┌────────┐
          escolha válida ou recusar      │ WORKING │─ falha da ponte, isError ►│ FAILED │
       ┌────────────────────────────────►└─────────┘                          └────────┘
       │    (conferir e mudar sem await)    │   │  │  reservado=true           ┌───────────┐
       │                                    │   │  └──────────────────────────►│ COMPLETED │
┌────────────────┐   input_required          │   │     decline + reservado=false └───────────┘
│ INPUT_REQUIRED │◄──────────────────────────┘   └──────────────────────────►┌──────────┐
└────────────────┘                                                            │ CANCELED │
       │  ▲   resposta fora do formato ou fora do enum                         └──────────┘
       └──┘   (nova mensagem igual à da pausa, sem request MCP)
```

| De | Evento | Para | O que muda |
|----|--------|------|------------|
| (nada) | `SendMessage` sem `taskId` | `SUBMITTED` | cria a Task, com ids, trace (FR-040) e a mensagem do usuário no histórico |
| `SUBMITTED` | o mesmo handler, sem `await` | `WORKING` | nada mais |
| `WORKING` | pedido fora do formato | `FAILED` | mensagem `Pedido invalido: …`, sem request MCP (FR-018) |
| `WORKING` | turno de abertura ou retry com desfecho `Pausada` | `INPUT_REQUIRED` | guarda a pendência e acrescenta a mensagem `alternativas: …` (FR-032, FR-033 e FR-037) |
| `WORKING` | desfecho `Concluida` | `COMPLETED` | acrescenta a mensagem `Reserva … confirmada na ….` e o artifact, e descarta a pendência |
| `WORKING` | desfecho `Recusada` | `CANCELED` | acrescenta a mensagem de recusa e descarta a pendência |
| `WORKING` | desfecho `Falhou(texto)` | `FAILED` | acrescenta a mensagem com o texto e descarta a pendência |
| `INPUT_REQUIRED` | resposta fora do formato, ou escolha fora das alternativas | `INPUT_REQUIRED` | acrescenta a mensagem do usuário e uma mensagem nova do agente com o texto da pausa, byte a byte; a pendência não muda (FR-034) |
| `INPUT_REQUIRED` | escolha entre as alternativas, ou `escolha=recusar` | `WORKING` | acrescenta a mensagem do usuário, atualiza o trace se veio header válido e zera `mensagem_status`; tudo sem `await` (research A7) |
| `WORKING`, `COMPLETED`, `CANCELED` ou `FAILED` | `SendMessage` com o `taskId` | (o mesmo) | nada; erro `-32004` (FR-009) |

Todo desfecho do turno leva a Task de `WORKING` a outro estado. Uma exceção inesperada dentro da ponte
também termina a Task em `TASK_STATE_FAILED`, com a mensagem de resposta inesperada, para que nenhuma
Task fique presa em `TASK_STATE_WORKING`. Nesse caso, o tipo da exceção vai para o stderr do agente.

### Store

`dict[str, Task]` no módulo `tarefas.py`, acessado só pelo laço do asyncio, sem trava (research A7).
As operações são `criar(mensagem_usuario, trace)`, `obter(id)` e as transições acima, cada uma um
método síncrono da Task.

## Pedido (`pedido.py`)

| Campo | Tipo | Regra |
|-------|------|-------|
| `sala` | `str` | não vazio, sem espaço |
| `inicio` | `str` | não vazio, sem espaço; o agente não confere o conteúdo |
| `fim` | `str` | idem |
| `responsavel` | `str` | não vazio; vai até o fim do texto |

`argumentos()` devolve `{"sala", "inicio", "fim", "responsavel"}` nessa ordem: os argumentos do
`tools/call`, sem alteração (cenário 6 da história 2). A gramática está em
[contracts/pedido.md](contracts/pedido.md).

## Resposta à pausa (`pedido.py`)

`Escolha(sala: str)`, `Recusa()` ou `None` (fora do formato). Sai de `escolha=<valor>`: `recusar` é a
recusa, e qualquer outro valor é uma escolha. Se a escolha vale ou não é decidido contra a pendência,
na ponte.

## Pendência (`tarefas.py`)

| Campo | Tipo | Regra |
|-------|------|-------|
| `request_state` | `str \| None` | como recebido no `InputRequiredResult`; opaco, só ecoado (princípio VII) |
| `chave` | `str` | a única chave do `inputRequests` |
| `alternativas` | `tuple[str, ...]` | o `enum` de `sala` na ordem recebida, ou `(const,)` |
| `argumentos` | `dict[str, str]` | os `arguments` do `tools/call` original |

É criada na pausa e substituída se o retry pausar de novo (FR-037). Não tem nada de outra Task, e
nunca é reconstruída: o retry usa exatamente esses valores (FR-033 e FR-035).

## Trace (`trace.py`)

| Campo | Tipo | Regra |
|-------|------|-------|
| `trace_id` | `str` | 32 hex minúsculos, nunca todo em zeros |
| `flags` | `str` | 2 hex; só o bit `sampled` do header, ou `01` num trace novo |

`traceparent(trace, proibido)` monta `00-<trace_id>-<span novo>-<flags>` para cada request MCP. O span
novo nunca é igual a `proibido`, que é o span-id recebido no header do `SendMessage` corrente
(FR-041). As regras de leitura do header estão na research A8.

## Desfecho de um turno (`ponte.py`)

Valor interno, produzido pela ponte a partir do que o cliente MCP devolve. É sempre um destes:

- `Pausada(pendencia)`;
- `Concluida(reserva: dict)`;
- `Recusada()`;
- `Falhou(texto: str)`.

### Descoberta, no turno de abertura

Cada passo pode encerrar o turno antes do `tools/call`:

| Passo | Condição para seguir | Desfecho se falhar |
|-------|---------------------|--------------------|
| `tools/list` | a lista tem `reservar_sala`, e os campos de `inputSchema.required` estão todos entre `sala`, `inicio`, `fim` e `responsavel` | `Falhou(Ferramenta reservar_sala indisponivel no servidor MCP)` (FR-021) |
| `resources/read` de `politica://uso` | o resultado é `ReadResourceResult`, `contents[0]` tem texto, e a primeira linha casa com `versao: (\S+)` | `Falhou(Resposta inesperada do servidor MCP)` (FR-022) |

O `tools/list` não é paginado: se `reservar_sala` não está na primeira página, a ferramenta conta como
ausente (Assumptions da spec).

### Tradução do resultado do `tools/call` (FR-027 a FR-030 e FR-036)

| Resultado | Condição | Desfecho |
|-----------|----------|----------|
| `InputRequiredResult` | exatamente uma entrada em `inputRequests`, com `method` `elicitation/create`, `mode` `form` e `requestedSchema.properties.sala` com `enum` (lista de `str`, não vazia) ou `const` (`str`) | `Pausada(Pendencia(request_state, chave, alternativas, argumentos))` |
| `InputRequiredResult` | qualquer outra forma | `Falhou(Resposta inesperada do servidor MCP)` |
| `CallToolResult` com `isError: true` | `content` tem exatamente um bloco de texto | `Falhou(<texto do bloco, sem alteração>)` |
| `CallToolResult` com `isError: true` | sem bloco de texto, ou com mais de um | `Falhou(Resposta inesperada do servidor MCP)` |
| `CallToolResult` sem erro | `structuredContent.reservado` é `true`, e `reserva`, `sala`, `inicio`, `fim` e `responsavel` são `str` | `Concluida(...)` |
| `CallToolResult` sem erro | `reservado` é `false`, num retry com `decline` | `Recusada()` |
| `CallToolResult` sem erro | qualquer outro caso, inclusive `reservado` `false` depois de um `accept` ou na abertura | `Falhou(Resposta inesperada do servidor MCP)` |
| sinal de falha do SDK | ver a tabela da research A3 | `Falhou(Servidor MCP indisponivel)`, `Falhou(Erro do servidor MCP: <code>)` ou `Falhou(Resposta inesperada do servidor MCP)` |

### Conferência da resposta à pausa, antes de qualquer request MCP

| Resposta | Desfecho, sem request MCP |
|----------|---------------------------|
| `None` (fora do formato) | repete a pausa (FR-034) |
| `Escolha(s)` com `s` fora de `pendencia.alternativas` (comparação exata) | repete a pausa |
| `Escolha(s)` com `s` em `pendencia.alternativas` | retry com `accept` e `content` `{"sala": s}` (FR-035) |
| `Recusa()` | retry com `decline` (FR-036) |
