# Implementation Plan: Agente A2A da central de salas

**Branch**: `main`, sem branch dedicada; feature em `specs/002-agente-a2a` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-agente-a2a/spec.md`

## Summary

O agente é um processo Python 3.10 em `agente/`, independente do servidor MCP e ligado a ele só por
HTTP. Ele tem dois lados:

- **Por fora**, é um servidor A2A v1.0 com JSON-RPC 2.0 escrito à mão sobre Starlette e servido pelo
  uvicorn em `127.0.0.1:7300` e `[::1]:7300`. Publica o card do W07 no well-known e atende
  `SendMessage` e `GetTask` em `/a2a`.
- **Por dentro**, é um host MCP: usa o `ClientSession` do SDK oficial `mcp==2.3.0`, sobre Streamable
  HTTP, para falar com o servidor da feature `001-servidor-mcp`.

O centro da entrega é a máquina de estados da Task (data-model). Cada Task faz a própria descoberta
(`tools/list` e `resources/read`) e chama `reservar_sala`. Quando o servidor responde `input_required`,
o agente recebe o resultado cru e pausa a Task em `TASK_STATE_INPUT_REQUIRED`, guardando a pendência
na própria Task. Na continuação, ele repete o `tools/call` com um id novo, a resposta e o requestState
sem alteração.

A pesquisa (`research.md`) mudou três pontos do desenho:

- **A capability** (A1): o SDK só anuncia elicitation quando há um callback, e então anuncia `form` e
  `url`. Um callback é justamente o que responderia sozinho. O agente não passa callback e anuncia só
  `form`, por uma subclasse do `ClientSession`.
- **A falha de conexão** (A3 e A4): ela derruba a sessão do SDK, que não volta mais. Por isso o agente
  abre **uma sessão por turno** da Task, dentro do request A2A, com os ids de JSON-RPC saindo de um
  contador do processo pela opção pública `request_id`.
- **O `tools/list` escondido** (A4): o `call_tool` dispara um `tools/list` sem traceparent quando a
  sessão não listou a tool. Por isso o `tools/call` vai pelo `send_request` público.

## Technical Context

**Language/Version**: Python 3.10 (`agente/.python-version`), com `requires-python = ">=3.10"`. Sem
recursos posteriores à 3.10 (research A10).

**Primary Dependencies**: todas diretas, com `==` e na versão do `uv.lock` (research A9):

- `mcp==2.3.0`, já presente: `ClientSession`, `streamable_http_client`, `JSONRPCDispatcher`,
  `MCPError` e `mcp.types`;
- `starlette==1.7.0`: rotas, `Request` e `JSONResponse`;
- `uvicorn==0.54.0`: `Config` e `Server.serve(sockets=…)`;
- `httpx2==2.14.0`: só `httpx2.TransportError`, para reconhecer a queda do transporte;
- `pydantic==2.14.4`: `TypeAdapter` e `ValidationError`.

Entram com `uv add starlette==1.7.0 uvicorn==0.54.0 httpx2==2.14.0 pydantic==2.14.4`, a partir de
`agente/`. Nenhum SDK de A2A.

**Storage**: memória. As Tasks ficam num `dict` do processo e se perdem no restart (FR-015).

**Testing**:

- O teste de aceite é o `validador/validar.py`, verificações 21 a 36, com os dois processos
  recém-iniciados (SC-001).
- Os cenários manuais estão no [quickstart.md](quickstart.md) e usam `scripts/cenarios_a2a.py`, só com
  a biblioteca padrão, como o `scripts/cenarios.py` da feature 001. A exceção é o subcomando
  `ciclo-mcp`: ele importa o pacote do agente e roda com o ambiente dele
  (`uv run --project agente python scripts/cenarios_a2a.py …`).
- Não há pytest no agente: o princípio XII reserva o pytest às regras de domínio, e o agente não tem
  domínio.

**Target Platform**: processo local em Windows 11, o ambiente de desenvolvimento, e também Linux e
macOS. Escuta em `127.0.0.1:7300` e, se o IPv6 de loopback existir, em `[::1]:7300` (research A6).

**Project Type**: web-service (servidor A2A sobre HTTP e cliente MCP), com um processo e sem frontend.

**Performance Goals**: cada `SendMessage` responde em menos de 5 s com o servidor MCP local (SC-012).
Na prática, são milissegundos, e por `localhost` também, porque o agente escuta em `::1`.

**Constraints**:

- timeout de **5 s** por request MCP (FR-026). Um turno tem no máximo três requests, então o pior caso
  é 15 s, abaixo dos 30 s do validador. Com o servidor desligado, a Task falha em cerca de 2 s no
  Windows;
- nenhuma sessão de protocolo, e nenhum objeto cliente vivo entre turnos (princípio III);
- o requestState é opaco e nunca sai do agente, salvo de volta ao servidor (princípio VII);
- determinismo (FR-042);
- mensagens exatas (FR-031).

**Scale/Scope**: uso de demonstração, com algumas dezenas de Tasks por execução do validador. As Tasks
pausadas e nunca respondidas ficam em memória até o restart. Não há limpeza: a pendência expira no
servidor (TTL de 600 s), e um retry tardio termina com `Erro do servidor MCP: -32602`.

**Configuração por ambiente**:

| Variável | Obrigatória | Padrão | Regra |
|----------|-------------|--------|-------|
| `MCP_URL` | não | `http://127.0.0.1:7301/mcp` | esquema `http` ou `https`, com host. Se não for, o boot falha com código 1 e `URL_MCP_INVALIDA` (FR-002) |
| `AGENTE_PORT` | não | `7300` | inteiro de 1 a 65535. Se não for, o boot falha com código 1 e `PORTA_INVALIDA`. Muda só a porta de escuta, em `127.0.0.1` e em `::1`; o card continua anunciando `http://127.0.0.1:7300/a2a` |

Os hosts são fixos, e a porta padrão é a 7300 da URL do card (W07). `AGENTE_PORT` existe só para os
ensaios subirem o agente numa porta livre, e não muda o card.

## Constitution Check

*GATE: verificado antes da Fase 0 e de novo depois da Fase 1.*

| Princípio | Antes da pesquisa | Depois do desenho |
|-----------|-------------------|-------------------|
| I. Protocolo acima de domínio | ✅ Sem domínio no agente; Tasks em memória, sem banco | ✅ O store é um `dict`. Não há ORM nem camada de serviço |
| II. Dois processos, só HTTP | ✅ Só HTTP com o servidor; nenhuma regra de sala | ✅ `pedido.py` só separa campos, e a ponte compara a escolha com o `enum` recebido. Conflito, política e alternativas vêm do servidor (FR-039). Q15 confere que nada importa `servidor_mcp`. O espião do spike fica em `specs/`, fora de `agente/` |
| III. Sem sessão de protocolo | ✅ `_meta` completo em todo request | ✅ Uma sessão por turno (A4): nenhuma chamada depende de um cliente vivo. O `_meta` é carimbado pelo SDK em cada request (A2) |
| IV. Determinismo e zero LLM | ✅ Nenhum provedor de LLM | ✅ Os textos são constantes. A linha de alternativas reproduz o `enum`. Só os ids gerados e o trace variam |
| V. Contrato e aceite | ✅ `exemplos/`, `dados/` e `validador/` só lidos | ✅ `contracts/` referencia o W01 ao W11 sem copiar. Q13 faz o replay do SC-003, e Q15 confere o `git diff` |
| VI. Mensagens únicas | ✅ `mensagens.py` | ✅ Tabela em [contracts/mensagens.md](contracts/mensagens.md), inclusive os erros JSON-RPC e o boot |
| VII. requestState selado e opaco | ✅ O agente guarda e ecoa, sem abrir | ✅ Fica só na `Pendencia` (data-model). Não vai ao wire A2A, ao log nem às mensagens de erro (FR-038). V34 e Q14 conferem |
| VIII. Observabilidade mínima | ✅ O log exigido é o do servidor; sem OpenTelemetry | ✅ O agente não configura OpenTelemetry. A injeção do SDK não faz nada sem um SDK OpenTelemetry e preserva o `traceparent` (A2). O stderr do agente tem só o boot e as falhas inesperadas |
| IX. Versões travadas | ✅ `pyproject.toml` e `uv.lock` existentes | ✅ Cinco dependências diretas com `==`, cada uma resolvida numa versão única (A9) |
| X. Limitação do SDK documentada | ✅ A verificar (A1, A3) | ✅ Duas limitações, documentadas no README com o spike como evidência: a capability `form` mais `url` (contornada por uma subclasse que só restringe o anúncio, sem reescrever o wire) e os códigos `-32603` e `-32600` que o SDK sintetiza para corpos fora do JSON-RPC (A3) |
| XI. Rastreabilidade e higiene | ✅ `specs/` cita só fontes versionadas e públicas | ✅ O research cita o `SDK/` travado, o A2A v1.0.0 e o W3C pela URL. O código não cita ids, e Q15 verifica |
| XII. Testes enxutos | ✅ Sem pytest | ✅ O aceite é o validador; os cenários manuais estão em `scripts/` |
| XIII. Pausa é estado nomeado | ✅ Sem request aberto; `input_required` cru | ✅ A pausa termina o turno e fecha a sessão. A pendência vive só na Task, e o retry é um request novo com id novo (A1, A3 e A4) |

**Resultado**: o gate passa, sem violações a justificar. Os pontos de atenção estão em
[Complexity Tracking](#complexity-tracking).

## Project Structure

### Documentation (this feature)

```text
specs/002-agente-a2a/
├── spec.md
├── plan.md              # este arquivo
├── research.md          # A1–A10 com evidência
├── data-model.md        # Task, máquina de estados, pendência, trace e tradução dos resultados
├── quickstart.md        # guia de validação (Q1–Q15)
├── contracts/
│   ├── README.md        # referência a exemplos/wire/ como contrato de wire
│   ├── mensagens.md     # textos exatos: status, erros JSON-RPC e boot
│   ├── erros-jsonrpc.md # ordem de conferência, códigos, data e efeito sobre a Task
│   └── pedido.md        # gramática do pedido e da resposta à pausa
├── spike/               # evidência reproduzível do research
│   ├── spike_cliente.py
│   ├── spike_a2a.py
│   ├── servidor_espiao.py
│   └── saida.txt
├── checklists/requirements.md
└── tasks.md             # gerado por /speckit-tasks
```

### Source Code (repository root)

```text
agente/
├── .python-version          # 3.10 (já existe)
├── pyproject.toml           # já existe; recebe starlette, uvicorn, httpx2 e pydantic via uv add
├── uv.lock                  # já existe; atualizado pelo uv
└── agente/
    ├── __init__.py
    ├── __main__.py          # boot: MCP_URL e AGENTE_PORT, sockets 127.0.0.1 e ::1, uvicorn.Server.serve
    ├── mensagens.py         # constantes de texto (contracts/mensagens.md)
    ├── pedido.py            # gramática do pedido e da resposta à pausa (contracts/pedido.md)
    ├── trace.py             # leitura do traceparent, trace novo e span por request
    ├── tarefas.py           # Task, Pendencia, estados, transições, store e para_wire
    ├── cliente_mcp.py       # host MCP: sessão por turno, ids, descoberta, chamada e sinais de falha
    ├── ponte.py             # abrir e retomar a Task; pausar no input_required; traduzir os resultados
    └── a2a.py               # card, rotas, envelope JSON-RPC, validação de params e erros
scripts/
└── cenarios_a2a.py          # novo: ferramenta de ensaio do quickstart (biblioteca padrão)
README.md                    # recebe o agente em "Como rodar", "Onde a ponte acontece", "Decisões técnicas" e "Saída do validador"
```

O `agente/.gitkeep` sai quando o pacote entra.

**Structure Decision**: um projeto Python em `agente/`, com o pacote `agente`, executado com
`uv run python -m agente` a partir de `agente/`. É o mesmo arranjo da feature 001: sem
`[build-system]`, e o `-m` resolve o pacote pelo diretório corrente. Os nomes de módulo propostos
foram mantidos, porque cada um tem uma responsabilidade que o desenho pede. As únicas precisões são
duas:

- `cliente_mcp.py` também guarda a sessão por turno e o despachante de ids (A4);
- a tradução dos resultados da tool fica em `ponte.py`, porque é ela que decide o estado da Task.

## Desenho

### Responsabilidades por módulo

As dependências entre módulos não têm ciclo. `mensagens`, `pedido`, `trace` e `tarefas` são puros, sem
I/O.

- **`mensagens.py`**: só as constantes de [contracts/mensagens.md](contracts/mensagens.md).
- **`pedido.py`**:
  - `texto_unico(mensagem) -> str | None`: exatamente uma part com `text`, já sem os espaços das
    pontas;
  - `ler_pedido(texto) -> Pedido | None` e `ler_resposta(texto) -> Escolha | Recusa | None`, pelas
    expressões de [contracts/pedido.md](contracts/pedido.md).
- **`trace.py`**:
  - `Trace(trace_id, flags)`;
  - `ler_traceparent(valores) -> Trace | None` e `span_recebido(valores) -> str | None`, pelas regras
    da research A8;
  - `novo_trace()`;
  - `traceparent(trace, proibido) -> str`, com um span novo em cada chamada.
- **`tarefas.py`**:
  - as constantes de estado, `Pendencia` e `Tarefa`, com as transições do data-model como métodos
    síncronos: `trabalhar`, `pausar`, `repetir_pausa`, `retomar`, `concluir`, `cancelar` e `falhar`.
    `retomar` confere `TASK_STATE_INPUT_REQUIRED` e muda para `TASK_STATE_WORKING` no mesmo passo, sem
    `await` (A7);
  - o store, com `criar` e `obter`, e `para_wire(tarefa) -> dict`;
  - os geradores de id `task-`, `ctx-`, `msg-` e `art-`.
- **`cliente_mcp.py`**:
  - `SessaoAgente(ClientSession)`, que anuncia só `form` (A1);
  - `DespachanteComIds(JSONRPCDispatcher)`, com o contador do processo (A4);
  - `turno(url)`, o gerenciador de contexto que abre transporte e sessão, faz o `adopt` de 2026-07-28
    (A2) e devolve a sessão;
  - `listar(sessao, tp)`, `ler_politica(sessao, tp)` e `chamar(sessao, argumentos, tp, input_responses=None, request_state=None)`,
    este último por `send_request` (A4);
  - `classificar(exc) -> str`, que transforma um sinal de falha do SDK numa mensagem, pela tabela da
    research A3. Não conhece Task.
- **`ponte.py`**, o ponto que o README cita em "Onde a ponte acontece":
  - `abrir(tarefa, pedido, span)`, o turno de abertura: descoberta, chamada e tradução;
  - `retomar(tarefa, resposta, span)`, a continuação: confere a resposta contra a pendência; repete a
    pausa sem request MCP ou faz o retry com a chave, o `inputResponses` e o requestState guardados;
  - `pausar(tarefa, resultado)`: o `input_required` vira `TASK_STATE_INPUT_REQUIRED`;
  - `_traduzir(...)`: produz o desfecho pela tabela do data-model e o aplica à Task.

  Toda exceção que escapa do turno termina a Task. Uma queda do transporte vira
  `Servidor MCP indisponivel`. Qualquer outra vira `Resposta inesperada do servidor MCP`, com a linha
  `FALHA_INTERNA` no stderr.
- **`a2a.py`**:
  - a constante `CARD` (W07);
  - `criar_app() -> Starlette`, com as rotas do card (GET) e de `/a2a` (POST), ambas `async def`;
  - o envelope JSON-RPC, a conferência do `A2A-Version` e dos `params`, e os erros, na ordem de
    [contracts/erros-jsonrpc.md](contracts/erros-jsonrpc.md);
  - o despacho para a ponte;
  - a leitura do header `traceparent` (`request.headers.getlist`).
- **`__main__.py`**:
  - lê e valida `MCP_URL` e `AGENTE_PORT`;
  - cria os sockets de `127.0.0.1:<porta>` (obrigatório) e de `[::1]:<porta>` (opcional, com
    `IPV6_V6ONLY`), sem `SO_REUSEADDR` no Windows;
  - imprime `OUVINDO`;
  - chama `uvicorn.Server(uvicorn.Config(criar_app(url), log_level="warning", access_log=False)).run(sockets=…)`.

### Fluxo do `SendMessage` (detalhes no data-model e em contracts/erros-jsonrpc.md)

```text
POST /a2a ─► corpo JSON? ─► envelope JSON-RPC? ─► A2A-Version? ─► método? ─► params? ───── erros -327xx/-3200x
   │
   ├─ sem taskId ─► Tarefa SUBMITTED ─► WORKING ─► pedido no formato? ── não ─► FAILED (Pedido invalido)
   │                 trace: header válido ou novo              │ sim
   │                                                           ▼
   │                         ponte.abrir ─ turno(url) ─► tools/list ─► resources/read ─► tools/call
   │                                         │               │                │              │
   │                                         │       reservar_sala?    versao: …?      resultado
   │                                         │                                               │
   │                               queda do transporte          ┌────────────────────────────┤
   │                               ─► FAILED indisponivel        ▼                            ▼
   │                                                   input_required ─► pausar   complete / isError / erro
   │                                                   ─► INPUT_REQUIRED          ─► COMPLETED / FAILED
   │
   └─ com taskId ─► existe? (-32001) ─► contextId confere? (-32602) ─► terminal ou WORKING? (-32004)
                    ─► INPUT_REQUIRED: resposta válida para a pendência?
                         ├─ não ─► repete a pausa (sem request MCP)
                         └─ sim ─► retomar: WORKING (sem await) ─► turno(url) ─► tools/call com
                                   inputResponses e requestState ─► COMPLETED / CANCELED /
                                   FAILED / INPUT_REQUIRED de novo
```

O `SendMessage` responde depois que a Task chega a `TASK_STATE_INPUT_REQUIRED` ou a um estado
terminal (FR-014). O `GetTask` lê o store e responde na hora, em qualquer estado.

### Decisões da spec confirmadas pela pesquisa

| Requisito | O que a spec deixou ao plan | Decisão |
|-----------|-----------------------------|---------|
| FR-009 | os valores numéricos dos erros | `TaskNotFoundError` é `-32001`, e `UnsupportedOperationError` é `-32004`, pela A2A §5.4 (A5) |
| FR-026 | o limite de tempo por request MCP | 5 s, por `read_timeout_seconds` do `ClientSession` (A3) |
| FR-025 | a unicidade dos ids | ids únicos no processo inteiro, por um contador e pela opção `request_id` (A4) |
| FR-032 | receber o `input_required` cru | `send_request` com `CallToolResult \| InputRequiredResult`, sem `elicitation_callback` (A1) |
| FR-023 | a capability exata | subclasse do `ClientSession` que anuncia só `form` (A1) |
| FR-001 | servir por `127.0.0.1` e por `localhost` | sockets em `127.0.0.1` e `::1` (A6) |

### Decisões que completam a spec

Nenhuma muda um requisito. Todas vêm de fontes da pesquisa e ficam registradas aqui para o
`/speckit-tasks`.

- **Versão do A2A** (A5): um header `A2A-Version` presente com `Major.Minor` diferente de `1.0` recebe
  `-32009`. Ausente ou vazio, vale `1.0`, como fixam as Assumptions. A leitura literal da A2A §3.6.2
  trataria o valor vazio como `0.3`.
- **`contextId` divergente na continuação** (A5): `-32602`, sem mudar a Task, pela A2A §3.4.3 ("MUST
  reject").
- **`data` dos erros** (A5): um `google.rpc.ErrorInfo` nos três erros do A2A, e HTTP 200 em toda
  resposta JSON-RPC.
- **Flags do trace** (A8): só o bit `sampled` do header é guardado e repassado, porque o W3C manda zerar
  os outros. Isso refina "as flags do header" da FR-040; para `01`, que é o que o validador e os
  exemplos usam, nada muda.
- **Vários headers `traceparent`** (A8): contam como header inválido.
- **Corpos fora do JSON-RPC** (A3): só o JSON inválido (`-32700`) é reconhecido como resposta
  inesperada. Um HTTP 400 ou maior sem corpo JSON-RPC, ou um content-type inesperado, aparece como
  `Erro do servidor MCP: -32603` ou `-32600`, porque o SDK sintetiza esses códigos. É uma limitação
  documentada (princípio X), que restringe o alcance da FR-030 nesses dois casos.
- **Falha interna da ponte** (data-model): termina a Task em `TASK_STATE_FAILED` com
  `Resposta inesperada do servidor MCP`, para que nenhuma Task fique presa em `TASK_STATE_WORKING`.
- **Porta de ensaio**: `AGENTE_PORT`, não obrigatória, com padrão `7300`. Um valor que não seja inteiro
  de 1 a 65535 faz o boot falhar com código 1 e `PORTA_INVALIDA`, antes de abrir qualquer porta. Ela
  muda só a porta de escuta, em `127.0.0.1` e em `::1`. O card continua anunciando
  `http://127.0.0.1:7300/a2a` (FR-004 e FR-005).

## Complexity Tracking

Não há violação da constituição. Ficam quatro pontos de atenção, todos mitigados pela versão travada
`mcp==2.3.0`, pelo validador e pelos cenários do quickstart:

| Ponto | Por que existe | Mitigação |
|-------|----------------|-----------|
| `SessaoAgente` sobrescreve `ClientSession._build_capabilities`, que é privado | não há parâmetro público para anunciar só `form`, e o callback que o SDK exige para anunciar elicitation é a resposta automática que a FR-032 proíbe (A1) | Q2 lê a capability no stderr do servidor espião. O README documenta a limitação |
| `DespachanteComIds` deriva de `JSONRPCDispatcher` e sobrescreve `send_raw_request` | os ids precisam ser únicos por Task com uma sessão por turno; a opção `request_id` é pública e documentada no contrato do `Dispatcher`, mas o `ClientSession` não a repassa (A4) | Q6 e Q14 mostram ids diferentes no par pausa e retry |
| o `tools/call` vai por `send_request`, e não por `call_tool` | o `call_tool` dispara um `tools/list` escondido, sem traceparent, numa sessão que não listou a tool (A4) | a ponte confere os campos do `structuredContent` que usa (data-model). Q6 mostra que não há `tools/list` depois da pausa |
| `A2A-Version` ausente vale `1.0` | o validador não envia o header (Assumptions da spec), e a A2A §3.6.2 não fala do header ausente (A5) | `-32009` para as versões declaradas e não suportadas (Q9) |
