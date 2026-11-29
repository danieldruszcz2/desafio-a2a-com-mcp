---

description: "Lista de tarefas da feature servidor-mcp, em quatro fatias com checkpoint"
---

# Tasks: Servidor MCP da central de salas

**Input**: documentos de desenho em `specs/001-servidor-mcp/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: pytest só para as regras puras de `dominio.py` (princípio XII e plan). O teste de integração é o
`validador/validar.py`, e os cenários manuais estão no quickstart. Não há teste pytest de transporte, de
tools nem de MRTR.

**Organização**: quatro fatias sequenciais, S1 a S4. Cada uma termina num checkpoint verificado contra um
servidor recém-iniciado, e só depois dele a fatia fica pronta para o commit, que o usuário faz manualmente. Dentro das fatias, as tarefas seguem as user
stories da spec:

| Fatia | Fases | Stories | Checkpoint |
|-------|-------|---------|------------|
| S1 | 1, 2 e 3 | US1, e a parte da US5 que o SDK já resolve | validador `PASS 02` a `PASS 08` |
| S2 | 4 | US2 | pytest, mais `PASS 10` a `PASS 12` |
| S3 | 5 | US3 | `PASS 01`, `PASS 09` e replay do W02 |
| S4 | 6 | US4 e o restante da US5 | `PASS 01` a `PASS 20`, C4 a C11 do quickstart e os retries fora do caminho feliz |
| — | 7 | polimento | C3 completo, C12 e um clone limpo |

## Formato: `[ID] [P?] [Story] Descrição`

- **[P]**: pode rodar em paralelo, porque usa outro arquivo e não depende de tarefa incompleta
- **[Story]**: user story da spec (US1 a US5)
- Caminhos relativos à raiz do repositório

## Convenções

- **Servidor recém-iniciado**: um processo novo, iniciado com `cd servidor-mcp && uv run python -m servidor_mcp`
  e com `REQUEST_STATE_SECRET` exportada conforme a "Preparação" do quickstart. O validador e o replay criam
  reservas, então cada rodada de checkpoint sobe um processo novo.
- **Validador**: rode `python validador/validar.py --mcp http://localhost:7301 --agente http://localhost:7300`
  a partir da raiz, com o agente desligado. Nesta feature as verificações 21 a 36 sempre falham, e o código
  de saída é 1. Cada checkpoint confere só as linhas `PASS NN` que lista.
- **Ferramenta de ensaio**: `scripts/cenarios.py`, só com a biblioteca padrão. Ela cresce em S2, S3 e S4.
- **Busca de higiene** (Git Bash, a partir da raiz), que deve sair vazia. O código não carrega ids de
  requisito, de tarefa, de user story, de verificação ou de fatia, porque a rastreabilidade fica nas specs:

  ```bash
  grep -rnE '\b(FR|SC)-[0-9]{3}\b|\bT[0-9]{3}\b|\b(US|V|W|R|C|S)[0-9]{1,2}\b' \
    servidor-mcp/servidor_mcp servidor-mcp/tests servidor-mcp/pyproject.toml
  ```
- **Commits**: nenhuma tarefa executa `git add`, `git commit` nem `git push`. Todo commit é feito manualmente pelo usuário. Ao fim de cada fatia a execução para e entrega três coisas: a lista de caminhos a versionar, o comando `git add` por caminho e uma mensagem de commit sugerida.
- **Busca de resíduo do spike**, que deve sair vazia:

  ```bash
  grep -rnE 'achado|variante|montar\(|Rodando|com_log|schema_cru|explode|ingenu|mcp_types|type: ignore|noqa|sys\.argv|[Ss]pike|[Ee]xperim' \
    servidor-mcp/servidor_mcp servidor-mcp/tests
  grep -rnE '^\s*assert ' servidor-mcp/servidor_mcp
  ```

- **Regra de escrita**: os arquivos de `specs/001-servidor-mcp/spike/` são só evidência. Todo código é
  escrito a partir do plan, do data-model e dos contratos, e nunca copiado do spike. Código, comentários e
  docstrings não citam ids de requisito, de tarefa, de fatia ou de verificação: a rastreabilidade fica
  nas specs (princípio XI).

---

## Phase 1: Setup (Fatia S1)

**Purpose**: esqueleto do pacote e dependências travadas

- [X] T001 Criar o pacote `servidor-mcp/servidor_mcp/` com um `__init__.py` vazio, e o diretório `servidor-mcp/tests/`, conforme a "Project Structure" do plan. O pacote não é instalado: `servidor-mcp/pyproject.toml` continua sem `[build-system]`, e o `python -m` resolve o pacote pelo diretório corrente.
- [X] T002 Em `servidor-mcp/`, rodar `uv add "uvicorn==0.54.0" "pydantic==2.14.4"` e `uv add --dev "pytest==9.2.0"`. Conferir duas coisas:
  - `servidor-mcp/pyproject.toml` só tem dependências com `==`: `mcp==2.3.0`, `uvicorn==0.54.0` e `pydantic==2.14.4`, mais `pytest==9.2.0` no grupo `dev`;
  - `servidor-mcp/uv.lock` foi atualizado sem mudar essas versões.
- [X] T003 Acrescentar a `servidor-mcp/pyproject.toml` a seção `[tool.pytest.ini_options]`, com `pythonpath = ["."]` e `testpaths = ["tests"]`.

---

## Phase 2: Foundational (Fatia S1)

**Purpose**: mensagens, carga dos dados, log, criação do servidor e boot. Tudo isso é usado por todas as stories.

**⚠️ CRITICAL**: nenhuma tarefa de story começa antes desta fase terminar.

- [X] T004 [P] Criar `servidor-mcp/servidor_mcp/mensagens.py` só com as constantes de `specs/001-servidor-mcp/contracts/mensagens.md`, com o texto copiado caractere a caractere da tabela:
  - negócio: `SALA_INEXISTENTE` (com `{}`), `DATA_INVALIDA`, `INTERVALO_INVALIDO`, `FORA_DA_JANELA`, `DURACAO_ACIMA`, `SEM_ALTERNATIVAS` e `SALA_INDISPONIVEL`;
  - contrato: `MENSAGEM_PERGUNTA`, `DESCRICAO_ESCOLHA`, `MOTIVO_RECUSADO`, `DESC_LISTAR`, `DESC_CONSULTAR`, `DESC_RESERVAR` e `ESTADO_INVALIDO`;
  - boot: `SEGREDO_AUSENTE`, `SEGREDO_NAO_HEX`, `SEGREDO_CURTO` (com `{}`) e `PORTA_INVALIDA`.

  Nenhum outro módulo terá literal dessas mensagens.
- [X] T005 [P] Criar `servidor-mcp/servidor_mcp/dominio.py` com a carga do catálogo. O módulo não importa `mcp`. Ele define:
  - `DIR_DADOS = Path(__file__).resolve().parents[2] / "dados"`;
  - `Sala`, como `dataclass(frozen=True)`, com `id: str`, `nome: str`, `capacidade: int` e `recursos: list[str]`;
  - `Reserva`, como dataclass, com `id`, `sala`, `inicio`, `fim` e `responsavel`, todos `str`. `inicio` e `fim` guardam o texto como recebido e nunca são reescritos;
  - `Politica`, com `texto: str` e `versao: str`;
  - `Estado`, com `salas: list[Sala]`, `reservas: list[Reserva]`, `politica: Politica` e `proximo_numero: int`;
  - `carregar(diretorio: Path) -> Estado`, que:
    - lê `salas.json`, `reservas.json` e `politica-de-uso.md` com `read_text(encoding="utf-8")`. Isso normaliza CRLF para `\n`, o que o texto exato do resource exige;
    - preserva a ordem do arquivo;
    - tira a versão do valor depois de `versao:` na primeira linha da política (`2026-11-01`);
    - calcula `proximo_numero` como o maior número dos ids `res-NNNN` carregados mais 1. Sobre os dados iniciais isso dá 3, e sem reservas dá 1.

  Nada em `dados/` é escrito.
- [X] T006 [P] Criar `servidor-mcp/servidor_mcp/log_requests.py` com `log_requests(app)`, um wrapper ASGI puro, sem importar starlette. O comportamento:
  - Escopos que não são `http` (como o lifespan) e requests `http` que não são `POST` passam direto.
  - Num `POST`, o wrapper drena as mensagens `http.request` do `receive` até `more_body` ser falso e monta o corpo. Depois escreve no `sys.stderr`, com `flush=True`, a linha `mcp method=<m> id=<id> alvo=<name|uri|-> traceparent=<valor|ausente> retry=<sim|nao>`, em que:
    - `alvo` é `params.name` em `tools/call` e `params.uri` em `resources/read`;
    - `traceparent` vem de `params._meta.traceparent`;
    - `retry` é `sim` quando `params` traz `requestState`;
    - os demais campos ausentes saem como `-`.
  - Quando o corpo não é um objeto JSON, a linha é `mcp corpo-invalido`.
  - O app é chamado com um `receive` que entrega o corpo inteiro uma única vez (`{"type": "http.request", "body": corpo, "more_body": False}`) e depois delega ao `receive` original.
  - O wrapper nunca escreve o valor do requestState nem o corpo.
- [X] T007 Criar `servidor-mcp/servidor_mcp/servidor.py` com `criar_servidor(chave: bytes) -> MCPServer`. Depende de T004 e T005.
  - Carrega `carregar(DIR_DADOS)` numa variável de módulo `_estado`. Ela é lida pelas tools, pelo resource e pelo resolver, que serão todos funções de módulo.
  - Instancia e devolve `MCPServer("central-de-salas", version="1.0.0", request_state_security=RequestStateSecurity(keys=[chave], ttl=600), log_level="WARNING")`.
  - Importa o servidor e o MRTR de `mcp.server.mcpserver`, e os tipos de wire de `mcp.types`. Não importa `mcp_types` nem starlette.
- [X] T008 Criar `servidor-mcp/servidor_mcp/__main__.py` com o boot. Depende de T004, T006 e T007.
  - Lê `REQUEST_STATE_SECRET` e valida, nesta ordem:
    - ausente ou vazia: `SEGREDO_AUSENTE`;
    - `bytes.fromhex` falha: `SEGREDO_NAO_HEX`;
    - menos de 32 bytes decodificados: `SEGREDO_CURTO.format(n)`.

    Em cada caso escreve a mensagem no stderr e sai com `sys.exit(1)`, antes de montar o app e de abrir a porta. O valor do segredo nunca é impresso.
  - Lê `MCP_PORT`, com padrão `7301`. Se não for um inteiro de 1 a 65535, escreve `PORTA_INVALIDA` e sai com código 1. Lê `MCP_PATH`, com padrão `/mcp`.
  - Monta `app = log_requests(criar_servidor(chave).streamable_http_app(streamable_http_path=caminho, json_response=True, stateless_http=True))`.
  - Escreve no stderr uma linha de boot com a URL `http://127.0.0.1:<porta><caminho>` e chama `uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning", access_log=False)`.

**Checkpoint**: o servidor sobe e responde, ainda sem tools.

---

## Phase 3: User Story 1 - Descobrir o servidor e listar as salas (Priority: P1) 🎯 MVP · Fatia S1

**Goal**: catálogo de salas e política de uso, com transporte sem sessão, resposta JSON e log de cada request.

**Independent Test**: com o servidor recém-iniciado, enviar `tools/call` de `listar_salas` e `resources/read` de `politica://uso` e comparar as respostas com o W05. As rejeições de `_meta`, de tool inexistente e de resource inexistente também já funcionam.

- [X] T009 [US1] Em `servidor-mcp/servidor_mcp/servidor.py`, criar:
  - os modelos pydantic `SalaOut` (`id: str`, `nome: str`, `capacidade: int`, `recursos: list[str]`) e `ListaDeSalas` (`salas: list[SalaOut]`), sem alias e sem serializador próprio;
  - a tool de módulo `listar_salas() -> ListaDeSalas`, que devolve as salas de `_estado` na ordem do arquivo.

  Registrar a tool em `criar_servidor` com `add_tool(listar_salas, description=DESC_LISTAR)`. Ela é a primeira tool, na ordem de `exemplos/wire/01-tools-list.json`.
- [X] T010 [US1] Em `servidor-mcp/servidor_mcp/servidor.py`, criar a função de módulo do resource, que devolve `_estado.politica.texto`, e registrá-la em `criar_servidor` com `resource("politica://uso", mime_type="text/markdown")`. O resultado deve ser igual ao de `exemplos/wire/05-resources-read-politica.json`: um único conteúdo, com `uri`, `mimeType` e o texto com `\n`.
- [X] T011 [US5] Não escrever checagem própria em `servidor-mcp/servidor_mcp/servidor.py` nem em `servidor-mcp/servidor_mcp/log_requests.py`. O SDK já responde a estes casos (research R5 e R8):

  | Caso | Resposta do SDK |
  |------|-----------------|
  | `_meta` incompleto | `-32602`, HTTP 400 |
  | header `MCP-Protocol-Version`, `Mcp-Method` ou `Mcp-Name` divergente | `-32020`, HTTP 400 |
  | tool inexistente | `isError` com `Unknown tool: <nome>` |
  | resource inexistente | `-32602` `Unknown resource: <uri>`, HTTP 400 |

  O wrapper de log só observa e nunca rejeita.
- [X] T012 [US1] Revisar a origem do código da fatia em `servidor-mcp/servidor_mcp/` (`log_requests.py`, `servidor.py`, `__main__.py`, `dominio.py` e `mensagens.py`). O código deve ter sido escrito a partir do plan e do data-model, e não copiado de `specs/001-servidor-mcp/spike/`. Onde os dois diferem, vale o plan:

  | Ponto | Plan (deve estar no código) | Spike (não pode aparecer) |
  |-------|-----------------------------|---------------------------|
  | linha de log | `alvo=`, `traceparent=ausente` e `mcp corpo-invalido` | `name=`, `-` e outro texto |
  | `Estado` | dataclasses e `carregar(diretorio)` | dicts, lidos no construtor |
  | caminhos | `DIR_DADOS` | `REPO` e `sys.argv` |

  A busca de resíduo do spike sai vazia, e não há comentário de experimento, de achado ou de variante.
- [X] T013 [US1] Checkpoint S1, contra um servidor recém-iniciado:
  - O validador mostra `PASS 02` a `PASS 08`. `PASS 01` ainda falha, porque há só uma tool, e isso é esperado.
  - O stderr do servidor tem a linha de boot com `http://127.0.0.1:7301/mcp` e uma linha `mcp method=…` por request do validador, inclusive os dois rejeitados das verificações 4 e 5.
- [X] T014 [US1] Higiene e preparação do commit manual da fatia, em `servidor-mcp/`:
  - a busca de higiene sai vazia;
  - nenhum comentário nem docstring cita ids de requisito ou de tarefa;
  - `git status --short` lista só o que a fatia deve versionar;
  - a fatia versiona `servidor-mcp/.python-version`, `servidor-mcp/pyproject.toml` e `servidor-mcp/uv.lock`;
  - o comando de staging entregue ao usuário é por caminho (`git add servidor-mcp/`), nunca `git add -A` nem `git add .`, porque os arquivos de `agente/` pertencem à feature seguinte;
  - a mensagem de commit sugerida descreve a mudança em palavras próprias;
  - a execução para aqui e entrega ao usuário a lista de arquivos, o comando de staging e a mensagem sugerida. Nenhum `git add` ou `git commit` é executado.

**Checkpoint S1**: T013 aprovado e a fatia entregue para o commit manual do usuário.

---

## Phase 4: User Story 2 - Consultar a disponibilidade de uma sala (Priority: P2) · Fatia S2

**Goal**: regras puras de janela, duração, sobreposição e alternativas, com testes, e a consulta com as mensagens exatas.

**Independent Test**: com os dados iniciais, consultar intervalos livres, ocupados e inválidos, e conferir `livre`, `conflitos` e as mensagens.

- [X] T015 [US2] Em `servidor-mcp/servidor_mcp/dominio.py`, criar `FUSO = timezone(timedelta(hours=-3))` e `instante(texto: str) -> datetime | None`. A função troca um `Z` final por `+00:00` e aplica `datetime.fromisoformat`. Ela devolve `None` quando o parse falha ou quando o resultado não tem `tzinfo` (texto sem fuso, ou só a data). Usar só recursos da 3.10, sem `datetime.UTC`.
- [X] T016 [US2] Em `servidor-mcp/servidor_mcp/dominio.py`, criar as regras puras:
  - `dentro_da_janela(a, b) -> bool`: cada extremo, convertido com `astimezone(FUSO)`, tem hora local `>= 08:00:00` e `<= 20:00:00`, inclusive. Assim 22:00–00:00 viola a janela;
  - `duracao_ok(a, b) -> bool`: `b - a <= timedelta(hours=2)`;
  - `sobrepoe(a1, b1, a2, b2) -> bool`: `a1 < b2 and a2 < b1`. O intervalo é semiaberto, e intervalos encostados não conflitam.
- [X] T017 [US2] Em `servidor-mcp/servidor_mcp/dominio.py`, criar:
  - `conflitos(reservas, sala, a, b) -> list[Reserva]`: as reservas da mesma sala que se sobrepõem a `[a, b)`, ordenadas por `(instante(inicio), id)`;
  - `alternativas(salas, reservas, sala, a, b) -> list[str]`: os ids das salas sem conflito no intervalo, com `capacidade >=` à da sala pedida, exceto a própria, ordenados por `(capacidade, id)` e cortados em 3.
- [X] T018 [US2] Em `servidor-mcp/servidor_mcp/dominio.py`, criar `validar_pedido(estado, sala, inicio, fim) -> str | tuple[datetime, datetime]`. A função aplica as regras nesta ordem e para na primeira violação:
  1. a sala existe, senão `SALA_INEXISTENTE.format(sala)`;
  2. `instante` não é `None` em nenhum dos dois extremos, senão `DATA_INVALIDA`;
  3. `fim > inicio`, senão `INTERVALO_INVALIDO`;
  4. `dentro_da_janela`, senão `FORA_DA_JANELA`;
  5. `duracao_ok`, senão `DURACAO_ACIMA`.

  Sem violação, devolve os dois instantes. As mensagens vêm de `mensagens.py`.
- [X] T019 [P] [US2] Criar `servidor-mcp/tests/test_dominio.py` só com as regras puras (princípio XII). Os testes montam as listas de `Sala` e `Reserva` em memória e não leem `dados/`. Casos:
  - janela: 08:00 e 20:00 exatos passam; 07:59 e 20:01 falham; `2026-11-03T11:00:00Z` passa, porque é 08:00 em -03:00; `2026-11-03T10:59:00Z` falha; 22:00–00:00 do dia seguinte falha;
  - duração: 2 h exatas passam e 2 h 01 min falham;
  - sobreposição: intervalos encostados não conflitam, e os parciais e contidos conflitam;
  - alternativas: ordem por capacidade e depois por id; exclui a sala pedida, as ocupadas e as de capacidade menor; corta em 3.

  Os nomes dos testes são descritivos e não citam ids. O arquivo pode ser escrito junto com T015 a T017 e passa depois deles.
- [X] T020 [US2] Em `servidor-mcp/servidor_mcp/servidor.py`, criar:
  - os modelos `ConflitoOut` (`id`, `inicio`, `fim` e `responsavel`, todos `str`) e `Disponibilidade` (`sala: str`, `livre: bool`, `conflitos: list[ConflitoOut]`);
  - o helper `_erro(mensagem)`, que devolve `CallToolResult(content=[TextContent(type="text", text=mensagem)], is_error=True)`;
  - a tool de módulo `consultar_disponibilidade(sala: str, inicio: str, fim: str) -> Disponibilidade`:
    - se `validar_pedido` devolve texto, a tool devolve `_erro(texto)`, com o texto exato e sem prefixo. O SDK repassa o `CallToolResult` sem mexer;
    - senão, devolve `sala`, `conflitos` (com os textos como gravados) e `livre = conflitos == []`, sem criar nem alterar nada;
    - a anotação de retorno fica só `Disponibilidade`, porque o SDK recusa `CallToolResult` numa união, e não leva `# type: ignore`.

  Registrar a tool com `add_tool(consultar_disponibilidade, description=DESC_CONSULTAR)`, logo depois de `listar_salas`.
- [X] T021 [P] [US2] Criar `scripts/cenarios.py`, só com a biblioteca padrão. O envio de requests é igual ao do validador:
  - `_meta` com `io.modelcontextprotocol/protocolVersion` igual a `2026-07-28` e `io.modelcontextprotocol/clientCapabilities` igual a `{"elicitation": {"form": {}}}`;
  - os headers `Content-Type`, `Accept: application/json, text/event-stream`, `MCP-Protocol-Version`, `Mcp-Method` e `Mcp-Name`;
  - um id novo por request;
  - a opção `--url`, com padrão `http://127.0.0.1:7301/mcp`;
  - impressão do status HTTP e do corpo JSON.

  O primeiro subcomando é `consultar <sala> <inicio> <fim>`. Um valor `hh:mm` vira `2026-11-03Thh:mm:00-03:00`, e um valor que contém `T` vai como está.
- [X] T022 [US2] Revisar a origem do código da fatia em `servidor-mcp/servidor_mcp/dominio.py`, `servidor-mcp/servidor_mcp/servidor.py` e `servidor-mcp/tests/test_dominio.py`. As regras devem ter sido reescritas a partir do data-model:
  - `instante` devolve `None`, enquanto a do spike levanta exceção;
  - `conflitos` e `alternativas` são funções puras sobre listas, e não métodos de um `Estado` baseado em dicts.

  A busca de resíduo do spike sai vazia.
- [X] T023 [US2] Checkpoint S2:
  - `cd servidor-mcp && uv run pytest` passa por completo;
  - contra um servidor recém-iniciado, o validador mostra `PASS 10`, `PASS 11` e `PASS 12`, e continua com `PASS 02` a `PASS 08`;
  - complemento, porque nenhuma verificação do validador cobre a consulta bem-sucedida: contra um servidor recém-iniciado, `python3 scripts/cenarios.py consultar` confirma cinco cenários da US2:

    | Cenário | Consulta | Esperado |
    |---------|----------|----------|
    | 1 | `sala-garagem` 14:00–15:00 | conflito com `res-0001` |
    | 2 | `sala-aquario` 09:00–10:00 | livre |
    | 3 | `sala-garagem` 15:00–16:00 | livre |
    | 7 | `sala-delorean` | `Sala inexistente: sala-delorean` |
    | 9 | `inicio` sem fuso | `DATA_INVALIDA` |
- [X] T024 [US2] Higiene e preparação do commit manual da fatia, com os mesmos itens de T014 e com `servidor-mcp/tests/` incluído.

**Checkpoint S2**: T023 aprovado e a fatia entregue para o commit manual do usuário.

---

## Phase 5: User Story 3 - Reservar uma sala em intervalo livre (Priority: P3) · Fatia S3

**Goal**: a reserva no caminho livre, já com a assinatura final da tool (resolver via `Resolve`) e com as três tools na ordem do W01.

**Independent Test**: num servidor recém-iniciado, reenviar o W02 e comparar a resposta.

- [X] T025 [P] [US3] Em `servidor-mcp/servidor_mcp/dominio.py`, criar `Estado.criar_reserva(sala, inicio, fim, responsavel) -> Reserva`. O id é `f"res-{proximo_numero:04d}"`. O método incrementa `proximo_numero`, acrescenta a reserva a `reservas` com os textos como recebidos e a devolve. É a única operação que muda o estado.
- [X] T026 [US3] Em `servidor-mcp/servidor_mcp/servidor.py`, criar:
  - `ReservaOut`, com os campos nesta ordem e estes defaults: `reserva: str | None = None`, `reservado: bool = True`, e `sala`, `inicio`, `fim`, `responsavel`, `politica` e `motivo`, todos `str | None = None`. A ordem define o JSON do bloco de texto do W02;
  - os valores de decisão do resolver, `Livre()` e `Falha(mensagem: str)`, como dataclasses congeladas. Eles nunca vão para o wire.
- [X] T027 [US3] Em `servidor-mcp/servidor_mcp/servidor.py`, criar o resolver de módulo `async def escolha_de_sala(sala: str, inicio: str, fim: str)`. Ele precisa ser de módulo para que a chave do `inputRequests` seja `servidor_mcp.servidor:escolha_de_sala`. Nesta fatia ele tem só as decisões que não perguntam:
  - `validar_pedido` devolve texto: `Falha(texto)`;
  - não há `conflitos`: `Livre()`;
  - há conflito: `Falha(SEM_ALTERNATIVAS)`. Esse ramo é provisório. Ele nunca reserva por cima de um conflito, e T038 o substitui pela pergunta.
- [X] T028 [US3] Em `servidor-mcp/servidor_mcp/servidor.py`, criar a tool de módulo `async def reservar_sala(sala: str, inicio: str, fim: str, responsavel: str, decisao: Annotated[ElicitationResult[Any], Resolve(escolha_de_sala)]) -> ReservaOut`. O SDK omite `decisao` do `inputSchema`. Com `AcceptedElicitation`:
  - se `data` é `Falha`, a tool devolve `_erro(data.mensagem)`;
  - se `data` é `Livre`, chama `_estado.criar_reserva` na sala pedida e devolve `ReservaOut(reserva=<id>, reservado=True, sala, inicio, fim, responsavel, politica=_estado.politica.versao, motivo=None)`.

  Registrar a tool com `add_tool(reservar_sala, description=DESC_RESERVAR)`, como terceira. Assim o `tools/list` traz `listar_salas`, `consultar_disponibilidade` e `reservar_sala` na ordem do W01, com os schemas do W01.
- [X] T029 [P] [US3] Em `scripts/cenarios.py`, criar o subcomando `replay [NN ...]` para os exemplos sem requestState: `01`, `02` e `05`. Ele:
  - lê `exemplos/wire/NN-*.json`;
  - envia `request.body` com `request.headers` para `--url`;
  - compara `response.httpStatus` e `response.body` por igualdade de JSON;
  - imprime `igual`, ou os caminhos que divergem.
- [X] T030 [US3] Revisar a origem do código da fatia em `servidor-mcp/servidor_mcp/`:
  - o resolver e a tool foram reescritos a partir do plan como funções de módulo, e não como closures dentro de uma fábrica (o spike as define dentro de `montar`, o que muda a chave);
  - não há a tool de teste do spike nem `assert` de controle;
  - as mensagens vêm só de `mensagens.py`, enquanto o spike tem literais próprios.

  A busca de resíduo do spike sai vazia.
- [X] T031 [US3] Checkpoint S3:
  - contra um servidor recém-iniciado, `python3 scripts/cenarios.py replay 01 02` dá `igual` nos dois. O W02 traz `res-0003`, por isso nenhuma reserva pode ter sido criada antes;
  - contra outro servidor recém-iniciado, o validador mostra `PASS 01` e `PASS 09`, e continua com `PASS 02` a `PASS 08` e `PASS 10` a `PASS 12`. As verificações de MRTR podem falhar até a S4.
- [X] T032 [US3] Higiene e preparação do commit manual da fatia, com os mesmos itens de T014.

**Checkpoint S3**: T031 aprovado e a fatia entregue para o commit manual do usuário.

---

## Phase 6: User Story 4 - Reservar com conflito via MRTR (Priority: P4), com o restante da US5 · Fatia S4

**Goal**: pausa com `input_required` e alternativas seladas no requestState, retry sem memória no servidor, recusa e sala oferecida que deixou de estar livre.

**Independent Test**: o validador de `PASS 01` a `PASS 20`, os cenários C4 a C11 do quickstart e as respostas de retry fora do caminho feliz (escolha inválida, `cancel` e alternativa única).

- [X] T033 [US4] Em `servidor-mcp/servidor_mcp/servidor.py`, criar `schema_escolha(alternativas: list[str]) -> type[BaseModel]` com `create_model("EscolhaDeSala", __config__=ConfigDict(json_schema_extra=<remove "title" do topo>), sala=(Literal[tuple(alternativas)], Field(title="Sala", description=DESCRICAO_ESCOLHA, json_schema_extra=<troca "const" por "enum" de um item>)))`.
  - O schema renderizado é igual ao `requestedSchema` do W03: `type`, `required: ["sala"]` e `properties.sala` com `type`, `title`, `description` e `enum`, sem `title` no topo.
  - Com uma única alternativa, o campo sai como `enum` de um item, e nunca como `const`.
  - Usar `Literal[tuple(...)]`, porque a 3.10 não aceita `Literal[*alternativas]`.
- [X] T034 [US4] Em `servidor-mcp/servidor_mcp/servidor.py`, declarar `_rodada: ContextVar[dict | None] = ContextVar("rodada", default=None)`. O default é `None`, e nunca um dict, porque um default mutável seria compartilhado por todos os requests.
- [X] T035 [US4] Em `servidor-mcp/servidor_mcp/servidor.py`, criar o middleware de módulo `async def selar_ofertadas(ctx, call_next)`, com o ciclo de vida da rodada:
  - fora de `tools/call`, o middleware só faz `return await call_next(ctx)`, sem tocar em `_rodada`;
  - em todo `tools/call`, cria um dict novo para o request (`rodada = {}`) e faz `token = _rodada.set(rodada)`. Depois chama `call_next` dentro de um `try` e restaura o valor com `_rodada.reset(token)` no `finally`, inclusive quando `call_next` levanta exceção;
  - nenhum dict é reaproveitado entre requests, e depois do `finally` `_rodada.get()` volta ao valor anterior;
  - o tratamento da saída (T036) usa a referência local `rodada`, e nunca `_rodada.get()` depois do reset.

  A prova de que nada vaza entre requests está no checkpoint T049.
- [X] T036 [US4] Completar `selar_ofertadas` em `servidor-mcp/servidor_mcp/servidor.py` com a selagem das alternativas.
  - **Entrada**: se `ctx.params` traz `requestState`, o boundary do SDK já o verificou e entregou o texto puro.
    - O middleware faz `json.loads`, capturando só `ValueError`, e confere com `isinstance` que o resultado é um objeto com `"sdk"` (str) e `"ofertadas"` (lista de str).
    - Em qualquer outra forma, levanta `MCPError(code=INVALID_PARAMS, message=ESTADO_INVALIDO)`, com `MCPError` de `mcp.shared.exceptions` e `INVALID_PARAMS` de `mcp.types`.
    - Guarda `rodada["ofertadas"]` e segue com `ctx = dataclasses.replace(ctx, params={**ctx.params, "requestState": <sdk>})`, repassando o estado do SDK intacto.
  - **Saída**: se o resultado é `input_required` e `rodada` tem `ofertadas`, o middleware troca `requestState` por `json.dumps({"sdk": <estado do SDK>, "ofertadas": rodada["ofertadas"]}, separators=(",", ":"))`.
    - O resultado é `input_required` quando é um `InputRequiredResult` de `mcp.types` ou um mapeamento com `resultType == "input_required"`. Na prática ele chega como `dict`.
    - No `dict`, a troca é `{**resultado, "requestState": ...}`. No modelo, é `model_copy(update={"request_state": ...})`.
    - O boundary, que fica por fora, sela esse texto.

  O servidor nunca lê nem altera o estado interno do SDK.
- [X] T037 [US4] Em `criar_servidor` (`servidor-mcp/servidor_mcp/servidor.py`), passar `middleware=[selar_ofertadas]` ao `MCPServer`. O SDK instala o middleware dentro do boundary de requestState.
- [X] T038 [US4] Completar `escolha_de_sala` em `servidor-mcp/servidor_mcp/servidor.py`, substituindo o ramo provisório de T027. Os passos 1 a 5 continuam primeiro. No retry eles dão o mesmo resultado da pausa, porque os argumentos estão ligados ao estado. Depois deles:
  - **retry** (`_rodada.get()` tem `ofertadas`): devolver `Elicit(MENSAGEM_PERGUNTA, schema_escolha(ofertadas))` **sem consultar o conflito atual**. Assim a pergunta tem o mesmo digest da pausa, e o SDK valida a resposta contra o enum original;
  - **primeira rodada**:
    - sem conflito: `Livre()`;
    - com conflito e `alternativas` vazia: `Falha(SEM_ALTERNATIVAS)`;
    - com alternativas: `rodada["ofertadas"] = alternativas` e `Elicit(MENSAGEM_PERGUNTA, schema_escolha(alternativas))`.

  O middleware garante a rodada em todo `tools/call`.
- [X] T039 [US4] Em `reservar_sala` (`servidor-mcp/servidor_mcp/servidor.py`), tratar a recusa. `DeclinedElicitation` e `CancelledElicitation` devolvem `ReservaOut(reservado=False, motivo=MOTIVO_RECUSADO)`, com os demais campos `None`, `resultType` `complete` e sem `isError`, no formato do W11. Nada é reservado.
- [X] T040 [US4] Em `reservar_sala` (`servidor-mcp/servidor_mcp/servidor.py`), tratar a escolha aceita: um `AcceptedElicitation` cujo `data` não é `Livre` nem `Falha`, ou seja, uma instância de `EscolhaDeSala`.
  - Se `conflitos(_estado.reservas, data.sala, instante(inicio), instante(fim))` não está vazia, a tool devolve `_erro(SALA_INDISPONIVEL)`, sem nova pausa e sem reservar.
  - Senão, cria a reserva **na sala escolhida**, com `inicio`, `fim` e `responsavel` dos argumentos, e devolve o `ReservaOut` completo, no formato do W04.

  A sala pedida originalmente só é reservada no ramo `Livre`.
- [X] T041 [US5] Não escrever código próprio em `servidor-mcp/servidor_mcp/servidor.py` para estes casos, que o SDK já trata:

  | Caso | Quem responde |
  |------|---------------|
  | cliente sem elicitation quando há pergunta | o SDK, com `-32021` e `data.requiredCapabilities`. Ele checa a capability só quando o resolver devolve `Elicit` |
  | requestState adulterado, expirado, de outra chave, de outra tool ou com argumentos divergentes | `RequestStateSecurity`, com `-32602`, antes do middleware |
  | resposta fora do enum, ou `content` sem `sala` | o SDK, com `isError` |
  | `inputResponses` sem a chave emitida | o SDK, com nova pausa |

  O único `-32602` do próprio servidor é o `ESTADO_INVALIDO` do middleware.
- [X] T042 [P] [US4] Completar `scripts/cenarios.py` com os subcomandos do quickstart:

  | Subcomando | Efeito |
  |------------|--------|
  | `reservar <sala> <hh:mm> <hh:mm> <resp> [--sem-caps]` | `--sem-caps` manda `clientCapabilities: {}`. Se vier pausa, grava os argumentos, a chave e o requestState num arquivo de pausa no diretório temporário do sistema e imprime o número `n` |
  | `retry <n> <sala\|decline\|cancel\|vazio> [--chave <chave>]` | mesmos argumentos, `inputResponses` com a chave gravada e o requestState sem alteração. `vazio` manda `accept` com `content: {}`, e `--chave` troca a chave de `inputResponses`. Se a resposta for nova pausa, ela é gravada como uma pausa nova, com os mesmos argumentos, e o número dela é impresso |
  | `retry-adulterado <n> <sala> [--posicao inicio\|meio\|fim]` | o mesmo request de `retry <n> <sala>`, com um caractere do requestState trocado por outro caractere válido de base64url. O padrão é `fim` |
  | `limpar` | apaga as pausas gravadas, para que a numeração do quickstart comece em 1 |

  Estender `replay` à sequência completa, que é o padrão quando o subcomando vem sem argumentos:
  1. W01;
  2. W02;
  3. W03, comparado sem o valor do requestState e com a chave do `inputRequests` trocada pela emitida;
  4. W04, com a chave e o requestState reais do W03;
  5. W05;
  6. uma pausa com os mesmos argumentos do W11 (`sala-fusca` 16:00–17:00, Jennifer);
  7. W11, com a chave e o estado dessa pausa;
  8. W06, comparado só em código, status HTTP e `data`.
- [X] T043 [US4] Revisar a origem do código da fatia em `servidor-mcp/servidor_mcp/servidor.py`. `schema_escolha`, `_rodada`, `selar_ofertadas`, `escolha_de_sala` e `reservar_sala` devem ter sido reescritos a partir do plan e do data-model:
  - os imports vêm de `mcp.types` e `mcp.shared.exceptions`, e nunca de `mcp_types` nem de `mcp_types.methods` (o spike usa o `is_input_required` de lá);
  - o middleware não tem `achado(...)`, e não há `variante`, `schema_cru`, `assert` de controle nem `except Exception` com `noqa`.

  A busca de resíduo do spike sai vazia.
- [X] T044 [US4] Checkpoint S4, com o validador e o log (C2 e C11). Subir um servidor recém-iniciado com o stderr num arquivo (`cd servidor-mcp && uv run python -m servidor_mcp 2> ../servidor.log`) e rodar o validador. Esperado:
  - o validador mostra `PASS 01` a `PASS 20`;
  - `grep <trace-id> servidor.log` acha linhas;
  - o log tem uma linha por request, inclusive os rejeitados das verificações 4 e 5;
  - a verificação 16 aparece como dois `tools/call` de `reservar_sala` com ids diferentes, o segundo com `retry=sim`;
  - `grep -c "v1\." servidor.log` dá 0.
- [X] T045 [US4] Checkpoint S4, C4. O boot sai com código 1 e termina antes de abrir a porta 7301 em três casos:
  - sem a variável, com `REQUEST_STATE_SECRET ausente: …` no stderr;
  - com `xyz`, com `REQUEST_STATE_SECRET invalido: …`;
  - com 62 caracteres hex (`$env:REQUEST_STATE_SECRET = "ab" * 31`), com `REQUEST_STATE_SECRET curto: … vieram 31`.
- [X] T046 [US4] Checkpoint S4, C5. Depois de `limpar`, contra um servidor recém-iniciado:
  - `reservar sala-garagem 14:00 15:00 Marty` pausa (pausa 1). Restart com a mesma chave e `retry 1 sala-fusca`: o retry conclui em `sala-fusca`, das 14:00 às 15:00, para Marty;
  - no mesmo processo, `reservar sala-garagem 14:00 15:00 Marty` pausa de novo (pausa 2, agora só com `sala-mirante`). Restart com outra chave e `retry 2 sala-mirante`: o retry dá `-32602` `Invalid or expired requestState`, com HTTP 400.
- [X] T047 [US4] Checkpoint S4, C6. Depois de `limpar`, contra um servidor recém-iniciado:
  - `reservar sala-garagem 14:00 15:00 Marty` duas vezes gera as pausas 1 e 2;
  - `retry 1 sala-fusca`, logo em seguida, conclui;
  - `retry 2 sala-mirante`, depois de mais de 10 minutos com o mesmo servidor no ar, dá `-32602` com HTTP 400, e o stderr mostra `requestState rejected on tools/call: expired`.

  Nenhum outro cenário roda durante a espera, porque o `limpar` dele apagaria a pausa 2.
- [X] T048 [US5] Checkpoint S4, C7. Depois de `limpar`, contra um servidor recém-iniciado, `reservar sala-garagem 14:00 15:00 Marty` pausa (pausa 1). `retry-adulterado 1 sala-fusca` com `--posicao fim`, `meio` e `inicio` dá sempre `-32602` com HTTP 400. Nada é reservado: `consultar sala-fusca 14:00 15:00` continua com `livre: true`.
- [X] T049 [US4] Checkpoint S4, C8, mais a prova de que a rodada não vaza. Depois de `limpar`, contra um servidor recém-iniciado:
  1. `reservar sala-garagem 14:00 15:00 Marty` duas vezes gera as pausas 1 e 2;
  2. `retry 1 sala-fusca` conclui;
  3. `retry 2 sala-fusca` dá `isError` com `Sala escolhida indisponivel no intervalo`, sem nova pausa;
  4. `retry 1 sala-fusca`, de novo, dá o mesmo `isError`;
  5. no mesmo processo, `reservar sala-aquario 09:00 10:00 Doc` devolve `complete` com a reserva. Se a rodada de um request anterior vazasse, viria `input_required` com as alternativas de outra pausa.
- [X] T050 [US4] Checkpoint S4, C9. Depois de `limpar`, contra um servidor recém-iniciado:
  1. `reservar sala-porao 10:00 11:00 Ocupante` cria a reserva;
  2. `reservar sala-porao 10:00 11:00 Doc` pausa com `["sala-fusca", "sala-garagem", "sala-mirante"]` (pausa 1);
  3. restart com a mesma chave;
  4. `retry 1 sala-garagem` conclui em `sala-garagem`, e nunca em `sala-porao`.
- [X] T051 [US4] Checkpoint S4, C10, com `--sem-caps`:

  | Comando | Esperado |
  |---------|----------|
  | `reservar sala-porao 09:00 10:00 Doc` | `complete` |
  | `reservar sala-delorean 09:00 10:00 Doc` | `isError` com `Sala inexistente: sala-delorean` |
  | conflito sem alternativa (`sala-mirante` 11:00–12:00 reservada antes e pedida de novo) | `isError` com `Sem alternativas disponiveis no intervalo` |
  | `reservar sala-garagem 14:00 15:00 Marty` | `-32021`, HTTP 400 |
- [X] T052 [US4] Checkpoint S4, retries fora do caminho feliz: escolha inválida, `cancel` e alternativa única. Depois de `limpar`, contra um servidor recém-iniciado:
  1. `reservar sala-garagem 14:00 15:00 Marty` pausa com `["sala-fusca", "sala-mirante"]` (pausa 1);
  2. `retry 1 sala-aquario` escolhe uma sala que não foi oferecida. A resposta é `isError` com o texto do SDK (`… received an accepted elicitation whose content does not match the requested schema`), e `consultar sala-aquario 14:00 15:00` continua com `livre: true`;
  3. `retry 1 vazio` manda `content` sem `sala` e dá o mesmo `isError`;
  4. `retry 1 sala-fusca --chave outra` dá `input_required` de novo, com o mesmo `enum` `["sala-fusca", "sala-mirante"]`, gravado como pausa 2. Em seguida, `retry 2 sala-fusca` conclui em `sala-fusca`. Isso prova que o middleware selou de novo as alternativas na nova pausa;
  5. `retry 1 cancel` dá `complete`, sem `isError`, com `reservado: false` e `motivo: "recusado"`;
  6. com `sala-fusca` agora ocupada das 14:00 às 15:00, `reservar sala-garagem 14:00 15:00 Doc` pausa com `enum: ["sala-mirante"]`, de um único item e sem `const`.
- [X] T053 [US4] Higiene e preparação do commit manual da fatia, com os mesmos itens de T014.

**Checkpoint S4**: T044 a T052 aprovados e a fatia entregue para o commit manual do usuário.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: documentação do servidor, replay completo do contrato e conformidade do repositório.

- [X] T054 [P] Substituir o `README.md` da raiz por inteiro. Todo o conteúdo atual, que é o README do starter, sai, e nada dele é aproveitado. O README novo tem exatamente quatro seções, nesta ordem: "Como rodar", "Onde a ponte acontece", "Decisões técnicas" e "Saída do validador". Nesta feature só a parte do servidor MCP é preenchida:
  - em "Como rodar":
    - `uv sync`;
    - como gerar e exportar `REQUEST_STATE_SECRET` em bash e em PowerShell, com 32 bytes aleatórios em hex e nunca um valor real;
    - `uv run python -m servidor_mcp`;
    - `MCP_PORT`, `MCP_PATH` e as mensagens de boot;
    - os testes de domínio, com `cd servidor-mcp && uv run pytest`;
    - o validador, rodado da raiz contra o servidor recém-iniciado. Com só o servidor no ar, passam as verificações 1 a 20, e a feature do agente atualiza esse texto quando as 36 passarem;
  - em "Decisões técnicas":
    - como o requestState é protegido: AES-256-GCM do SDK, com chave derivada do segredo, ligado à tool e aos argumentos, e com a lista de alternativas oferecidas selada junto;
    - que ele vale 10 minutos e sobrevive a restart com a mesma chave;
    - que a capability de elicitation só é exigida quando há pergunta;
    - o risco aceito do middleware provisório do SDK, mitigado pela versão travada;
  - "Onde a ponte acontece" e "Saída do validador" são criadas só com o título e ficam para a feature do agente. Ela também acrescenta a parte do agente em "Como rodar" e em "Decisões técnicas". A saída do validador só fica completa com os dois processos.

  Os comandos do README são escritos para bash e usam `python3` onde o Python do sistema é chamado. Por exemplo, a geração do segredo é `export REQUEST_STATE_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"`, e o validador é `python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301`. Os equivalentes de PowerShell aparecem só onde há variável de ambiente.

  O texto não cita ids de requisito ou de tarefa.
- [X] T055 C3, o replay completo do contrato, contra um servidor recém-iniciado. `python3 scripts/cenarios.py replay` dá:
  - `igual` em W01, W02, W04, W05 e W11;
  - W03 igual, salvo o requestState e a chave;
  - W06 igual em código `-32021`, HTTP 400 e `data`.
- [X] T056 C12, a conformidade do repositório, depois que o usuário fizer o commit do polimento:
  - os quatro comandos do C12 do quickstart não mostram nada;
  - a busca de higiene também sai vazia sobre o `README.md` inteiro;
  - `git show HEAD:README.md` não tem nada do README do starter: só as quatro seções de T054;
  - `git ls-files servidor-mcp` inclui `.python-version`, `pyproject.toml` e `uv.lock`.
- [X] T057 Verificação final num clone limpo do commit final (por exemplo, `git clone . <diretório temporário>`). Seguindo só os comandos do README, sem consultar o quickstart nem as Convenções:
  - `uv sync` funciona;
  - `uv run pytest` passa;
  - contra um servidor recém-iniciado, o validador mostra `PASS 01` a `PASS 20`.

---

## Dependencies & Execution Order

### Ordem das fatias

- **S1** (T001–T014), depois **S2** (T015–T024), depois **S3** (T025–T032), depois **S4** (T033–T053), depois o **polimento** (T054–T057).
- As fatias são estritamente sequenciais. Uma fatia só começa depois que o checkpoint da anterior passou e o usuário fez o commit dela.
- Em cada fatia, a ordem de fechamento é: implementação, revisão de origem, checkpoint, higiene e entrega do commit ao usuário.

### Dentro de cada fatia

- **S1**:
  - T001, T002 e T003 vão em sequência, porque T002 e T003 mexem no mesmo `pyproject.toml`;
  - T004, T005 e T006 rodam em paralelo depois de T001;
  - T007 depende de T004 e T005, e T008 depende de T006 e T007;
  - T009 e depois T010, ambas em `servidor.py`, dependem de T007;
  - T011 não gera código;
  - fechamento: T012, T013 e T014.
- **S2**:
  - T015 a T018 vão em sequência, no mesmo arquivo;
  - T019 pode ser escrita em paralelo e passa depois de T017;
  - T020 depende de T018;
  - T021 roda em paralelo a qualquer momento da fatia;
  - fechamento: T022, T023 e T024.
- **S3**:
  - T025 roda em paralelo, porque fica em `dominio.py`;
  - T026, T027 e T028 vão em sequência, em `servidor.py`, e T028 depende de T025;
  - T029 roda em paralelo;
  - fechamento: T030, T031 e T032.
- **S4**:
  - T033 a T040 vão em sequência, todas em `servidor.py`. O middleware (T035 a T037) vem antes do resolver completo (T038), que grava em `_rodada`;
  - T041 não gera código;
  - T042 roda em paralelo;
  - fechamento: T043, os checkpoints T044 a T052 e T053. Cada checkpoint sobe o seu servidor, e os que usam números de pausa começam com `limpar`. Nenhum checkpoint roda durante a espera de 10 minutos da T047.
- **Polimento**: T054 vem primeiro, porque é o que o C12 e o clone limpo conferem. T055 roda antes do commit manual do usuário, e T056 e T057 depois dele. A execução para entre T055 e T056 até o usuário confirmar o commit.

### Relação com as user stories

- US1 fecha em S1. US2, US3 e US4 fecham nas suas fatias.
- US5 se divide entre S1 (T011: `_meta`, tool e resource inexistentes) e S4 (T041 e T048: `-32021`, adulteração, expiração e argumentos divergentes). Os seus cenários são cobertos pelos checkpoints T013 e T044 a T048.

---

## Parallel Example: Fatia S1

```bash
# Depois de T001, os três módulos de base são independentes:
Task: "Criar servidor-mcp/servidor_mcp/mensagens.py com as constantes de contracts/mensagens.md"
Task: "Criar servidor-mcp/servidor_mcp/dominio.py com DIR_DADOS, dataclasses e carregar()"
Task: "Criar servidor-mcp/servidor_mcp/log_requests.py, wrapper ASGI de log no stderr"
```

## Parallel Example: Fatia S2

```bash
# As regras em dominio.py e os testes podem andar juntos:
Task: "Criar instante, regras de janela, duração e sobreposição, conflitos e alternativas em dominio.py"
Task: "Criar servidor-mcp/tests/test_dominio.py com os casos de janela, duração, sobreposição e alternativas"
Task: "Criar scripts/cenarios.py com o subcomando consultar"
```

## Parallel Example: Fatia S3

```bash
Task: "Criar Estado.criar_reserva em servidor-mcp/servidor_mcp/dominio.py"
Task: "Criar o subcomando replay para 01, 02 e 05 em scripts/cenarios.py"
# em sequência, em servidor.py: ReservaOut, Livre e Falha, depois escolha_de_sala, depois reservar_sala
```

## Parallel Example: Fatia S4

```bash
Task: "Completar scripts/cenarios.py com reservar, retry, retry-adulterado, limpar e o replay completo"
# em paralelo com a sequência de servidor.py (T033 a T040), que não se divide
```

---

## Implementation Strategy

### MVP primeiro (Fatia S1)

1. Fases 1 e 2: o pacote, as dependências, as mensagens, a carga, o log e o boot.
2. Fase 3: `listar_salas` e `politica://uso`.
3. **Parar e validar**: T013 (`PASS 02` a `PASS 08`).
4. Entregar o commit ao usuário depois da higiene (T014).

### Entrega incremental

1. S1: o servidor sobe, lista as salas, serve a política e já rejeita os requests fora do protocolo.
2. S2: as regras puras são testadas, e a consulta devolve as mensagens exatas.
3. S3: a reserva livre funciona, e as três tools ficam no formato final do W01.
4. S4: o MRTR completo. Este é o portão da feature: o validador de `PASS 01` a `PASS 20` e C4 a C11.
5. Polimento: README, replay completo (C3), conformidade (C12) e clone limpo.

Cada fatia acrescenta comportamento sem quebrar os checkpoints anteriores. As linhas `PASS` de uma fatia continuam passando nas seguintes.

---

## Notes

- O único código provisório é o ramo de conflito de T027, que devolve `Falha(SEM_ALTERNATIVAS)` em S3 e é substituído em T038. Ele nunca reserva por cima de um conflito.
- `[P]` significa outro arquivo e nenhuma dependência pendente. Todas as tarefas em `servidor.py` são sequenciais.
- `specs/` e `.specify/` são versionados em commits de documentação, separados dos commits de código.
- Nenhuma tarefa executa `git add`, `git commit` nem `git push`. Todo commit é manual, feito pelo usuário ao fim de cada fatia, com a mensagem sugerida em palavras próprias. O staging sugerido é sempre por caminho: `servidor-mcp/` nas fatias e `README.md` no polimento. Nunca `git add -A` nem `git add .`.
- Os textos de erro do SDK (contracts/mensagens.md, parte "Produzidas pelo SDK") não são replicados no código, com a única exceção de `ESTADO_INVALIDO`.
