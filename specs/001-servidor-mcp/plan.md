# Implementation Plan: Servidor MCP da central de salas

**Branch**: `main`, sem branch dedicada; feature em `specs/001-servidor-mcp` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-servidor-mcp/spec.md`

## Summary

O servidor MCP da central de salas é um processo Python 3.10 em `servidor-mcp/`. Ele atende MCP
2026-07-28 em Streamable HTTP, sem sessão e com resposta JSON, em `127.0.0.1:7301/mcp`, e expõe:

- as tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala`;
- o resource `politica://uso`.

Ele é construído sobre o SDK oficial `mcp==2.3.0`. O `MCPServer` gera os schemas do W01 a partir de
modelos pydantic. O `reservar_sala` resolve o conflito por MRTR com `Resolve` + `Elicit` +
`ElicitationResult`. O requestState é selado pelo `RequestStateSecurity` do SDK (AES-256-GCM, TTL de
600 s, ligado aos argumentos por digest) com a chave de `REQUEST_STATE_SECRET`.

A pesquisa (`research.md`, R10) mostrou que o resolver do SDK roda de novo no retry. Se ele
recalculasse o conflito, quebraria a FR-031 (reservar a sala original quando o conflito some) e a
FR-032 (nova pausa em vez de `Sala escolhida indisponivel`). O desenho resolve isso selando no
requestState, por um middleware do SDK, a lista exata de alternativas oferecidas na pausa. No retry,
o resolver refaz a mesma pergunta a partir dessa lista, e o SDK valida a resposta contra o schema
original. A disponibilidade da sala escolhida é checada só na tool.

Um middleware ASGI próprio registra cada request no stderr, inclusive os rejeitados pela validação
do envelope.

## Technical Context

**Language/Version**: Python 3.10 (`servidor-mcp/.python-version`), com `requires-python = ">=3.10"`.
Sem recursos posteriores à 3.10 (R12).

**Primary Dependencies**: todas diretas e com `==` (R13):

- `mcp==2.3.0`: `MCPServer`, `Resolve`, `Elicit`, `ElicitationResult`, `RequestStateSecurity`,
  middleware e Streamable HTTP;
- `uvicorn==0.54.0`: importado em `__main__.py`;
- `pydantic==2.14.4`: modelos de saída e `create_model`.

Os tipos de wire vêm de `mcp.types`. Starlette (1.7.0) é só transitivo e não é importado.

**Storage**: memória. Os arquivos `dados/salas.json`, `dados/reservas.json` e
`dados/politica-de-uso.md` são lidos no boot, sem escrita (FR-006 e FR-007).

**Testing**: `pytest==9.2.0` (grupo dev) só para as regras puras de `dominio.py`: janela, duração,
sobreposição e ordem das alternativas (princípio XII). O teste de integração é o
`validador/validar.py`, verificações 1 a 20. Os cenários manuais estão em
[quickstart.md](quickstart.md).

**Target Platform**: processo local em Windows 11, que é o ambiente de desenvolvimento, e também
Linux e macOS. Escuta em `127.0.0.1`, e o SDK libera o Host `localhost:*`.

**Project Type**: web-service (servidor MCP sobre HTTP), com um processo, sem frontend.

**Performance Goals**: nenhuma meta. O validador usa timeout de 30 s, e cada request é
processamento em memória.

**Constraints**:

- sem sessão de protocolo, com o `_meta` completo em todo request;
- resposta `application/json` única;
- nada guardado entre a pausa e o retry;
- determinismo (FR-037);
- mensagens exatas;
- nenhum segredo no código.

**Scale/Scope**: 5 salas, um processo e uso de demonstração. Concorrência de escrita está fora de
escopo.

**Configuração por ambiente**:

| Variável | Obrigatória | Padrão | Regra |
|----------|-------------|--------|-------|
| `REQUEST_STATE_SECRET` | sim | — | hex; pelo menos 32 bytes decodificados; senão o boot falha com código 1 (FR-034) |
| `MCP_PORT` | não | `7301` | inteiro de 1 a 65535 |
| `MCP_PATH` | não | `/mcp` | caminho do endpoint |

## Constitution Check

*GATE: verificado antes da Fase 0 e de novo depois da Fase 1.*

| Princípio | Antes da pesquisa | Depois do desenho |
|-----------|-------------------|-------------------|
| I. Protocolo acima de domínio | ✅ Dados em memória a partir de `dados/`, sem ORM, banco ou camada de serviço | ✅ `dominio.py` são funções puras mais uma lista mutável (`Estado`) |
| II. Dois processos, só HTTP | ✅ Só `servidor-mcp/`. Nada é importado de `agente/` | ✅ C12 do quickstart verifica |
| III. Sem sessão de protocolo | ✅ Modo moderno sem sessão do SDK | ✅ R5 e R6: versão e capabilities lidas do envelope de cada request, sem `Mcp-Session-Id` |
| IV. Determinismo e zero LLM | ✅ Nenhum provedor de LLM | ✅ Alternativas ordenadas por `(capacidade, id)`, ids sequenciais e schema renderizado de forma determinística. Só o requestState varia (nonce) |
| V. Contrato e aceite | ✅ `exemplos/`, `dados/` e `validador/` só lidos | ✅ `contracts/` referencia `exemplos/wire/` sem copiar. C12 confere `git diff` |
| VI. Mensagens únicas | ✅ `mensagens.py` | ✅ Tabela em [contracts/mensagens.md](contracts/mensagens.md) |
| VII. requestState selado e opaco | ✅ Chave do env, com 32 bytes ou mais, e falha no boot | ✅ R4: AES-256-GCM e HKDF, `bytes.fromhex`, boot com código 1. As alternativas seladas vão cifradas dentro do mesmo envelope |
| VIII. Observabilidade mínima | ✅ stderr, sem OpenTelemetry | ✅ R7: middleware ASGI. O `opentelemetry-api` é transitivo do SDK, e o servidor não o configura nem cria spans |
| IX. Versões travadas | ✅ `pyproject.toml` + `uv.lock` existentes | ✅ `uvicorn==0.54.0` e `pydantic==2.14.4` como diretas, `pytest==9.2.0` no dev (R13) |
| X. Limitação do SDK documentada | ✅ A verificar na pesquisa (FR-026, FR-032, FR-033) | ✅ Nenhuma limitação bloqueia: FR-026 e FR-032 saem como a spec deseja (R5, R10). O middleware usa um ponto de extensão documentado do SDK e não reescreve o protocolo |
| XI. Rastreabilidade e higiene | ✅ `specs/` documenta o processo e cita só fontes versionadas | ✅ O spike fica em `specs/` como evidência do research. O código não cita ids. C12 verifica |
| XII. Testes enxutos | ✅ pytest só para domínio | ✅ O MRTR é coberto pelo validador e pelos cenários C5 a C10, sem testes de integração em pytest |
| XIII. Pausa é estado nomeado | ✅ Nada em memória entre a pausa e o retry | ✅ A `ContextVar` vale só durante o request, e tudo o que o retry precisa viaja no requestState |

**Resultado**: o gate passa, sem violações a justificar.

## Project Structure

### Documentation (this feature)

```text
specs/001-servidor-mcp/
├── spec.md
├── plan.md              # este arquivo
├── research.md          # R1–R14 com evidência
├── data-model.md        # entidades, modelos de wire, estado selado e transições
├── quickstart.md        # guia de validação (C1–C12)
├── contracts/
│   ├── README.md        # referência a exemplos/wire/ como contrato de wire
│   ├── tools.md         # contrato de cada tool e do resource, por caso
│   └── mensagens.md     # tabela de textos exatos
├── spike/               # evidência reproduzível do research
│   ├── spike_mrtr.py
│   ├── schema_consulta.py
│   └── saida.txt
├── checklists/requirements.md
└── tasks.md             # gerado por /speckit-tasks
```

### Source Code (repository root)

```text
servidor-mcp/
├── .python-version          # 3.10 (já existe)
├── pyproject.toml           # já existe; recebe uvicorn, pydantic e pytest via uv add, e [tool.pytest.ini_options]
├── uv.lock                  # já existe; atualizado pelo uv
├── servidor_mcp/
│   ├── __init__.py
│   ├── __main__.py          # boot: lê e valida o env, cria o servidor, envolve com o log, chama uvicorn.run
│   ├── servidor.py          # criar_servidor(chave), tools, resource, resolver, middleware selar_ofertadas, modelos de wire
│   ├── dominio.py           # DIR_DADOS, carga, Estado, regras puras
│   ├── mensagens.py         # constantes de texto (contracts/mensagens.md)
│   └── log_requests.py      # wrapper ASGI de log no stderr
└── tests/
    └── test_dominio.py      # janela, duração, sobreposição, ordem das alternativas
```

**Structure Decision**: um único projeto Python em `servidor-mcp/`, com o pacote `servidor_mcp`. É
executado com `uv run python -m servidor_mcp` a partir de `servidor-mcp/`. O pacote não é instalado:
o `pyproject.toml` não declara `[build-system]`, e o `-m` resolve pelo diretório corrente. O pytest
encontra o pacote por `[tool.pytest.ini_options] pythonpath = ["."]` e `testpaths = ["tests"]`. Os
dados ficam fora do pacote, em `<repo>/dados/`, resolvidos por `Path(__file__).resolve().parents[2]`.

## Desenho

### Responsabilidades por módulo

- **`mensagens.py`**: só as constantes de [contracts/mensagens.md](contracts/mensagens.md). Nenhum
  outro módulo tem literal de mensagem.
- **`dominio.py`**: `DIR_DADOS`; `carregar(diretorio) -> Estado`; `Estado.criar_reserva`; as funções
  puras `instante`, `dentro_da_janela`, `duracao_ok`, `sobrepoe`, `conflitos`, `alternativas` e
  `validar_pedido` (ordem da FR-010, passos 1 a 5). Não importa `mcp`.
- **`servidor.py`**:
  - modelos de wire (`SalaOut`, `ListaDeSalas`, `ConflitoOut`, `Disponibilidade`, `ReservaOut`) e
    de decisão (`Livre`, `Falha`);
  - `schema_escolha(alternativas)` (R1);
  - `_rodada: ContextVar`;
  - o middleware `selar_ofertadas` e o resolver `escolha_de_sala`, ambos de módulo (R10, R14);
  - as funções das tools e do resource;
  - `criar_servidor(chave: bytes) -> MCPServer`, que carrega o `Estado` e instancia
    `MCPServer("central-de-salas", version="1.0.0", request_state_security=RequestStateSecurity(keys=[chave], ttl=600), middleware=[selar_ofertadas], log_level="WARNING")`.
    Depois registra as tools com `add_tool(..., description=DESC_*)` e o resource com
    `mime_type="text/markdown"`.
  - Os erros de negócio são devolvidos como `CallToolResult(is_error=True, content=[TextContent(text=…)])`,
    com o texto exato e sem prefixo (R2).
- **`log_requests.py`**: um wrapper ASGI puro (R7) que registra uma linha por `POST`:

  ```text
  mcp method=<m> id=<id> alvo=<name|uri|-> traceparent=<valor|ausente> retry=<sim|nao>
  ```

  Ele drena e reinjeta o corpo, e os escopos que não são `http` (lifespan) passam direto. Nunca
  registra o requestState.
- **`__main__.py`**:
  - valida `REQUEST_STATE_SECRET` (ausente, não hex ou curto), e no caso de falha escreve a mensagem
    no stderr e sai com código 1;
  - valida `MCP_PORT` e lê `MCP_PATH`;
  - monta o app com `criar_servidor(chave).streamable_http_app(streamable_http_path=caminho, json_response=True, stateless_http=True)`
    e o envolve com `log_requests`;
  - imprime a linha de boot no stderr e chama `uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning", access_log=False)`.

### Fluxo do `reservar_sala` (resumo; detalhes em research R10 e data-model)

```text
HTTP POST ─► log_requests (stderr) ─► SDK: envelope _meta e headers (-32602/-32020)
          ─► RequestStateBoundary (abre e verifica o estado: -32602)
          ─► selar_ofertadas (entrada: {"sdk", "ofertadas"} ─► _rodada.ofertadas; requestState = sdk)
          ─► Tool.run ─► escolha_de_sala
                 ├─ passos 1–5 falham ─────────────► Falha(msg)
                 ├─ retry (_rodada.ofertadas) ─────► Elicit(MENSAGEM_PERGUNTA, schema_escolha(ofertadas))
                 ├─ sem conflito ──────────────────► Livre()
                 ├─ conflito, sem alternativa ─────► Falha(SEM_ALTERNATIVAS)
                 └─ conflito com alternativas ─────► _rodada.ofertadas = alts; Elicit(...)
             SDK: digest da pergunta, capability (-32021) e validação da resposta contra o schema
          ─► corpo da tool: Declined/Cancelled ─► recusado | Falha ─► isError | Livre ─► reserva pedida
                            | EscolhaDeSala ─► ocupada? isError SALA_INDISPONIVEL : reserva escolhida
          ◄─ selar_ofertadas (saída: input_required ─► requestState = {"sdk", "ofertadas"})
          ◄─ RequestStateBoundary (sela com AES-GCM, TTL e digest dos argumentos)
```

### Decisões de spec confirmadas pela pesquisa

| Requisito | O que a spec deixou ao plan | Decisão |
|-----------|-----------------------------|---------|
| FR-026 | depende de quando o SDK verifica a capability | Só quando vai perguntar (R5). O caminho livre, os erros e o conflito sem alternativa não exigem elicitation. Nada a documentar como limitação |
| FR-027 e FR-031 | alternativas seladas ou reconstituídas | Seladas no requestState pelo middleware (R10) |
| FR-030 | rejeitar ou usar os valores originais | Rejeitar: o SDK liga o estado ao digest dos argumentos e responde `-32602` (R10) |
| FR-032 | possível só se o SDK permitir | Permite, com o desenho selado (R10). Não há limitação a documentar |
| FR-033 | confirmar o comportamento do SDK | Sala não ofertada ou `content` sem `sala` dão `isError` com o texto do SDK. Sem a chave emitida, o SDK faz nova pausa. Nunca `-32602` (R10) |

### Ajustes aplicados à spec

- **FR-033 e a clarificação correspondente** (aplicado em 2026-11-28): o parêntese
  "(erro `-32602` ou nova pausa)" foi trocado pelo comportamento confirmado no R10: `isError` com o
  texto do SDK quando a sala não foi oferecida ou o `content` não traz `sala`, e nova pausa, com as
  mesmas alternativas, quando `inputResponses` não traz a chave emitida.

## Complexity Tracking

Não há violação da constituição.

Um ponto de atenção, que não é violação: o middleware `selar_ofertadas` depende da API de
`ServerMiddleware`, marcada como provisória no SDK (`server.py:284-286`). Isso é mitigado pela
versão travada `mcp==2.3.0` e pelos cenários C5, C8 e C9 do quickstart.
