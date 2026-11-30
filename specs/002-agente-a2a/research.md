# Research: Agente A2A da central de salas

**Feature**: `specs/002-agente-a2a` | **Data**: 2026-11-30 | **SDK**: `mcp==2.3.0` (cliente, revisão MCP
2026-07-28) | **A2A**: v1.0.0

## Convenções

- `SDK/` abrevia `agente/.venv/Lib/site-packages/`, o venv do agente criado a partir de
  `agente/uv.lock`. As citações usam `arquivo:linhas` e um trecho literal.
- **Spike do cliente** é `spike/spike_cliente.py` (A1 a A4). Ele sobe o servidor MCP da feature
  `001-servidor-mcp` como subprocesso, na porta 7311, com uma chave de teste gerada a cada execução e
  nunca impressa. Fala com o servidor pelo `ClientSession` do SDK, sobre Streamable HTTP. Um hook de
  request do `httpx2` grava headers e corpo como saíram do cliente. O stderr do servidor aparece com o
  prefixo `[srv]`.
- O servidor do spike é `spike/servidor_espiao.py`: o mesmo app que `python -m servidor_mcp` monta,
  com um wrapper ASGI entre o `log_requests` e o SDK. Depois da linha normal do log, o wrapper
  imprime uma linha `espiao` com os headers `MCP-Protocol-Version`, `Mcp-Method` e `Mcp-Name` e as
  chaves reservadas do `_meta`. Ele não altera o servidor nem faz parte da entrega.
- **Spike A2A** é `spike/spike_a2a.py` (A6 a A8). Ele sobe Starlette e uvicorn em threads e fala HTTP
  com `urllib`, como o validador.
- Para reproduzir, a partir da raiz do repo e com os dois venvs sincronizados (`uv sync` em
  `servidor-mcp/` e em `agente/`):

  ```text
  agente/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/spike_cliente.py .
  agente/.venv/Scripts/python.exe -I specs/002-agente-a2a/spike/spike_a2a.py
  ```

- `spike/saida.txt` é a saída filtrada das duas execuções: ficam só as linhas que começam com `[`. O
  filtro remove o log do próprio SDK (o traceback que ele registra ao receber um corpo que não é
  JSON), porque esse log traz caminhos locais. A citação `saida:"[rótulo]"` aponta para a linha que
  começa com esse rótulo.
- Traceparents, ids de reserva e o requestState variam a cada execução. O requestState aparece só pelo
  prefixo `v1.`.
- Fontes públicas, citadas pela seção:
  - **A2A** v1.0.0: <https://a2a-protocol.org/v1.0.0/specification/> (a página mostra "Latest Released
    Version `1.0.0`").
  - **W3C** Trace Context, W3C Recommendation de 23 de novembro de 2021 (Level 1):
    <https://www.w3.org/TR/2021/REC-trace-context-1-20211123/>.

## Resumo das decisões

| # | Pergunta | Decisão |
|---|----------|---------|
| A1 | input_required cru e capability | `ClientSession` com `allow_input_required` ou `send_request`, nunca o `Client.call_tool`, que responde sozinho. Nenhum `elicitation_callback`. A capability vem de uma subclasse que sobrescreve `_build_capabilities` e anuncia só `{"elicitation": {"form": {}}}`. Sem ela, o conflito volta `-32021` |
| A2 | `_meta` e headers | O `traceparent` vai no `meta` de cada request. `protocolVersion`, `clientInfo` e `clientCapabilities` são carimbados pelo SDK em todo request, depois de um `adopt` local de 2026-07-28, sem `server/discover`. O mesmo carimbo põe `MCP-Protocol-Version`, `Mcp-Method` e `Mcp-Name`. A injeção OpenTelemetry do SDK não faz nada sem um SDK OpenTelemetry configurado |
| A3 | retry e falhas | Mesmo `name` e `arguments`, `input_responses` com `ElicitResult(action="accept", content=…)` ou `ElicitResult(action="decline")` (sai sem `content`) e o `request_state` como recebido. Timeout de 5 s por request, que vira `MCPError -32001`. Erro de JSON-RPC vira `MCPError(code)`. Falha de conexão derruba o transporte e sai como `ExceptionGroup` com `httpx2.TransportError` no fim do bloco. O retry funciona com o servidor reiniciado entre a pausa e o retry |
| A4 | escopo do cliente MCP | Uma sessão por turno da Task (abertura ou continuação), aberta e fechada na tarefa do request A2A. Os ids de JSON-RPC saem de um contador do processo, pela opção pública `request_id`. O `tools/call` vai por `send_request`, para não disparar o `tools/list` escondido do `call_tool` |
| A5 | A2A v1.0 | A forma é a do W07 ao W10. Códigos: `-32001` (Task não encontrada), `-32004` (operação não suportada), `-32009` (versão), `-32601`, `-32602`, `-32600` e `-32700`. `data` com `google.rpc.ErrorInfo` nos erros do A2A. HTTP 200 em toda resposta JSON-RPC. `A2A-Version` ausente é atendido como 1.0 (desvio registrado) |
| A6 | Starlette e uvicorn | `Route` GET para o card e POST para `/a2a`, com endpoints `async def`. O header sai de `request.headers.getlist("traceparent")`. Dois sockets explícitos, `127.0.0.1` e `::1`, passados a `uvicorn.Server.serve(sockets=…)` |
| A7 | concorrência | O estado é a trava: conferir `TASK_STATE_INPUT_REQUIRED` e passar a `TASK_STATE_WORKING` sem `await` entre os dois, o que é atômico no laço do asyncio. Uma continuação que chega durante o processamento recebe `-32004` |
| A8 | traceparent | Validação pelas regras do W3C. Header inválido conta como ausente, e mais de um header conta como inválido. Só o bit `sampled` é repassado. Ids gerados com `secrets`, nunca zerados, e o span novo nunca é igual ao recebido |
| A9 | dependências | `uv add starlette==1.7.0 uvicorn==0.54.0 httpx2==2.14.0 pydantic==2.14.4`, as versões do `uv.lock`. Cada uma resolve numa versão única |
| A10 | Python 3.10 | `ExceptionGroup` do backport `exceptiongroup`, tratado com `except Exception` e inspeção de `.exceptions`, sem `except*`. Estados como constantes `str`. Sem timestamps |

---

## A1. input_required cru, sem resposta automática, com a capability de form

**Decisão**:

- O agente usa o `ClientSession` do SDK e nunca o `mcp.Client`. O `tools/call` é enviado por
  `ClientSession.send_request` com um `TypeAdapter(CallToolResult | InputRequiredResult)` próprio (o
  motivo de não usar `call_tool` está na A4). O `InputRequiredResult` volta como valor, cru, e é a
  ponte que decide o que fazer com ele.
- Nenhum `elicitation_callback` é passado ao `ClientSession`. Assim nada no processo é capaz de
  responder a uma elicitation.
- A capability é anunciada por uma subclasse, `SessaoAgente(ClientSession)`, que sobrescreve
  `_build_capabilities(version)` e devolve
  `ClientCapabilities(elicitation=ElicitationCapability(form=FormElicitationCapability()))`. O
  `_meta` sai igual ao do W01 ao W05, com `{"elicitation": {"form": {}}}`.

**Evidência**:

- O laço automático existe só no `Client` de alto nível:
  - `SDK/mcp/client/client.py:772-774`, na docstring do `call_tool`: "To drive the loop yourself — e.g.
    to persist `request_state` across process restarts — use
    `client.session.call_tool(..., allow_input_required=True)`";
  - `client.py:839`: `result = await self._drive_input_required(await retry(input_responses, request_state), retry)`;
  - o driver chama o callback e refaz a chamada: `SDK/mcp/client/_input_required.py:74`, "Each call
    mints a fresh JSON-RPC id".
- No spike, `saida:"[A1 armadilha Client.call_tool]"` mostra `"callback": 1` e a reserva concluída em
  `sala-mirante`, escolhida pelo callback e não pelo cliente A2A. No stderr do servidor aparecem, em
  seguida, um `tools/call` com `retry=nao`, outro com `retry=sim` e um `tools/list` com
  `traceparent=ausente`. É a armadilha que a constituição descreve no princípio XIII.
- No `ClientSession`, o `InputRequiredResult` só volta com a permissão explícita:
  - `SDK/mcp/client/session.py:1105`:
    `if isinstance(result, types.InputRequiredResult) and not allow_input_required: raise _input_required_unexpected("call_tool")`;
  - `saida:"[A1 sem allow_input_required]"`: `RuntimeError: Server returned InputRequiredResult; pass allow_input_required=True …`;
  - com a permissão: `saida:"[A1 cru tipo] InputRequiredResult"`, `"[A1 cru chave]"`,
    `"[A1 cru metodo e modo] ["elicitation/create", "form"]"`,
    `"[A1 cru enum] ["sala-fusca", "sala-mirante"]"`, `"[A1 cru requestState prefixo] v1."` e
    `"[A1 callback chamado] 0"`.
- O SDK só anuncia elicitation quando há um callback, e então anuncia form **e** url:
  - `session.py:634-637`:
    `types.ElicitationCapability(form=types.FormElicitationCapability(), url=types.UrlElicitationCapability()) if self._elicitation_callback is not _default_elicitation_callback else None`;
  - `saida:"[A1 caps com callback (ClientSession)] {"elicitation": {"form": {}, "url": {}}}"`;
  - `saida:"[A1 caps sem callback] {}"`.
- O `_meta` do chamador não muda a capability, porque o carimbo do SDK sobrescreve a chave:
  `session.py:166`, `meta[CLIENT_CAPABILITIES_META_KEY] = capabilities`, e
  `saida:"[A1 caps via meta do chamador] {}"`.
- A capability é calculada uma vez, no `adopt`, a partir de `_build_capabilities`
  (`session.py:614` e `session.py:695`). Com a subclasse:
  `saida:"[A1 caps SessaoForm] {"elicitation": {"form": {}}}"` e
  `saida:"[A1 _meta SessaoForm igual ao W01 (sem traceparent)] true"`.
- Sem a capability, o servidor real recusa o conflito com `-32021`, como no W06:
  `saida:"[A1 conflito sem capability]"` traz `"code": -32021` e
  `"data": {"requiredCapabilities": {"elicitation": {"form": {}}}}`. A chave citada na mensagem é
  `servidor_mcp.servidor:escolha_de_sala`, que é a variação permitida pela feature 001.
- O callback padrão, que continua instalado, responde erro e nunca uma escolha:
  `session.py:259-266`, `return types.ErrorData(code=types.INVALID_REQUEST, message="Elicitation not supported")`.

**Alternativas consideradas**:

- Usar o `Client` com um callback: rejeitado, porque é exatamente a resposta automática (FR-032).
- Aceitar `form` e `url`: rejeitado, porque diverge do `_meta` do W01 ao W05 (FR-023) e promete o modo
  URL, que o agente não atende. Uma pausa em modo URL termina a Task com a mensagem de resposta
  inesperada (FR-030).
- Reescrever o `_meta` no despachante ou num hook do `httpx2`: rejeitado, porque é reescrever o wire à
  mão (princípio X).

**Ponto de atenção**: `_build_capabilities` é um método privado. A versão travada `mcp==2.3.0` e o
cenário Q2 do quickstart, que lê a linha `espiao` do servidor, protegem a decisão. O README documenta a
limitação com o spike como evidência (princípio X).

---

## A2. `_meta` completo e headers em cada request

**Decisão**:

- `clientInfo` vem do construtor:
  `client_info=types.Implementation(name="agente-central-de-salas", version="1.0.0")`.
- A versão de protocolo é fixada sem tráfego: logo depois de entrar na sessão, o agente chama
  `sessao.adopt(DiscoverResult(supported_versions=["2026-07-28"], capabilities=ServerCapabilities(), result_type="complete", ttl_ms=0, cache_scope="public"))`.
  É o mesmo valor que o `Client` sintetiza com `mode="2026-07-28"`. Nenhum `server/discover` é enviado,
  e o agente sobe com o servidor MCP desligado (FR-003).
- O `traceparent` vai no `meta` de cada request:
  - `list_tools(params=PaginatedRequestParams(_meta={"traceparent": …}))`;
  - `read_resource("politica://uso", meta={"traceparent": …}, allow_input_required=True)`;
  - `CallToolRequestParams(name=…, arguments=…, _meta={"traceparent": …}, …)` no `send_request`.
- O SDK carimba o resto do `_meta` e os headers. O agente não escreve nenhum header MCP.

**Evidência**:

- O carimbo moderno, aplicado em todo request por `send_request` (`session.py:560-562`), faz o
  seguinte em `session.py:153-189`:
  - preenche o `_meta`: `meta[PROTOCOL_VERSION_META_KEY] = protocol_version`,
    `meta[CLIENT_INFO_META_KEY] = client_info` e `meta[CLIENT_CAPABILITIES_META_KEY] = capabilities`;
  - põe os headers: `headers[MCP_PROTOCOL_VERSION_HEADER] = protocol_version` e
    `headers[MCP_METHOD_HEADER] = data["method"]`;
  - põe `Mcp-Name` (`session.py:187`) a partir de `NAME_BEARING_METHODS`, que mapeia `tools/call` para
    `name` e `resources/read` para `uri` (`SDK/mcp/shared/inbound.py:72-78`).
- `Accept` e `Content-Type` vêm do transporte: `SDK/mcp/client/streamable_http.py:150-151`,
  `"accept": "application/json, text/event-stream"` e `"content-type": "application/json"`.
- O `adopt` não toca o wire (`session.py:676`, "Install negotiated state from a result the caller
  already holds (no wire traffic)"). O valor sintetizado pelo `Client` está em `client.py:179-186`, e o
  uso com a versão fixada em `client.py:467`.
- No wire, do lado do cliente: `saida:"[A2 wire tools/list id=1]"`, `"[A2 wire resources/read id=2]"`,
  `"[A2 wire tools/call id=3]"` e `"[A2 wire tools/call id=4]"` mostram os headers do W01 ao W05 e o
  `_meta` com as quatro chaves.
- No stderr do servidor, cada request do spike tem duas linhas: a `mcp method=…` do `log_requests` e a
  `espiao …`. A linha `espiao` traz `mcp-protocol-version=2026-07-28`, `mcp-method=<método>`,
  `mcp-name=reservar_sala` ou `politica://uso`, e
  `meta={"protocolVersion":"2026-07-28","clientInfo":{"name":"agente-central-de-salas","version":"1.0.0"},"clientCapabilities":{"elicitation":{"form":{}}}}`.
- Id novo no retry: `saida:"[A2 ids da sequencia] [1, 2, 3, 4]"`, e no stderr o `tools/call id=4` tem
  `retry=sim`. Trace: `saida:"[A2 trace-id unico e spans distintos] true"`, com o mesmo trace-id nos
  quatro requests e um span diferente em cada um.
- A injeção OpenTelemetry do SDK preserva o `traceparent` do agente:
  - `SDK/mcp/shared/jsonrpc_dispatcher.py:393`, `inject_trace_context(out_meta)`, que chama
    `inject(meta)` (`SDK/mcp/shared/_otel.py:39-41`);
  - sem um tracer configurado, o span é inválido (`SDK/opentelemetry/trace/__init__.py:471`,
    `return INVALID_SPAN`);
  - o propagador não escreve nada nesse caso (`SDK/opentelemetry/trace/propagation/tracecontext.py:111-112`,
    `if span_context == trace.INVALID_SPAN_CONTEXT: return`);
  - o wire do spike mostra o `traceparent` exatamente como o agente o montou.

  O agente não configura OpenTelemetry (princípio VIII). Se configurasse, o SDK sobrescreveria o
  `traceparent`.

**Alternativas consideradas**: o `Client` com `mode="2026-07-28"`, que faz o mesmo `adopt`. Foi
rejeitado porque monta o `ClientSession` por dentro (`client.py:430-449`), o que impede a subclasse da A1
e o despachante da A4. O `server/discover` foi rejeitado porque é um request a mais em cada sessão,
visível no stderr, e exigiria o servidor no ar para abrir a sessão.

---

## A3. Retry, timeout, conexão, erros e restart do servidor

**Decisão**:

- **Retry**: o mesmo `name` e os mesmos `arguments` guardados na pendência, mais:
  - `input_responses={chave: types.ElicitResult(action="accept", content={"sala": escolha})}`, ou
    `{chave: types.ElicitResult(action="decline")}` na recusa;
  - `request_state` exatamente como recebido;
  - o `_meta` com o trace da Task.

  O id é novo porque cada request recebe um id do contador (A4).
- **Timeout**: `read_timeout_seconds=5.0` no `ClientSession`, aplicado a cada request. Uma Task faz no
  máximo três requests num turno, então o pior caso fica em 15 s, abaixo dos 30 s do validador (FR-026).
- **Sinais do SDK e o que a Task mostra**. O resultado do turno é decidido dentro do bloco `async with`
  da sessão. Só a queda do transporte atravessa o fim do bloco.

  | Sinal | Onde aparece | Mensagem da Task |
  |-------|--------------|------------------|
  | `MCPError` `-32001` (timeout) ou `-32000` (conexão fechada) | na chamada | `Servidor MCP indisponivel` |
  | `ExceptionGroup` com `httpx2.TransportError` | no fim do bloco da sessão | `Servidor MCP indisponivel` |
  | `MCPError` `-32700`, sintetizado pelo SDK para um corpo que não é JSON | na chamada | `Resposta inesperada do servidor MCP` |
  | `pydantic.ValidationError` (resultado fora dos tipos do SDK, como um `resultType` desconhecido) | na chamada | `Resposta inesperada do servidor MCP` |
  | qualquer outro `MCPError` | na chamada | `Erro do servidor MCP: <code>` |

- **Restart do servidor entre a pausa e o retry**: nada a fazer. O retry abre uma sessão nova (A4) e
  ecoa o requestState guardado.

**Evidência**:

- O retry no wire:
  - `saida:"[A3 retry inputResponses]"` dá `{"servidor_mcp.servidor:escolha_de_sala": {"action": "accept", "content": {"sala": "sala-fusca"}}}`;
  - `saida:"[A3 retry requestState identico] true"` e `"[A3 retry arguments identicos] true"`;
  - `"[A3 retry resultado]"` mostra a reserva concluída.
- A recusa sai sem `content`, como no W11. `ElicitResult.content` tem padrão `None`
  (`SDK/mcp_types/_types.py:2023`), e o request é serializado com
  `model_dump(by_alias=True, mode="json", exclude_none=True)` (`session.py:560`). No spike,
  `saida:"[A3 decline inputResponses no wire] {"…": {"action": "decline"}}"` e
  `"[A3 decline resultado]"` dão `reservado: false` e `motivo: "recusado"`.
- Erro de JSON-RPC:
  - `jsonrpc_dispatcher.py:461`: `raise MCPError(code=outcome.code, message=outcome.message, data=outcome.data)`;
  - um corpo JSON-RPC com HTTP 400 também é lido (`streamable_http.py:398-417`);
  - `saida:"[A3 erro JSON-RPC (adulterado)]"` dá `-32602: Invalid or expired requestState`, e
    `"[A3 fora do contrato erro-jsonrpc-400]"` dá `-32099: segredo`. A mensagem e o `data` não chegam à
    Task (FR-029).
- Timeout:
  - `jsonrpc_dispatcher.py:442`: `raise MCPError(code=REQUEST_TIMEOUT, message=f"Request {method!r} timed out")`;
  - o relógio começa depois da escrita (`jsonrpc_dispatcher.py:408-414`);
  - o valor vem de `read_timeout_seconds` (`session.py:572-578`);
  - `saida:"[A3 timeout tentativa 1]"` e `"[A3 timeout tentativa 2]"` dão `-32001` em 2.0 s cada,
    contra um servidor que aceita a conexão e nunca responde. A sessão continua utilizável depois do
    timeout;
  - os timeouts padrão do `httpx2` são 30 s e 300 s (`SDK/mcp/shared/_httpx_utils.py:13-14` e `58`),
    longos demais para o validador. Por isso o agente define o seu.
- Falha de conexão **não** vira `MCPError`:
  - cada POST roda numa tarefa do task group do transporte (`streamable_http.py:680`,
    `tg.start_soon(self._run_request_post, …)`), e `_run_request_post` (`streamable_http.py:346-361`)
    não captura nada. O `httpx2.ConnectError` que sai do `stream_within_origin`
    (`streamable_http.py:370`) derruba o task group;
  - numa sessão longa:
    - `saida:"[A3 sessao longa sem servidor: na chamada]"` dá `CancelledError` em 2.0 s;
    - `"[A3 sessao longa: depois de o servidor subir]"` dá `-32000: Connection closed`. A sessão morreu
      e não volta com o servidor;
    - `"[A3 sessao longa: saida do async with]"` dá `ExceptionGroup(httpx2.ConnectError: All connection attempts failed)`;
  - num turno:
    - `saida:"[A3 turno sem servidor: saida do async with]"` dá o mesmo `ExceptionGroup` em 2.0 s;
    - `"[A3 turno sem servidor: desfecho decidido dentro do bloco] null"`;
    - `"[A3 turno seguinte com o servidor de volta] funcionou"`.
  - Os 2.0 s são o tempo que o Windows leva para recusar uma conexão no loopback. É o mesmo custo de
    `localhost` medido na A6.
- Exceções que atravessam o bloco saem embrulhadas pelo task group:
  `saida:"[A3 MCPError levantado dentro do async with]"` dá
  `ExceptionGroup(ExceptionGroup(MCPError code=-32602 …))`. Por isso o desfecho é decidido dentro do
  bloco.
- Corpos fora do contrato viram códigos sintetizados pelo transporte:
  - `streamable_http.py:463`: `PARSE_ERROR` com "Failed to parse JSON response";
    `saida:"[A3 fora do contrato json-invalido]"` dá `-32700`;
  - `streamable_http.py:426`: `INTERNAL_ERROR` com "Server returned an error response", para HTTP 400
    ou maior sem corpo JSON-RPC; `"[A3 fora do contrato html-500]"` dá `-32603`;
  - `streamable_http.py:444`: `INVALID_REQUEST` com "Unexpected content type";
    `"[A3 fora do contrato texto-200]"` dá `-32600`;
  - um resultado que não cabe nos tipos: `session.py:591` e `600` validam o resultado, e
    `"[A3 fora do contrato resulttype-desconhecido]"` dá `pydantic_core.ValidationError`.
- Restart:
  - `saida:"[A3 retry depois do restart, mesma sessao]"` conclui a reserva. A sessão ficou ociosa
    durante o restart, e a escolha foi validada contra as alternativas seladas na pausa;
  - `"[A3 retry depois do restart, turno novo]"` conclui com uma sessão nova, que é o desenho escolhido.
  - Os ids de reserva recomeçam porque o servidor reiniciado perdeu as reservas em memória, como fixa a
    feature 001.

**Limitação documentada (princípio X)**: o SDK sintetiza `-32603` para um HTTP 400 ou maior sem corpo
JSON-RPC e `-32600` para um content-type inesperado. Esses códigos não se distinguem de um erro real do
servidor. Nesses dois casos, a Task mostra `Erro do servidor MCP: -32603` ou `Erro do servidor MCP: -32600`,
e não a mensagem de resposta inesperada que a FR-030 pede para "corpo que não é JSON-RPC". O único corpo
fora do contrato que o agente consegue reconhecer é o JSON inválido (`-32700`). Distinguir os outros
exigiria ler a resposta HTTP por fora do SDK, o que seria reimplementar o transporte. O README registra
isso.

**Alternativas consideradas**: capturar `CancelledError` dentro do bloco para "salvar" a sessão. Foi
rejeitado porque o cancelamento vem do próprio task group, e engoli-lo deixa o código rodando num
escopo cancelado. O spike mostra que a sessão já morreu nesse ponto. Fazer retry automático em falha
de conexão também foi rejeitado: a FR-026 pede `Servidor MCP indisponivel`, e um retry automático
esconderia a falha.

---

## A4. Um cliente MCP por processo, por Task ou por turno

**Decisão**: **uma sessão por turno**. O turno de abertura faz `tools/list`, `resources/read` e
`tools/call`. Cada continuação aceita faz um `tools/call`. A sessão é aberta e fechada dentro da tarefa
do request A2A que causou o turno:

```text
async with streamable_http_client(MCP_URL) as (leitura, escrita):
    async with SessaoAgente(dispatcher=DespachanteComIds(leitura, escrita, IDS),
                            client_info=INFO, read_timeout_seconds=5.0) as sessao:
        sessao.adopt(DESCOBERTA_2026)
        desfecho = await <passos do turno>      # nunca deixa MCPError atravessar o bloco
```

- **Ids**: um contador do processo, `IDS = itertools.count(1)`. Um `JSONRPCDispatcher` derivado,
  `DespachanteComIds`, sobrescreve o método público `send_raw_request` e passa
  `opts["request_id"] = next(IDS)`. Os ids ficam únicos no processo inteiro, o que é desejável, e
  portanto únicos dentro de cada Task, com o retry sempre diferente do request que ele repete
  (FR-025 e SC-006).
- **`tools/call` por `send_request`**, e não por `call_tool`. O `send_request` é público e aplica o mesmo
  carimbo, timeout e validação de tipo. Ele não dispara o `tools/list` escondido do `call_tool`. Os
  campos do `structuredContent` que o agente usa são conferidos pela ponte (data-model).
- **Isolamento**: entre Tasks, só o contador é compartilhado. Ele é um iterador num único laço de
  eventos, sem disputa. O estado interno da sessão (cache de schemas, versão) morre com o turno.

**Evidência**:

- Ids por sessão: o `JSONRPCDispatcher` começa do zero (`jsonrpc_dispatcher.py:311`,
  `self._next_id = 0`, e `793-795`, `self._next_id += 1`). No spike,
  `saida:"[A4 primeira id da sessao 1] 1"` e `"[A4 primeira id da sessao 2] 1"`. Sem o contador, o
  retry num turno novo levaria o id 1, igual ao do `tools/list` da própria Task.
- A opção pública de id: `SDK/mcp/shared/dispatcher.py:82-83`, `request_id: RequestId` com a docstring
  "Send the request under this caller-supplied id instead of a dispatcher-minted one.", lida em
  `jsonrpc_dispatcher.py:344` (`supplied_id = opts.get("request_id")`). O `ClientSession` aceita o
  despachante pronto pelo parâmetro público `dispatcher=` (`session.py:421`). No spike:
  - `saida:"[A4 ids dos dois turnos (contador do processo)] [1, 2, 3, 4]"`;
  - `"[A4 metodos dos dois turnos] ["tools/list", "resources/read", "tools/call", "tools/call"]"`;
  - o turno seguinte continua a contagem (o último `tools/list` do spike tem `id=6`, e o 5 foi a
    tentativa que falhou sem servidor).
- O `tools/list` escondido:
  - `session.py:1101-1102`: `if isinstance(result, types.CallToolResult) and not result.is_error: await self.validate_tool_result(name, result)`;
  - `session.py:1125-1127`: `if name not in self._tool_output_schemas: … await self.list_tools()`;
  - no spike, `saida:"[A4 sessao sem tools/list: requests emitidos (metodo, com traceparent)] [["tools/call", true], ["tools/list", false]]"`.
    O request extra sai sem `traceparent` e repetiria a descoberta na continuação, contra a FR-020, a
    FR-023 e a SC-005.
- O que pesa contra as outras opções:
  - **Uma sessão para o processo**: ela multiplexa bem
    (`saida:"[A4 ids concorrentes na mesma sessao] [1, 2, 3, 4]"` e `"[A4 pausas independentes]"`), mas
    a primeira falha de conexão a derruba para todas as Tasks (A3). Reabri-la exigiria uma tarefa
    supervisora, porque o task group tem de ser encerrado pela tarefa que o abriu. Depois de reaberta,
    os ids recomeçam do 1, e uma Task que atravessa a reabertura pode repetir id.
  - **Uma sessão por Task**: os ids ficam únicos por Task sem contador, mas a sessão precisa sobreviver
    à pausa. Isso exige uma tarefa hospedeira por Task pausada, viva por tempo indeterminado e com um
    pool de conexões. A unicidade dos ids passaria a depender de manter o objeto vivo, o que o princípio
    III proíbe.
  - **Uma sessão por turno**: a falha fica presa ao turno, e o turno seguinte funciona
    (`saida:"[A3 turno seguinte com o servidor de volta] funcionou"`). O restart entre a pausa e o
    retry funciona por construção (`saida:"[A3 retry depois do restart, turno novo]"`). Nenhuma chamada
    depende de um cliente vivo (princípio III).

**Alternativas consideradas**: sobrescrever `JSONRPCDispatcher._allocate_id`, rejeitado por ser privado
quando existe a opção pública `request_id`. Reaproveitar a listagem da Task na sessão nova com
`_absorb_tool_listing`, rejeitado por ser privado e só necessário por causa do `call_tool`.

---

## A5. A2A v1.0: forma das mensagens, estados e erros

**Decisão**:

- **Forma**: exatamente a do W07 ao W10, o contrato de wire (princípio V). O resumo está em
  [contracts/README.md](contracts/README.md).
- **Métodos**: só `SendMessage` e `GetTask`. Qualquer outro, inclusive os nomes da v0.x
  (`message/send`, `tasks/get`), recebe `-32601`.
- **Erros**: os códigos e textos estão em [contracts/erros-jsonrpc.md](contracts/erros-jsonrpc.md).
  - Task desconhecida: `-32001` (TaskNotFoundError).
  - Task em estado terminal ou em processamento: `-32004` (UnsupportedOperationError).
  - `A2A-Version` com versão diferente de `1.0`: `-32009` (VersionNotSupportedError).
  - Padrão do JSON-RPC: `-32700`, `-32600`, `-32601` e `-32602`.
  - Os três erros do A2A levam `data` com um `google.rpc.ErrorInfo`.
- **HTTP**: 200 em toda resposta JSON-RPC, com sucesso ou erro. Método HTTP errado dá 405, e caminho
  desconhecido dá 404 (A6).
- **`A2A-Version`**: um header ausente ou vazio é atendido como `1.0`. Um header cujo `Major.Minor` não
  seja `1.0` recebe `-32009`.
- **Continuação**: um `contextId` que não corresponde ao da Task recebe `-32602`, e a Task não muda.
  Sem `contextId`, vale o da Task.
- **Espera**: o `SendMessage` sempre espera a Task chegar a um estado interrompido ou terminal
  (FR-014). O `configuration` é ignorado.

**Evidência** (seções da especificação A2A v1.0.0):

- §9.1: "PascalCase method names matching gRPC conventions (e.g., `SendMessage`, `GetTask`)" e
  "Content-Type: `application/json` for requests and responses".
- §9.4.1, resposta do SendMessage: o `result` contém um de `"task"` ou `"message"`. A tabela da §10.4.1
  diz "A `SendMessageResponse` MUST contain exactly one of the following: `task`, `message`". O W08 usa
  `result.task`.
- §9.4.3 e §10.4.3, GetTask: `params` com `id` (obrigatório) e `historyLength` (opcional). O
  `historyLength` está fora de escopo pela spec e é ignorado.
- §4.1.1 a §4.1.7, objetos:
  - Task: `id` e `status` obrigatórios; `contextId`, `artifacts`, `history` e `metadata` opcionais;
  - TaskStatus: `message` opcional ("A message associated with the status.");
  - Message: `messageId`, `role` e `parts` obrigatórios;
  - Part: "A `Part` MUST contain exactly one of the following: `text`, `raw`, `url`, `data`", sem
    campo `kind`;
  - Artifact: `artifactId` ("must be unique within a task") e `parts` ("Must contain at least one
    part.") obrigatórios.
- §4.1.3, estados: `TASK_STATE_COMPLETED`, `TASK_STATE_FAILED`, `TASK_STATE_CANCELED` e
  `TASK_STATE_REJECTED` têm "This is a terminal state."; `TASK_STATE_INPUT_REQUIRED` e
  `TASK_STATE_AUTH_REQUIRED` têm "This is an interrupted state.". §4.1.5, papéis: `ROLE_USER`
  ("The message is from the client to the server.") e `ROLE_AGENT`.
- §3.1.1: "Messages sent to Tasks that are in a terminal state (e.g., completed, canceled, rejected)
  cannot accept further messages", com `UnsupportedOperationError` na lista de erros.
- §3.4.2: "Agents **MUST** return a `TaskNotFoundError` if the provided `taskId` does not correspond to
  an existing task" e "Client-provided `taskId` values for creating new tasks is **NOT** supported".
- §3.4.3:
  - "The client continues the interaction by sending a new message with the same `taskId` and
    `contextId`";
  - "Agents **MUST** infer `contextId` from the task if only `taskId` is provided";
  - "Agents **MUST** reject messages containing mismatching `contextId` and `taskId`".
- §3.2.2: `returnImmediately`: "If `false` (default), the operation MUST wait until the task reaches a
  terminal … or interrupted … state before returning."
- §5.4, mapeamento de códigos: `TaskNotFoundError` `-32001`, `TaskNotCancelableError` `-32002`,
  `PushNotificationNotSupportedError` `-32003`, `UnsupportedOperationError` `-32004`,
  `ContentTypeNotSupportedError` `-32005`, `InvalidAgentResponseError` `-32006`,
  `ExtendedAgentCardNotConfiguredError` `-32007`, `ExtensionSupportRequiredError` `-32008` e
  `VersionNotSupportedError` `-32009`.
- §9.5, códigos padrão: `-32700` `JSONParseError`, `-32600` `InvalidRequestError`, `-32601`
  `MethodNotFoundError`, `-32602` `InvalidParamsError` e `-32603` `InternalError`.
- §3.3.2 e §9.5, `data`:
  - "Each object in the `data` array **MUST** include a `@type` key";
  - "Implementations **SHOULD** use well-known types such as `google.rpc.ErrorInfo`";
  - o exemplo tem `"@type": "type.googleapis.com/google.rpc.ErrorInfo"`, `"reason": "TASK_NOT_FOUND"`
    e `"domain": "a2a-protocol.org"`.

  O `reason` dos outros dois erros (`UNSUPPORTED_OPERATION` e `VERSION_NOT_SUPPORTED`) segue a mesma
  convenção. A página lida só traz o exemplo do primeiro.
- §3.6.1 e §3.6.2, versão:
  - "Clients MUST send the `A2A-Version` header with each request … (except for 0.3 Clients - 0.3
    will be assumed for empty header)";
  - "Agents MUST interpret empty value as 0.3 version";
  - "If the version is not supported by the interface, agents MUST return a `VersionNotSupportedError`".

  As seções lidas não dizem o que fazer com o header **ausente**.
- §4.1.1, ids: "Unique identifier (e.g. UUID)". O formato é livre, e o agente segue o dos exemplos
  (`task-`, `ctx-`, `msg-`, `art-` e 12 hex, FR-008).

**Desvio registrado**: atender o header ausente ou vazio como `1.0` contraria a leitura literal da
§3.6.2 para o valor vazio. É a decisão das Assumptions da spec: o validador não envia o header
(`validador/validar.py:129-131` monta só `Content-Type` e `traceparent`), e o agente fala só a `1.0`.

**HTTP 200 nos erros**: as seções 9.1 a 9.5 não fixam um status HTTP para o erro no binding JSON-RPC.
O mapeamento para 404 e 400 é do binding HTTP+JSON (§5.4, coluna "HTTP Status"), que o agente não
implementa. O validador lê o corpo nos dois casos (`validador/validar.py:64-70`).

**Alternativas consideradas**: `a2a-sdk`, rejeitado pela decisão de stack (JSON-RPC escrito à mão, sem
SDK de A2A). Aceitar o `contextId` divergente, rejeitado pela §3.4.3. Responder `-32009` ao header
ausente, rejeitado porque reprovaria o validador.

---

## A6. Starlette e uvicorn: rotas, header e bind

**Decisão**:

- **Rotas**:
  - `Route("/.well-known/agent-card.json", card, methods=["GET"])`;
  - `Route("/a2a", rpc, methods=["POST"])`.

  As duas são `async def`. O corpo é lido com `await request.body()` e `json.loads`, e um `ValueError`
  vira `-32700`.
- **Header**: `request.headers.getlist("traceparent")`, sem diferença de caixa no nome. A lista vazia
  significa header ausente.
- **Bind**: dois sockets criados pelo agente na porta 7300 e passados a
  `uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False)).serve(sockets=[…])`:
  - `127.0.0.1` é obrigatório, porque é a URL do card (W07). Se o bind falhar, o boot sai com código 1;
  - `::1` usa `IPV6_V6ONLY=1`. Se o bind falhar (IPv6 de loopback ausente), o agente avisa no stderr e
    segue só com `127.0.0.1`;
  - `SO_REUSEADDR` só fora do Windows, como faz o asyncio.

**Evidência**:

- Resolução no Windows: `saida:"[A6 getaddrinfo localhost] ["::1", "127.0.0.1"]"`.
- Só `127.0.0.1`: `saida:"[A6 host=127.0.0.1: GET card via localhost (status, segundos)] [200, 2.03]"`,
  contra 0.01 s por `127.0.0.1`. São cerca de 2 s por request do validador, que usa
  `http://localhost:7300` como padrão (`validador/validar.py:399`).
- Dois sockets:
  - `saida:"[A6 sockets 127.0.0.1 + ::1: escutando em] ["127.0.0.1", "::1"]"`;
  - `"[A6 sockets 127.0.0.1 + ::1: GET card via 127.0.0.1 (status, segundos)] [200, 0.0]"`;
  - `"[A6 sockets 127.0.0.1 + ::1: GET card via localhost (status, segundos)] [200, 0.0]"`.
- O uvicorn aceita sockets prontos pela API pública: `SDK/uvicorn/server.py:88`,
  `async def serve(self, sockets: list[socket.socket] | None = None)`, e `server.py:135-156`, que cria
  um servidor por socket ("Explicitly passed a list of open sockets").
- O asyncio só liga `SO_REUSEADDR` em POSIX. No CPython 3.10, `asyncio/base_events.py:1472` tem
  `reuse_address = os.name == 'posix' and sys.platform != 'cygwin'`. No Windows, essa opção deixaria
  outro processo ocupar a mesma porta.
- Rotas e métodos:
  - `saida:"[A6 GET /a2a (metodo nao permitido)] 405"`, `"[A6 POST no card (metodo nao permitido)]"`
    (405) e `"[A6 caminho desconhecido] 404"`;
  - o 405 vem de `SDK/starlette/routing.py:277-279`.
- Endpoint síncrono roda em threadpool: `SDK/starlette/routing.py:55`,
  `func if is_async_callable(func) else functools.partial(run_in_threadpool, func)`. Isso quebraria a
  atomicidade da A7.
- Header:
  - `saida:"[A6 POST /a2a com traceparent]"` mostra a lista com o valor;
  - `"[A6 POST /a2a com header TraceParent (caixa mista)]"` mostra o mesmo valor;
  - `"[A6 POST /a2a sem traceparent]"` mostra `[]`.

  `Headers.getlist` está em `SDK/starlette/datastructures.py:537`.
- Corpo: `SDK/starlette/requests.py:262-266` (`Request.json` é `json.loads(body)`), e
  `saida:"[A6 POST /a2a corpo invalido]"` mostra a resposta `-32700`.

**Alternativas consideradas**:

- `host="localhost"`: funcionou aqui (`saida:"[A6 host=localhost: escutando em] ["127.0.0.1", "::1"]"`),
  porque o asyncio liga um socket por endereço resolvido. Foi rejeitado porque depende do resolver: numa
  máquina em que `localhost` resolve só para `::1`, o `127.0.0.1` do card ficaria sem escuta.
- `host="::"` com dual stack: rejeitado porque o Windows liga `IPV6_V6ONLY` por padrão e porque
  escutaria em todas as interfaces.

---

## A7. Concorrência: duas continuações da mesma Task

**Decisão**: o próprio estado da Task faz o papel da trava. No handler de uma continuação, depois de
ler o corpo, o código faz três coisas sem nenhum `await` entre elas:

1. confere que a Task está em `TASK_STATE_INPUT_REQUIRED`;
2. confere a resposta contra a pendência;
3. acrescenta a mensagem do usuário ao histórico e muda o estado para `TASK_STATE_WORKING`.

No laço do asyncio, um trecho sem `await` não é intercalado com outra corrotina, e por isso é atômico.
A segunda continuação encontra `TASK_STATE_WORKING` e recebe `-32004`, sem retry e sem mudar a Task.

- Os endpoints são `async def` (A6), para que tudo rode no mesmo laço.
- A resposta fora do formato ou fora do `enum` (FR-034) também não tem `await`: acrescenta as duas
  mensagens e responde.
- Um `GetTask` durante o processamento devolve `TASK_STATE_WORKING` sem `message` (FR-012).

**Evidência**:

- Com o conferir e mudar sem `await` no meio: `saida:"[A7 conferir e mudar sem await: respostas]"` dá
  uma resposta `-32004` e uma `TASK_STATE_COMPLETED`, e
  `"[A7 conferir e mudar sem await: retries disparados] 1"`.
- O contraexemplo, com um `await` entre conferir e mudar: `saida:"[A7 await entre conferir e mudar: retries disparados] 2"`.
  As duas continuações passaram e disparariam dois retries com o mesmo requestState.

**Alternativas consideradas**: um `asyncio.Lock` por Task. Foi rejeitado porque a segunda continuação
ficaria esperando o fim da primeira e só então receberia o erro, o que é o mesmo desfecho com mais
latência, e porque cria uma segunda fonte de verdade ao lado do estado. Um `lock.locked()` sem espera
equivale a conferir o estado.

---

## A8. W3C Trace Context: validação e geração

**Decisão**: `ler_traceparent(valores: list[str]) -> Trace | None`, com estas regras:

1. Exatamente um header. Zero é ausente, e dois ou mais contam como inválido.
2. O valor, sem espaços nas pontas, começa com `([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})`,
   só com hexadecimal minúsculo.
3. Versão `ff`, trace-id todo em zeros ou parent-id todo em zeros: inválido.
4. Versão `00`: o valor tem exatamente 55 caracteres. Versão maior: aceita se o 56º caractere, quando
   existe, for `-`. Os campos desconhecidos são ignorados.
5. Válido: guarda-se o trace-id e as flags com só o bit `sampled` (`int(flags, 16) & 0x01`). O que sai
   para o servidor MCP é sempre versão `00`.

Nos requests ao servidor MCP:

- trace-id novo: `secrets.token_hex(16)`, gerado de novo se vier todo em zeros, com flags `01`;
- span-id novo em cada request: `secrets.token_hex(8)`, gerado de novo se vier todo em zeros ou igual ao
  span-id recebido no header do `SendMessage` corrente.

Um header inválido conta como ausente. Numa Task nova, ela ganha um trace novo. Numa continuação, ela
mantém o trace guardado (FR-040). O `tracestate` não é lido nem repassado, porque está fora de escopo.

**Evidência** (W3C Trace Context, Recommendation de 23/11/2021):

- §3.2.2: o formato tem `HEXDIGLC = DIGIT / "a" / "b" / "c" / "d" / "e" / "f" ; lowercase hex character`,
  com `trace-id = 32HEXDIGLC`, `parent-id = 16HEXDIGLC` e `trace-flags = 2HEXDIGLC`. Na versão 00, o
  header tem 55 caracteres.
- §3.2.2.1: "Version ff is invalid."
- §3.2.2.3, trace-id: "All bytes as zero (00000000000000000000000000000000) is considered an invalid
  value" e "If the trace-id value is invalid … vendors MUST ignore the traceparent."
- §3.2.2.4, parent-id: "All bytes as zero (0000000000000000) is considered an invalid value" e
  "Vendors MUST ignore the traceparent when the parent-id is invalid (for example, if it contains
  non-lowercase hex characters)."
- §3.2.4, versões futuras:
  - "If the size of the header is shorter than 55 characters, the vendor should not parse the header
    and should restart the trace";
  - "Vendors MUST NOT parse or assume anything about unknown fields for this version";
  - "Vendors MUST use these fields to construct the new traceparent field according to the highest
    version of the specification known to the implementation (in this specification it is 00)".
- §4.3, passo 2.iii: "If either trace-id, parent-id or trace-flags are invalid, the vendor creates a new
  traceparent header and deletes tracestate."
- §3.2.2.5.2: "The behavior of other flags … is not defined and is reserved for future use. Vendors MUST
  set those to zero". §4.3, passo 2.ii: "Vendors will set all unparsed / unknown trace-flags to 0 on
  outgoing requests."
- §3.2.1: "Vendors MUST expect the header name in any case (upper, lower, mixed)". O Starlette já é
  insensível à caixa (A6).
- §8.2 (não normativa): "Randomly generated value of trace-id SHOULD be preferred"; §6.1: "Random number
  generators MUST NOT rely on any information that can potentially be user-identifiable". Daí o uso de
  `secrets`.
- §4.3, passo 4.i: "The value of property parent-id MUST be set to a value representing the ID of the
  current operation". O W3C não exige um span novo por request; a FR-041 exige, e isso é compatível com
  a §3.4 ("Update parent-id … should be considered a default").
- Vários headers `traceparent`: a página não traz regra. Tratá-los como inválidos evita escolher um
  deles arbitrariamente.
- Spike:
  - `saida:"[A8 valido W08]"` dá o trace-id e `01`; `"[A8 flags 00]"` dá `00`;
    `"[A8 flags ff (bits reservados)]"` dá `01`;
  - `"[A8 maiusculo]"`, `"[A8 trace-id zerado]"`, `"[A8 span-id zerado]"`, `"[A8 versao ff]"`,
    `"[A8 versao 00 com campo extra]"`, `"[A8 versao 01 colada]"`, `"[A8 curto]"`, `"[A8 lixo]"`,
    `"[A8 dois headers]"` e `"[A8 ausente]"` dão `null`;
  - `"[A8 versao 01 com campo extra]"` é aceito;
  - `"[A8 1000 span-ids novos distintos e diferentes do recebido] true"`.

**Ajuste em relação ao texto da FR-040**: a FR-040 fala em guardar "as flags do header". O plano guarda
só o bit `sampled`, porque o W3C manda zerar os outros bits na saída. Para os valores que o validador e
os exemplos usam (`01`), o resultado é o mesmo.

---

## A9. Dependências diretas

**Decisão**: a partir de `agente/`, `uv add starlette==1.7.0 uvicorn==0.54.0 httpx2==2.14.0 pydantic==2.14.4`.
O `pyproject.toml` fica com `mcp==2.3.0` mais esses quatro, todos com `==` (princípio IX).

| Pacote | Importado em | Para quê |
|--------|--------------|----------|
| `mcp==2.3.0` | `cliente_mcp.py` | `ClientSession`, `streamable_http_client`, `JSONRPCDispatcher`, `MCPError` e `mcp.types` |
| `starlette==1.7.0` | `a2a.py` | `Starlette`, `Route`, `Request` e `JSONResponse` |
| `uvicorn==0.54.0` | `__main__.py` | `Config` e `Server.serve(sockets=…)` |
| `httpx2==2.14.0` | `cliente_mcp.py` | `httpx2.TransportError`, para reconhecer a queda do transporte (A3) |
| `pydantic==2.14.4` | `cliente_mcp.py` | `TypeAdapter` do `send_request` e `ValidationError` |

**Evidência**:

- O `uv.lock` atual tem duas versões de cada pacote por marcador de Python:
  - `starlette` 1.7.0 para `python_full_version < '3.11'` e 1.10.0 a partir da 3.11;
  - `uvicorn` 0.54.0 e 0.55.0;
  - `httpx2` 2.14.0 e 2.16.2.

  O venv 3.10 do projeto usa as primeiras (`SDK/starlette-1.7.0.dist-info`,
  `SDK/uvicorn-0.54.0.dist-info` e `SDK/httpx2-2.14.0.dist-info`).
- Numa cópia de `agente/pyproject.toml` e `agente/uv.lock` fora do repo, `uv add starlette==1.7.0 uvicorn==0.54.0`
  respondeu "Resolved 38 packages", com uma única entrada `starlette` e uma única `uvicorn` no lock. O
  `uv add httpx2==2.14.0` também resolveu com uma única entrada. O `mcp` exige só limites inferiores
  (`SDK/mcp-2.3.0.dist-info/METADATA`: `httpx2>=2.10.0`, `starlette>=0.27; python_version < '3.14'`,
  `uvicorn>=0.31.1`, `pydantic>=2.12.0`).
- A feature 001 fez o mesmo com o `uvicorn==0.54.0` (`servidor-mcp/pyproject.toml`).
- Os tipos MCP vêm de `mcp.types`, que espelha `mcp_types` (`SDK/mcp/types/__init__.py:1-4`, "This
  module mirrors the standalone `mcp_types` package exactly"). Assim `mcp-types` não precisa virar
  dependência direta.

---

## A10. Python 3.10

**Decisão**:

- **Grupos de exceção**: o `anyio` levanta `exceptiongroup.ExceptionGroup`, o backport instalado para
  `python_full_version < '3.11'`. A ponte o captura com `except Exception` e percorre `.exceptions`
  recursivamente para achar um `httpx2.TransportError`. Não há `except*`.
- **Estados**: constantes `str` em `tarefas.py`, sem `StrEnum`.
- **Tempo**: nenhum `timestamp` no `TaskStatus`, que é opcional na §4.1.2 e ausente do W08 ao W10.
  Assim não há `datetime.UTC`.
- **Sintaxe**: anotações `X | None` (PEP 604, válidas em tempo de execução na 3.10),
  `dataclass(slots=True)` (3.10), sem `typing.Self` e sem `tomllib`.

**Evidência**: `saida:"[A3 turno sem servidor: saida do async with]"` foi capturado com
`except Exception` no venv 3.10 e inspecionado pela função `descrever` do spike, que percorre
`.exceptions`. O `uv.lock` traz `exceptiongroup` com o marcador `python_full_version < '3.11'` na
dependência do `anyio`.
