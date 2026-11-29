# Research: Servidor MCP da central de salas

**Feature**: `specs/001-servidor-mcp` | **Data**: 2026-11-28 | **SDK**: `mcp==2.3.0` (revisão 2026-07-28)

## Convenções

- `SDK/` abrevia `servidor-mcp/.venv/Lib/site-packages/`. As citações usam `arquivo:linhas` e um
  trecho literal.
- **Spike** é o experimento em `specs/001-servidor-mcp/spike/spike_mrtr.py`. Ele sobe servidores
  uvicorn reais em threads e fala HTTP com `urllib`, com os mesmos headers e `_meta` do validador. A
  saída filtrada está em `spike/saida.txt`. `spike/schema_consulta.py` compara o schema de
  `consultar_disponibilidade` com o W01. Para reproduzir, a partir da raiz do repo:

  ```text
  servidor-mcp/.venv/Scripts/python.exe -I specs/001-servidor-mcp/spike/spike_mrtr.py .
  servidor-mcp/.venv/Scripts/python.exe -I specs/001-servidor-mcp/spike/schema_consulta.py .
  ```

- A citação `saida:"[rótulo]"` aponta para a linha do `saida.txt` que começa com esse rótulo.
- O spike tem duas variantes do servidor. A **ingênua** recalcula tudo no retry. A **selada** é o
  desenho escolhido em R10.

## Resumo das decisões

| # | Pergunta | Decisão |
|---|----------|---------|
| R1 | requestedSchema dinâmico | `create_model` + `Literal[tuple(alternativas)]`. O título do modelo é removido, e `const` vira `enum` de um item |
| R2 | Curto-circuito do resolver | O resolver devolve `Livre` ou `Falha` (valores comuns, não marcadores). A tool converte `Falha` em `CallToolResult(isError=True)` com o texto exato |
| R3 | accept, decline e cancel | O parâmetro anotado `ElicitationResult[Any]` recebe a união. A tool ramifica com `isinstance` |
| R4 | Chave e restart | `RequestStateSecurity(keys=[bytes.fromhex(REQUEST_STATE_SECRET)], ttl=600)`. Sobrevive a restart. A chave padrão não sobrevive. Estado adulterado ou expirado gera `-32602` com HTTP 400 |
| R5 | Erros de protocolo | O SDK já produz `-32602`/400, `-32021`/400 (com `data`) e `-32020`/400. A capability só é verificada quando o servidor vai perguntar |
| R6 | Transporte | `streamable_http_app(streamable_http_path=…, json_response=True, stateless_http=True)` servido pelo uvicorn |
| R7 | Log no stderr | Middleware ASGI próprio que drena e reinjeta o corpo. O hook do SDK não vê os requests rejeitados pela validação do envelope |
| R8 | Tool e resource inexistentes | Tool: `isError` com HTTP 200 (aceito pela V06). Resource: `-32602` com HTTP 400 |
| R9 | Texto igual ao structured | Sim: o SDK serializa o mesmo modelo com `indent=2` |
| R10 | Retry | O resolver roda de novo e a resposta é validada contra o schema dessa rodada, preso por digest à pergunta original. Os argumentos ficam ligados por digest. **Desenho: alternativas ofertadas seladas no requestState por um middleware do SDK** |
| R11 | CRLF no checkout | Ler `dados/` com `read_text(encoding="utf-8")`, que normaliza para `\n` |
| R12 | Python 3.10 | `Literal[tuple(...)]`, `Z` trocado por `+00:00`, `timezone(timedelta(hours=-3))` |
| R13 | Dependências diretas | `mcp==2.3.0`, `uvicorn==0.54.0` e `pydantic==2.14.4`. Dev: `pytest==9.2.0`. Tipos MCP via `mcp.types` |
| R14 | Chave do inputRequests | `module:qualname` do resolver, ou seja `servidor_mcp.servidor:escolha_de_sala` |

---

## R1. requestedSchema com enum dinâmico

**Decisão**: o modelo da escolha é criado a cada pedido com
`create_model("EscolhaDeSala", __config__=ConfigDict(json_schema_extra=<remove "title">), sala=(Literal[tuple(alternativas)], Field(title="Sala", description="Sala alternativa escolhida", json_schema_extra=<const→enum>)))`.
Com isso o schema sai idêntico ao do W03, e uma alternativa única sai como `enum` de um item.

**Evidência**:

- O SDK renderiza o schema a partir do modelo pydantic: `SDK/mcp/server/elicitation.py:91-100`,
  `json_schema = schema.model_json_schema(schema_generator=_ElicitationJsonSchema)`, seguido de
  `_validate_rendered_properties(json_schema)`. O `Elicit` guarda o modelo e
  `_render_request` monta `ElicitRequestFormParams(message=…, requested_schema=json_schema)`
  (`SDK/mcp/server/mcpserver/resolve.py:109-118` e `711-715`).
- Sem ajuste, o pydantic põe `title` no topo, coisa que o W03 não tem, e usa `const` para um
  `Literal` de um valor só:
  - `saida:"[R1 cru ['sala-fusca', 'sala-mirante']]"` dá `{"properties": {"sala": {"description": …, "enum": ["sala-fusca", "sala-mirante"], "title": "Sala", "type": "string"}}, "required": ["sala"], "title": "EscolhaDeSala", "type": "object"}`
  - `saida:"[R1 cru ['sala-mirante']]"` dá `"sala": {"const": "sala-mirante", …}`
- Com os dois `json_schema_extra`:
  - `saida:"[R1 render ['sala-fusca', 'sala-mirante']]"` dá `{"properties": {"sala": {"description": "Sala alternativa escolhida", "enum": ["sala-fusca", "sala-mirante"], "title": "Sala", "type": "string"}}, "required": ["sala"], "type": "object"}`
  - `saida:"[R1 render ['sala-mirante']]"` dá `"enum": ["sala-mirante"]`
  - `saida:"[W03 igual exceto requestState e chave?] true"` mostra que o resultado inteiro do W03
    coincide.
- Por que não manter `const`: o gate do SDK aceita `const` só porque o `StringSchema` ignora chaves
  extras (`SDK/mcp_types/_v2025_11_25/__init__.py:1155-1165`: `model_config = ConfigDict(extra="ignore")`,
  sem campo `const`). Um cliente conforme leria esse campo como texto livre, e não como escolha
  restrita. O validador aceita os dois formatos (`validador/validar.py:230`), mas `enum` é o único
  que a spec de elicitation define para seleção (`UntitledSingleSelectEnumSchema`, `:1571`).
- O `Literal` valida: `saida:"[R1 Literal rejeita fora do enum] ValidationError"`.
- Python 3.10 não aceita `Literal[*alts]` (desempacotamento em subscrito é da 3.11). `Literal[tuple(alts)]`
  é equivalente e rodou no venv 3.10 do projeto.

**Alternativas consideradas**: um modelo fixo com `sala: str` e checagem manual, rejeitado porque o
enum precisa estar no schema (V14) e perderia a validação do SDK (FR-033). Montar o dict do schema à
mão, rejeitado porque o `Elicit` exige um modelo e o SDK valida a resposta contra esse modelo.

---

## R2. Curto-circuito do resolver e `isError` com texto exato

**Decisão**: o resolver `escolha_de_sala(sala, inicio, fim)` é assíncrono e devolve um de três
valores:

- `Falha(mensagem)`, para erro de validação (passos 1 a 5) ou conflito sem alternativa;
- `Livre()`, quando não há conflito;
- `Elicit(MENSAGEM_PERGUNTA, schema_escolha(alternativas))`, quando há conflito com alternativas.

A tool recebe o resultado e, para `Falha`, devolve
`CallToolResult(content=[TextContent(text=mensagem)], is_error=True)`, com o texto exato e sem
prefixo.

**Evidência**:

- Um valor que não é marcador não pergunta nada. Ele vira um `AcceptedElicitation` sem validação e
  não vai para o requestState: `resolve.py:558-564`, `if _is_marker(result): … else: outcome = _accepted(result)`,
  e o comentário "Plain outcomes are not persisted in `request_state`". Ver também `resolve.py:655-661`
  (`AcceptedElicitation[Any].model_construct(data=data)`).
- A capability só é exigida no caminho que pergunta (R5). No spike, com `clientCapabilities` vazio:
  - `saida:"[R5 livre com caps {}]"` reserva normalmente;
  - `saida:"[R5 erro de validacao com caps {}]"` dá `isError` com `Sala inexistente: sala-delorean`;
  - `saida:"[R5 sem alternativa com caps {}]"` dá `isError` com `Sem alternativas disponiveis no intervalo`.
- Um `CallToolResult` devolvido pela tool passa direto, e o structured só é validado quando não é
  erro: `SDK/mcp/server/mcpserver/utilities/func_metadata.py:204-207`,
  `if isinstance(result, CallToolResult): if output_model is not None and not result.is_error: … return result`.
  No spike, `saida:"[R2 isError via CallToolResult]"` dá `"text": "Sala inexistente: sala-delorean"`.
- Levantar `ToolError` também funciona, mas o SDK acrescenta um prefixo:
  `SDK/mcp/server/mcpserver/tools/base.py:208-210`, `raise ToolError(f"Error executing tool {self.name}: {exc}")`,
  e `server.py:456` põe `str(exc)` no texto. No spike, `saida:"[R2 isError via ToolError]"` dá
  `"Error executing tool explode: Sala inexistente: sala-delorean"`. A spec tolera o prefixo
  (FR-014), mas o texto exato é mais limpo para o agente, que repassa a mensagem ao usuário.

**Alternativas consideradas**: o resolver levantar `ToolError`, rejeitado por causa do prefixo. O
resolver devolver `None` para "livre", rejeitado porque misturaria "sem decisão" com "livre". Tipos
explícitos tornam o ramo da tool legível.

---

## R3. accept, decline e cancel

**Decisão**: o parâmetro da tool é
`decisao: Annotated[ElicitationResult[Any], Resolve(escolha_de_sala)]`. A tool ramifica assim:

- `DeclinedElicitation` ou `CancelledElicitation` resultam em `ReservaOut(reservado=False, motivo="recusado")`;
- `AcceptedElicitation` cujo `data` seja `Falha`, `Livre` ou o modelo `EscolhaDeSala` segue o
  caminho correspondente.

**Evidência**:

- `SDK/mcp/server/elicitation.py:22-45` define a união: `AcceptedElicitation(action="accept", data)`,
  `DeclinedElicitation(action="decline")`, `CancelledElicitation(action="cancel")` e
  `ElicitationResult = TypeAliasType("ElicitationResult", AcceptedElicitation[T] | DeclinedElicitation | CancelledElicitation, …)`.
- A anotação decide se o consumidor recebe a união ou só o dado: `resolve.py:18-23`,
  "`Annotated[ElicitationResult[T], Resolve(fn)]` -> the full outcome; the consumer branches on
  accept/decline/cancel", enquanto "`Annotated[T, Resolve(fn)]` -> unwrapped `T`; decline/cancel
  aborts the call". A detecção fica em `_wants_union`, `resolve.py:311-324`.
- A ação vem da resposta do cliente: `resolve.py:625-642` trata `accept` (valida o `content`),
  `decline` e o restante como `cancel`.
- No spike:
  - `saida:"[  R3 tool recebeu (selada)] DeclinedElicitation"` e `saida:"[W11 decline igual?] true"`
    mostram o resultado inteiro do W11;
  - `saida:"[R3 cancel]"` mostra `motivo: "recusado"` e `isError: false`;
  - `saida:"[  R3 tool recebeu (selada)] Accepted data=Livre:Livre()"` mostra que o curto-circuito
    também chega como `AcceptedElicitation`.

**Alternativas consideradas**: a anotação sem a união (`Annotated[EscolhaDeSala, …]`), rejeitada
porque o SDK transformaria a recusa em erro (`_unwrap`, `resolve.py:645-648`), e o W11 exige
`complete` sem erro.

---

## R4. RequestStateSecurity com a chave do env

**Decisão**: `MCPServer("central-de-salas", version="1.0.0", request_state_security=RequestStateSecurity(keys=[chave], ttl=600))`,
com `chave = bytes.fromhex(os.environ["REQUEST_STATE_SECRET"])`. O boot falha com mensagem no stderr
e código de saída 1 em três casos: variável ausente, valor que não é hex, ou menos de 32 bytes
decodificados.

**Evidência**:

- O codec é AES-256-GCM, com chave derivada por HKDF-SHA256 de um segredo de pelo menos 32 bytes:
  - `SDK/mcp/server/request_state.py:182-184`, `HKDF(algorithm=SHA256(), length=32, salt=None, info=_KDF_INFO).derive(secret)`;
  - `:187-196`, "Tokens are encrypted, not merely signed, so clients cannot read the state";
  - `:208-214`, `if len(k) < 32: raise ValueError(...)`.

  A derivação é determinística e não usa nada do processo, então a mesma chave abre o estado em
  outro processo.
- Uma `str` passada em `keys` vira `k.encode()` (`:205`). Os 64 caracteres hex seriam usados como
  bytes ASCII. Como a FR-034 pede o valor decodificado, o código passa `bytes.fromhex(...)`.
- A chave padrão é gerada no boot: `:139-149`, `RequestStateSecurity.ephemeral()` faz
  `cls(keys=[os.urandom(32)], …)`, e o comentário diz "state minted before a restart or by another
  worker is rejected". O `MCPServer` instala essa chave quando `request_state_security` é omitido
  (`SDK/mcp/server/mcpserver/server.py:237-245`).
- O TTL padrão já é 600 s (`request_state.py:122`, `ttl: float = 600.0`). O plano passa o valor
  explícito. A expiração é checada em `:388-389` (`if … not (now < exp): _reject(ctx.method, "expired")`).
- Estado adulterado, expirado, de outra chave ou de outros argumentos gera sempre a mesma resposta
  congelada: `:261-268`, `raise MCPError(code=INVALID_PARAMS, message="Invalid or expired requestState", data={"reason": "invalid_request_state"})`.
  O motivo real só aparece no log do servidor (`logger.warning("requestState rejected on %s: %s", …)`).
- Alterar o último caractere é detectado: o base64url é decodificado de forma estrita (`:174-179`,
  `if _b64u(raw) != text: raise ValueError("non-canonical base64url")`) e a tag GCM cobre o resto
  (`:246-248`).
- O boundary verifica o estado antes de qualquer middleware do usuário ou handler (`:333-337` e
  `:353-362`). A ordem de instalação está em `server.py:245-248`: "User middleware runs inside the
  SDK's built-ins (OpenTelemetry, then the request-state boundary)". Isso cumpre a FR-029, inclusive
  na recusa.
- No spike:
  - `saida:"[R10(a)+R4 selada: retry apos restart, conflito sumiu]"` mostra o retry, num servidor novo
    com a mesma chave, concluindo a reserva;
  - `saida:"[R4 chave padrao (efemera): retry apos restart]"` dá `-32602`, com o log `unknown key`;
  - `saida:"[R4 expirado (ttl=1s, retry em 1.5s)]"` dá `-32602`, com o log `expired`;
  - `saida:"[R4 adulterado (6 finais)]"` e `saida:"[R4 adulterado (ultimo char)]"` dão
    `{"http": 400, "error": {"code": -32602, "message": "Invalid or expired requestState", …}}`, com o
    log `seal`.

**Alternativas consideradas**: passar o hex como `str`, rejeitado por divergir da FR-034. Um codec
próprio, rejeitado porque o embutido já cobre integridade, confidencialidade, expiração e ligação
aos argumentos.

---

## R5. Erros de protocolo e o momento da checagem de capability

**Decisão**: não há tratamento próprio. O SDK já produz os três erros com o status HTTP certo. A
capability de elicitation é verificada só quando o resolver vai de fato perguntar, então o caminho
livre, os erros de validação e o conflito sem alternativa funcionam sem ela. A FR-026 sai como a spec
deseja, e o princípio X não precisa ser acionado.

**Evidência**:

- `_meta` incompleto: `SDK/mcp/shared/inbound.py:440-444`,
  `if missing := [key for key in (PROTOCOL_VERSION_META_KEY, CLIENT_CAPABILITIES_META_KEY) if key not in meta]: return InboundLadderRejection(code=INVALID_PARAMS, …)`.
  O status vem da tabela em `:308-318` (`INVALID_PARAMS: 400`, `HEADER_MISMATCH: 400`,
  `MISSING_REQUIRED_CLIENT_CAPABILITY: 400`) e é aplicado em `SDK/mcp/server/_streamable_http_modern.py:191`.
  No spike, `saida:"[R5 sem protocolVersion]"` e `saida:"[R5 sem clientCapabilities]"` dão
  `{"http": 400, "error": {"code": -32602, …}}`. A versão e as capabilities saem do envelope de cada
  request (`_streamable_http_modern.py:443-457`, `Connection.from_envelope(...)` por request).
- Header divergente: `inbound.py:448-471` (`HEADER_MISMATCH`, que é `-32020` em
  `SDK/mcp_types/jsonrpc.py:73`). No spike, `saida:"[R5 Mcp-Method divergente]"` e
  `saida:"[R5 Mcp-Name divergente]"` dão `{"http": 400, "error": {"code": -32020, …}}`.
- `-32021`: `resolve.py:673-708` (`_require_capability`) levanta
  `MCPError(code=MISSING_REQUIRED_CLIENT_CAPABILITY, message=f"Client did not declare the {name} capability required by resolver {key!r}", data={"requiredCapabilities": {"elicitation": {"form": {}}}})`.
  `tools/base.py:195-201` repassa o `MCPError` como erro JSON-RPC, e não como `isError`. No spike,
  `saida:"[W06 http/code/data]"` dá `{"http": 400, "code": -32021, "data": {"requiredCapabilities": {"elicitation": {"form": {}}}}, …, "data_igual": true}`.
  A mensagem cita a chave do resolver, que varia (FR-005).
- Momento da checagem: `resolve.py:604-613`. `_require_capability` só é chamado quando
  `answer is None`, depois que o corpo do resolver decidiu perguntar. Um valor comum nunca chega ao
  `_fulfil` (`:558-564`). A prova empírica são as três linhas `R5 … com caps {}` citadas em R2. No
  retry com resposta válida a capability não é exigida de novo.

**Alternativas consideradas**: checar o `_meta` ou a capability à mão, rejeitado. Duplicaria o
transporte e violaria o princípio X.

---

## R6. Streamable HTTP stateless com resposta JSON

**Decisão**: `app = mcp.streamable_http_app(streamable_http_path=MCP_PATH, json_response=True, stateless_http=True)`,
envolvido pelo middleware de log e servido com `uvicorn.run(app, host="127.0.0.1", port=MCP_PORT, log_level="warning", access_log=False)`.
Os padrões são `MCP_PORT=7301` e `MCP_PATH=/mcp`.

**Evidência**:

- Um request com `MCP-Protocol-Version` moderno vai sempre para a entrada sem sessão:
  `SDK/mcp/server/streamable_http_manager.py:192-198`,
  `if pv is not None and pv not in HANDSHAKE_PROTOCOL_VERSIONS: await handle_modern_request(...)`. O
  `stateless_http=True` cobre os clientes legados (`:201-202`) e garante que nenhum caminho cria
  sessão.
- Não há `Mcp-Session-Id`: `_streamable_http_modern.py:7-9`, "no `initialize` handshake, no
  `Mcp-Session-Id`, one JSON-RPC request in, one JSON-RPC response out", e `:389`, "Never sets
  `Mcp-Session-Id`".
- Resposta JSON: `:465-473`, `if json_response and req.method != "subscriptions/listen": … await _write(msg, …)`,
  que grava `media_type="application/json"` (`:197-201`). Sem `json_response`, o modo SSE só devolve
  JSON se o handler terminar dentro da janela de 15 s (`:499-510`). Por isso `json_response=True` é o
  que garante a FR-002.
- Host: com `host="127.0.0.1"`, o SDK liga a proteção contra DNS rebinding e libera `localhost:*`
  (`SDK/mcp/server/lowlevel/server.py:752-757`). O validador usa `http://localhost:7301`.
- No spike:
  - `saida:"[R6 tools/list http] 200"`;
  - `saida:"[R6 content-type] application/json"`;
  - `saida:"[R6 mcp-session-id presente?] false"`;
  - `saida:"[W01 result iguais exceto tools?] true"`: o SDK gera `cacheScope`, `ttlMs` e
    `_meta.serverInfo` sozinho;
  - `saida:"[W02 igual?] true"`: igualdade do corpo inteiro, inclusive o `id`.

**Alternativas consideradas**: `mcp.run(transport="streamable-http", …)`, rejeitado porque não
permite envolver o app ASGI com o middleware de log.

---

## R7. Log de cada request no stderr

**Decisão**: `log_requests.py` expõe um wrapper ASGI puro, sem importar starlette, aplicado por fora
do app do SDK. Em um `POST`, ele drena as mensagens `http.request` do `receive`, monta o corpo,
registra uma linha no `sys.stderr` com `flush` e chama o app com um `receive` que entrega o corpo
uma vez e depois delega ao `receive` original (que traz o `http.disconnect`).

O formato da linha é:

```text
mcp method=<método> id=<id> alvo=<name|uri|-> traceparent=<valor|ausente> retry=<sim|nao>
```

O corpo que não for JSON gera `mcp corpo-invalido`. O valor do requestState nunca é registrado.

**Evidência**:

- O hook nativo (`ServerMiddleware`, `SDK/mcp/server/context.py:146-160`) roda dentro de
  `serve_one`. A validação do envelope rejeita `_meta` incompleto e header divergente antes disso
  (`_streamable_http_modern.py:443-446`: `verdict = classify_inbound_request(...)`;
  `if isinstance(verdict, InboundLadderRejection): await _write_rejection(...); return`). Os requests
  rejeitados, que a FR-036 manda registrar, nunca chegariam ao hook.
- O SDK lê o corpo com `await request.body()` (`:410`), que consome o `receive`. O replay resolve isso.
- No spike, `saida:"[R7 corpo reinjetado funciona (tools/list 200, rejeitado 400)] [200, 400]"`. As
  linhas `saida:"[R7 linha]"` incluem o request rejeitado `id=78` e o retry com `retry=sim`.
- O `traceparent` vem de `params._meta.traceparent`, que é onde o validador o envia
  (`validador/validar.py:86-87`), e não de um header.

**Alternativas consideradas**: o `ServerMiddleware` do SDK, rejeitado por não ver os rejeitados.
Logging via `logging` do SDK, rejeitado porque o SDK não registra id nem traceparent. Starlette
`BaseHTTPMiddleware`, rejeitado porque importaria starlette (dependência direta a mais) e não ajuda a
reler o corpo.

---

## R8. Tool e resource inexistentes

**Decisão**: aceitar o comportamento do SDK.

- Tool inexistente: `isError: true` com `Unknown tool: <nome>` e HTTP 200. A V06 aceita `-32602` ou
  `isError`.
- Resource inexistente: `-32602` com HTTP 400 e `data.uri`, nunca `contents` vazio (V08).

**Evidência**:

- `SDK/mcp/server/mcpserver/tools/tool_manager.py:72`, `raise ToolError(f"Unknown tool: {name}")`.
  `server.py:446-456` converte em `CallToolResult(content=[TextContent(type="text", text=str(exc))], is_error=True)`.
  No spike, `saida:"[R8 tool inexistente]"` dá `{"http": 200, "resultType": "complete", "isError": true, "text": "Unknown tool: voar_delorean"}`.
- `SDK/mcp/server/mcpserver/resources/resource_manager.py:127`, `raise ResourceNotFoundError(f"Unknown resource: {uri}")`.
  `server.py:469-475`, `code = INVALID_PARAMS if isinstance(err, ResourceNotFoundError) else INTERNAL_ERROR; raise MCPError(code=code, message=str(err), data={"uri": str(params.uri)})`.
  No spike, `saida:"[R8 resource inexistente]"` dá `{"http": 400, "error": {"code": -32602, "message": "Unknown resource: politica://inexistente", "data": {"uri": "politica://inexistente"}}}`.
- O resource existente bate com o W05 (`saida:"[W05 igual?] true"`).

---

## R9. O bloco de texto é o JSON do structuredContent

**Decisão**: as tools devolvem o modelo pydantic de saída, e o SDK gera os dois campos. Os modelos
não usam alias nem serializador próprio, para que os dois coincidam.

**Evidência**:

- `func_metadata.py:209`, `unstructured_content = _convert_to_content(result)`, e `:652-653`,
  `result = pydantic_core.to_json(result, fallback=str, indent=2).decode()`: o texto vem do próprio
  objeto devolvido.
- `:218-226`, `structured_content = validated.model_dump(mode="json", by_alias=True)`: o structured
  vem do mesmo objeto, validado.
- No spike:
  - `saida:"[R9 json.loads(text)==structured] true"`;
  - `saida:"[R9 text == json.dumps(structured, indent=2)] true"`;
  - os retornos de W02, W04 e W11 coincidem com o texto do contrato, inclusive a formatação
    (`saida:"[W02 igual?] true"` e `saida:"[W11 decline igual?] true"`).
- Os schemas gerados pelo SDK a partir desses modelos coincidem com o W01 para as três tools: o
  laço `W01 diff` do spike não imprimiu nada para `listar_salas` e `reservar_sala`, e
  `spike/schema_consulta.py` imprime `consultar_disponibilidade igual a W01: True`.

---

## R10 (crítica). O retry

### Respostas diretas

1. **O resolver roda de novo?** Sim, a cada rodada. Ver `resolve.py:13-16`: "Resolver bodies may
   re-run on every round; a recorded outcome is consulted only when the body asks its question again,
   so a resolver's own computation always wins over anything the client echoes back in
   `request_state`". Ver também `:488-491`. O estado do SDK guarda só as respostas e os digests das
   perguntas (`_State`, `:754-760`), e não as alternativas nem o resultado do resolver (`:562-564`,
   "Plain outcomes are not persisted").
2. **Contra qual schema a resposta é validada?** Contra o `marker.schema` do `Elicit` devolvido pelo
   resolver **nesta rodada** (`resolve.py:628-633`,
   `data = marker.schema.model_validate(answer.content)`). Antes disso, o SDK só aceita a resposta se
   a pergunta renderizada agora tiver o mesmo digest da pergunta feita na pausa (`:594-595`,
   `q = _request_digest(request)`, e `:604-609`,
   `if answer is not None and res.asked.get(key) != q: logger.info("Discarding the answer … the question changed since it was asked"); answer = None`).
   O digest é o SHA-256 da mensagem com o `requestedSchema` (`:743-751`), selado no estado
   (`_encode_state(res.persist, asked)`, `:510-512`). Se a pergunta mudou, a resposta é descartada e
   a pergunta é refeita.
3. **Os argumentos ficam ligados ao estado?** Sim. O envelope selado leva método, nome da tool e o
   SHA-256 dos argumentos canonicalizados (`request_state.py:271-282`,
   `_b64u(hashlib.sha256(compact_json(args, sort_keys=True).encode()).digest()[:16])`, e
   `:436-444`). No retry, `:390-392` faz
   `if claims.get("m") != ctx.method or claims.get("t") != target or claims.get("a") != args_digest: _reject(ctx.method, "request binding")`.
   No spike, `saida:"[R10 argumentos divergentes]"` dá `-32602` com HTTP 400. A FR-030 fica no
   caminho "rejeitar", e a V18 passa por `bool(erro(resposta))`.

### Os dois caminhos errados aparecem no desenho ingênuo

Na variante ingênua, o resolver recalcula conflito e alternativas a cada rodada. O spike reproduz
os dois defeitos:

- **(b) a lista recalculada muda.** O fluxo é: pausa para `sala-garagem` das 14h às 15h com
  `[sala-fusca, sala-mirante]`, depois outra pessoa reserva `sala-fusca`, depois chega o retry
  escolhendo `sala-fusca`. Na rodada do retry o resolver oferece `[sala-mirante]`, o digest muda, o
  SDK descarta a resposta (log "Discarding the answer … the question changed since it was asked") e
  devolve **nova pausa**, em vez da FR-032. Ver
  `saida:"[R10(b) ingenua: sala ofertada ocupada antes do retry]"`:
  `{"resultType": "input_required", … "enum": ["sala-mirante"]}`. Se a pergunta não mudasse e a sala
  escolhida já não estivesse no enum recalculado, cairia no `isError` de schema do SDK (FR-033).
  Nos dois casos a FR-032 não é alcançada.
- **(a) o conflito some.** O fluxo é: pausa para `sala-porao` das 10h às 11h, com o conflito causado
  por uma reserva criada em memória; depois o processo reinicia com a mesma chave e a reserva se
  perde; depois chega o retry escolhendo `sala-garagem`. O resolver não vê conflito, devolve `Livre`,
  e a tool reserva **`sala-porao`**, a sala pedida originalmente. Isso viola a FR-031. Ver
  `saida:"[R10(a)+R4 ingenua: retry apos restart, conflito sumiu]"`: `"sala": "sala-porao"`.

### Desenho escolhido: alternativas seladas no requestState

O requestState carrega, ao lado do estado do SDK, a lista exata de alternativas oferecidas na pausa.
O resolver, no retry, refaz a mesma pergunta a partir dessa lista. Assim o digest coincide e a
validação do SDK roda contra o schema original. A disponibilidade da sala escolhida é checada só na
tool. Componentes, todos em `servidor.py`:

1. **`_rodada: ContextVar[dict | None]`**, que vale só durante um request. Não há memória entre
   requests (FR-028, princípio XIII).
2. **Middleware `selar_ofertadas`**, instalado com `MCPServer(..., middleware=[selar_ofertadas])`.
   Ele roda dentro do boundary do SDK, que já verificou ou ainda vai selar o estado
   (`server.py:245-248`). O `ServerMiddleware` documenta o uso para "observe, refuse, or rewrite
   messages before they reach a handler" (`server.py:278-287`) e para reescrever params via
   `call_next(replace(ctx, params=...))` (`SDK/mcp/server/context.py:156-158`). Ele só atua em
   `tools/call`:
   - **Entrada**: se `params.requestState` existe, o valor já é o texto puro verificado pelo
     boundary. O middleware lê `{"sdk": <estado do SDK>, "ofertadas": [...]}`, guarda `ofertadas` em
     `_rodada` e repassa `requestState = <estado do SDK>`, intacto. Se o envelope interno estiver
     malformado (só possível com um formato antigo do próprio servidor), a resposta é
     `-32602 "Invalid or expired requestState"`.
   - **Saída**: se o resultado é `input_required` (o resultado chega como `dict`, ver
     `saida:"[  mw tipo do resultado (selada)] dict"` e `request_state.py:411-421`)
     e `_rodada` tem `ofertadas`, o middleware troca `requestState` por
     `compact_json({"sdk": <estado do SDK>, "ofertadas": [...]})`. O boundary, que é a camada externa,
     sela esse texto com AES-GCM, TTL e o digest dos argumentos.
3. **Resolver `escolha_de_sala`**:
   - Valida os passos 1 a 5 com os argumentos, que no retry são comprovadamente os originais. As
     regras dependem só deles e de dados imutáveis, então o resultado é o mesmo da pausa.
   - **Se `_rodada` tem `ofertadas` (retry)**: devolve `Elicit(MENSAGEM_PERGUNTA, schema_escolha(ofertadas))`
     **sem consultar o conflito atual**.
   - **Senão (primeira rodada)**: sem conflito devolve `Livre()`. Com conflito e sem alternativas
     devolve `Falha(SEM_ALTERNATIVAS)`. Com alternativas, grava `_rodada["ofertadas"] = alternativas`
     e devolve o `Elicit`.
4. **Tool `reservar_sala`**: com `AcceptedElicitation[EscolhaDeSala]`, verifica a sala escolhida
   contra as reservas atuais. Se ela estiver ocupada, devolve `isError` com
   `Sala escolhida indisponivel no intervalo` (FR-032). Se estiver livre, cria a reserva nela com
   `inicio`, `fim` e `responsavel` dos argumentos (FR-031).

### Como o desenho evita os dois caminhos

- **(a)**: no retry o resolver nunca chega ao ramo `Livre`, porque o ramo do retry vem antes da
  consulta de conflito. A tool só reserva na sala pedida quando recebe `Livre`, o que só acontece na
  primeira rodada. No spike, `saida:"[R10(a)+R4 selada: retry apos restart, conflito sumiu]"` dá
  `"sala": "sala-garagem"`, a sala escolhida. É o mesmo retry que a variante ingênua resolveu
  reservando `sala-porao`.
- **(b)**: a pergunta do retry é montada com as `ofertadas` seladas, então é idêntica à da pausa. O
  digest coincide (`resolve.py:604-609`) e o SDK valida a resposta contra o enum original
  (`:628-633`). Uma sala oferecida passa pela validação e chega à tool, que encontra a sala ocupada e
  responde a FR-032. No spike, `saida:"[R10(b) selada: sala ofertada ocupada antes do retry]"` dá
  `{"resultType": "complete", "isError": true, "text": "Sala escolhida indisponivel no intervalo"}`.
  O mesmo vale para o requestState reapresentado depois de já ter reservado, em
  `saida:"[R10(b) selada: estado reapresentado, sala ofertada agora ocupada]"`.
- **FR-033 continua com o SDK**: uma sala não oferecida, ou um `content` sem `sala`, falha na
  validação do schema original e vira `isError` com o texto do SDK (`resolve.py:628-633` e
  `tools/base.py:208-210`). Uma `inputResponses` sem a chave emitida faz o SDK perguntar de novo
  (`resolve.py:610-613`). Nesse caso a nova pausa repete as mesmas `ofertadas`, porque o middleware
  as sela de novo. Ver:
  - `saida:"[R10/FR-033 sala nao oferecida]"`, que dá `isError` com
    `"Error executing tool reservar_sala: Resolver '…' received an accepted elicitation whose content does not match the requested schema"`;
  - `saida:"[R10/FR-033 content sem sala]"`, com o mesmo resultado;
  - `saida:"[R10/FR-033 inputResponses sem a chave emitida]"`, que dá `input_required` com
    `enum: ["sala-fusca", "sala-mirante"]`.

  **Nenhum dos três casos produz `-32602`.** A spec cita `-32602` como possibilidade, mas o
  comportamento confirmado é `isError` nos dois primeiros e nova pausa no terceiro. A spec foi
  ajustada (ver "Ajustes aplicados à spec" no `plan.md`).
- **O restante do ciclo não muda**: no spike, a selada reproduz o W03 (sem o requestState e a
  chave), o W04, o W06 (código, HTTP e `data`) e o W11 inteiro.

### Alternativas consideradas

| Desenho | Por que foi rejeitado |
|---------|------------------------|
| Ingênuo (recalcular no retry) | Viola a FR-031 em (a) e a FR-032 em (b), como o spike demonstra |
| Recalcular no retry, aceitando qualquer sala livre com capacidade suficiente | Aceitaria uma sala que nunca foi oferecida. A FR-031 exige pertencer às ofertadas na pausa |
| Reconstruir a lista original casando o digest `asked` do estado interno do SDK com as subsequências candidatas | Funciona, mas lê o formato interno `_State` v3 (`resolve.py:97`, `_STATE_VERSION = 3`) e funções privadas (`_request_digest`, `_render_request`). Quebra em silêncio a cada mudança interna do SDK. O desenho escolhido trata o estado do SDK como opaco |
| `InputRequiredResult` montado à mão, sem `Resolve` | `tools/base.py:91-97` proíbe misturar os dois. Perderia o `-32021` com `requiredCapabilities`, a validação da resposta pelo SDK (FR-033) e o digest da pergunta, e contraria a stack decidida (`Resolve` + `Elicit`) |
| Guardar as alternativas em memória por pausa | Viola a FR-028 e o princípio XIII, e não sobrevive a restart |

**Risco aceito**: a assinatura do `ServerMiddleware` é marcada como "Provisional - the signature may
change in a 2.x minor release" (`server.py:284-286`). A versão está travada (`mcp==2.3.0`), e o
validador (V13 a V19) e os cenários manuais de restart e FR-032 do `quickstart.md` detectam qualquer
quebra.

---

## R11. Quebras de linha no checkout (achado extra)

**Decisão**: carregar `dados/*.json` e `dados/politica-de-uso.md` com `Path.read_text(encoding="utf-8")`.
O resource devolve esse texto, que fica com `\n` em qualquer checkout.

**Evidência**: neste clone `git config core.autocrlf` é `true`, e `git ls-files --eol dados/` mostra
`i/lf w/crlf`, ou seja, CRLF no disco. O W05 traz `\n`, e `read_text` usa newline universal, que
normaliza. No spike, `saida:"[W05 igual?] true"` foi obtido lendo o arquivo CRLF dessa forma. Ler
bytes crus devolveria `\r\n` e quebraria o W05 em clones Windows.

---

## R12. Restrições do Python 3.10 (achado extra)

- `datetime.fromisoformat` não aceita `Z` na 3.10, então o código troca um `Z` final por `+00:00`
  antes. Um valor sem `tzinfo` depois do parse (sem fuso, ou só a data, que vira meia-noite ingênua)
  é data inválida.
- Fuso fixo `timezone(timedelta(hours=-3))`. Para UTC, usar `timezone.utc` (não há `datetime.UTC`).
- `Literal[tuple(alternativas)]` (R1). Não usar `StrEnum`, `typing.Self`, `except*` nem `tomllib`.
- O spike rodou no interpretador do venv (`cpython-3.10-windows-x86_64`).

---

## R13. Dependências diretas (achado extra)

**Decisão**: a tabela abaixo lista as dependências diretas, todas com `==`. As entradas novas vêm de
`uv add`.

| Pacote | Versão | Por quê |
|--------|--------|---------|
| `mcp` | `2.3.0` | já declarado |
| `uvicorn` | `0.54.0` | importado em `__main__.py`. Mesma versão do `uv.lock` |
| `pydantic` | `2.14.4` | importado diretamente (modelos de saída, `create_model`, `Field`, `ConfigDict`). Mesma versão do `uv.lock` |
| `pytest` (grupo dev) | `9.2.0` | versão resolvida por `uv pip compile` para Python 3.10 em 2026-11-28 |

Os tipos de wire (`CallToolResult`, `TextContent`, `INVALID_PARAMS`) vêm de `mcp.types`, que é um
espelho exato de `mcp_types` (`SDK/mcp/types/__init__.py:1-24`, "every name is the same object").
Assim `mcp-types` não vira dependência direta. Starlette não é importado, porque o middleware de log
é ASGI puro.

---

## R14. Chave do `inputRequests` (achado extra)

**Decisão**: o resolver é uma função de módulo em `servidor.py`. A chave emitida é
`servidor_mcp.servidor:escolha_de_sala`, estável entre processos.

**Evidência**: `resolve.py:461-472`, `return f"{module}:{qualname}"`, um valor "Worker-stable … the
key carries no `id(...)`". No spike, o resolver é uma closure e a chave sai
`__main__:montar.<locals>.escolha_de_sala` (`saida:"[W03 chave emitida]"`), o que mostra que closure
e módulo mudam a chave. O W03 usa `__main__:escolha_de_sala`, e a diferença é permitida (FR-005 e
SC-002). A mensagem do `-32021` cita essa chave.

---

## Log do SDK no stderr

`MCPServer(..., log_level="WARNING")` mantém no stderr os avisos do SDK, como
`requestState rejected on tools/call: seal`, que mostram só o motivo (`request_state.py:263`), e
descarta o INFO por request (`Processing request of type …`). A linha própria do R7 é a fonte da
FR-036.
