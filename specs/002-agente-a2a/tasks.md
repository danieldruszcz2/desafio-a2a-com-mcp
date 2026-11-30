---

description: "Lista de tarefas da feature agente-a2a, em três fatias com checkpoint e um polimento"
---

# Tasks: Agente A2A da central de salas

**Input**: documentos de desenho em `specs/002-agente-a2a/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: o agente não tem pytest. O princípio XII reserva o pytest às regras de domínio, e o agente não tem domínio. O teste de aceite é o `validador/validar.py`, verificações 21 a 36. Os cenários manuais do quickstart rodam com `scripts/cenarios_a2a.py`.

**Organização**: são três fatias sequenciais, A1 a A3, e um polimento. Cada fatia termina num checkpoint verificado contra processos recém-iniciados, e só depois dele fica pronta para o commit, que o usuário faz à mão. Dentro das fatias, as tarefas seguem as user stories da spec:

| Fatia | Fases | Stories | Checkpoint |
|-------|-------|---------|------------|
| A1 | 1 e 2 | nenhuma: é a base de todas | o subcomando `ciclo-mcp` faz o ciclo de pausa e retry com a resposta dada à mão, e o stderr do servidor MCP mostra `tools/list`, `resources/read`, o `tools/call` da pausa e o do retry, com ids diferentes, `retry=sim` e o trace-id propagado |
| A2 | 3, 4 e 5 | US1, US2, US3 e a parte da US6 que não depende da pausa | card igual ao W07, e o validador com `PASS 21` a `PASS 26` e `PASS 35` |
| A3 | 6, 7, 8 e 9 | US4, US5, o restante da US6 e US7 | validador com 36 de 36, replay do W08 ao W10 (SC-003) e conferências do stderr do servidor MCP |
| — | 10 | polimento | README completo, saída do validador, clone limpo e cenários manuais da marca M |

## Formato: `[ID] [P?] [Story] Descrição`

- **[P]**: pode rodar em paralelo, porque usa outro arquivo e não depende de tarefa incompleta.
- **[Story]**: a user story da spec (US1 a US7).
- Os caminhos são relativos à raiz do repositório.

## Convenções

- **Processos recém-iniciados**: todo checkpoint sobe processos novos e nunca reaproveita um processo que já estava no ar. O servidor MCP recém-iniciado tem só as reservas de `dados/`, e o agente recém-iniciado não tem nenhuma Task. Quando um cenário muda as reservas ou as Tasks, o cenário seguinte sobe os dois de novo. Ao fim de cada rodada, os dois são parados.
- **Portas de teste**: os testes nunca sobem um servidor numa porta que já esteja em uso.
  - Antes de subir, `netstat -ano | grep LISTENING` (Git Bash) lista as portas ocupadas, e a rodada escolhe um par livre.
  - O par padrão é `7320` para o agente e `7321` para o servidor MCP. Ele fica longe das portas padrão `7300` e `7301` e das portas `7311` a `7313`, que o spike usa. Se uma delas estiver ocupada, a rodada usa o par seguinte (`7330` e `7331`, e assim por diante).
  - Neste documento, `<pa>` é a porta do agente e `<pm>` é a porta do servidor MCP.
  - As URLs de teste usam `127.0.0.1`. O servidor MCP escuta só nesse endereço, e no Windows `localhost` custa cerca de 2 s por request.
- **Subir e parar**:
  - A chave `REQUEST_STATE_SECRET` é gerada como na "Preparação" do quickstart. Nos restarts com a mesma chave, o valor fica num arquivo fora do repositório, gravado sem quebra de linha.
  - Servidor MCP: `cd servidor-mcp && MCP_PORT=<pm> uv run python -m servidor_mcp 2> ../servidor.log`.
  - Agente: `cd agente && AGENTE_PORT=<pa> MCP_URL=http://127.0.0.1:<pm>/mcp uv run python -m agente 2> ../agente.log`.
  - Os dois arquivos `*.log` ficam fora do versionamento pelo `.gitignore`.
  - Cada processo sobe direto por esse comando, sem script intermediário, para que parar o processo libere a porta.
  - Prontidão do servidor MCP: `curl --max-time 5 http://127.0.0.1:<pm>/` responde 404 na hora. Um `GET /mcp` fica pendurado, e um `POST` acrescenta uma linha ao log.
  - Prontidão do agente: o `agente.log` mostra a linha `central-de-salas agente ouvindo em …`.
  - Depois de parar, `netstat -ano | grep LISTENING | grep ':<porta> '` não mostra nada. Se a porta continuar ocupada, encerre a árvore do processo pelo PID (`taskkill //PID <pid> //T //F` no Git Bash).
- **Validador**: `python3 validador/validar.py --agente http://127.0.0.1:<pa> --mcp http://127.0.0.1:<pm>`, a partir da raiz, contra os dois processos recém-iniciados.
- **Ferramenta de ensaio**: `scripts/cenarios_a2a.py`, que cresce em A1, A2 e A3.
  - Opções globais: `--agente URL`, com padrão `http://127.0.0.1:7300`, e `--mcp URL`, o endpoint completo, com padrão `http://127.0.0.1:7301/mcp`.
  - Todos os subcomandos usam só a biblioteca padrão e rodam com `python3`, exceto o `ciclo-mcp`. Ele importa o pacote do agente e roda com o ambiente dele: `uv run --project agente python scripts/cenarios_a2a.py …`.
- **Busca de higiene** (Git Bash, a partir da raiz). Ela procura só ids, e só no código de `agente/` e de `scripts/`. Deve sair vazia:

  ```bash
  grep -rnE '\b(FR|SC)-[0-9]{3}\b|\bT[0-9]{3}\b|\b(US|A|C|F|Q|S|V|W)[0-9]{1,2}\b' \
    --include='*.py' --include='*.toml' agente/agente agente/pyproject.toml scripts
  ```

  Os padrões cobrem estes ids:
  - requisito: `FR-` e `SC-`;
  - tarefa: `T`;
  - user story: `US`;
  - verificação: `V` do validador, `C` e `Q` dos quickstarts, e `F` e `W`, a notação de rastreio da spec para os passos do fluxo e os exemplos de wire;
  - fatia: `A` desta feature, que coincide com os ids da pesquisa, e `S` da feature 001.
- **Commits**: nenhuma tarefa executa `git add`, `git commit` nem `git push`, porque todo commit é feito à mão pelo usuário.
  - Ao fim de cada fatia, a execução para e entrega três coisas:
    - a lista de arquivos a versionar;
    - o comando `git add` por caminho: `agente/` e `scripts/` nas fatias A1 a A3, e `README.md` no polimento. Nunca `git add -A` nem `git add .`;
    - uma mensagem de commit sugerida, no padrão dos commits da feature 001.
  - A fatia seguinte só começa depois que o usuário confirma o commit.
  - Os documentos de `specs/002-agente-a2a/` e a emenda de `.specify/memory/constitution.md` vão num commit de documentação separado, que o usuário também faz.
- **Regra de escrita**: os arquivos de `specs/002-agente-a2a/spike/` são só evidência da pesquisa.
  - Todo código de `agente/` e de `scripts/` é escrito a partir do plan, do data-model e dos contratos.
  - Nada é copiado do spike: nem trechos, nem nomes de experimento, nem comentários. Onde o spike e o plan divergem, vale o plan.
  - Cada fatia fecha com uma revisão de origem (T013, T025 e T039).
  - Código, comentários, docstrings e textos de ajuda não citam ids, porque a rastreabilidade fica nas specs (princípio XI).

---

## Phase 1: Setup (Fatia A1)

**Purpose**: registrar a porta de ensaio do agente, criar o pacote, travar as dependências e deixar `scripts/` limpo para a busca de higiene.

- [X] T001 Registrar nos documentos da feature a variável `AGENTE_PORT` e o subcomando `ciclo-mcp`. A variável foi decidida para que os testes subam o agente numa porta livre. Nenhum requisito da spec muda: a porta padrão continua `7300`, e o card continua o do W07 (FR-004 e FR-005).
  - Em `specs/002-agente-a2a/plan.md`:
    - acrescentar à tabela "Configuração por ambiente" a linha de `AGENTE_PORT`:
      - não obrigatória, com padrão `7300`;
      - inteiro de 1 a 65535. Fora disso, o boot falha com código 1 e `PORTA_INVALIDA`;
      - muda só a porta de escuta, em `127.0.0.1` e em `::1`. O card continua anunciando `http://127.0.0.1:7300/a2a`;
    - trocar a frase "A porta 7300 e os hosts são fixos, porque a URL do card é fixa no W07." por outra, que diga três coisas: os hosts são fixos, a porta padrão é a 7300 do card, e `AGENTE_PORT` existe para ensaios em portas livres, sem mudar o card;
    - na descrição de `__main__.py`, o boot passa a ler e validar `MCP_URL` e `AGENTE_PORT`, e os sockets passam a ser `127.0.0.1:<porta>` e `[::1]:<porta>`;
    - acrescentar a "Decisões que completam a spec" um item "Porta de ensaio", com a mesma regra;
    - em "Testing", registrar a exceção do `ciclo-mcp`: `scripts/cenarios_a2a.py` usa só a biblioteca padrão, menos esse subcomando, que importa o pacote do agente e roda com o ambiente dele.
  - Na tabela "Boot e log" de `specs/002-agente-a2a/contracts/mensagens.md`:
    - `OUVINDO` passa a `central-de-salas agente ouvindo em http://127.0.0.1:{} (servidor MCP em {})`, com a porta e a URL do MCP;
    - `PORTA_OCUPADA` passa a `Nao foi possivel escutar em 127.0.0.1:{}: {}`;
    - `SEM_IPV6` passa a `Aviso: sem escuta em [::1]:{} ({}); clientes que usam localhost podem demorar`;
    - entra `PORTA_INVALIDA`, com o texto `AGENTE_PORT invalida: use um numero entre 1 e 65535`. Ela sai com código 1, antes de abrir a porta.

    Com a porta padrão, os textos impressos continuam iguais aos de antes.
  - Em `specs/002-agente-a2a/quickstart.md`:
    - em "Subir os dois processos", citar `AGENTE_PORT` ao lado de `MCP_URL`;
    - em "Ferramenta de ensaio", acrescentar a opção `--mcp`, a linha do `ciclo-mcp` (descrito em T012) e a exceção à biblioteca padrão.
- [X] T002 Criar o pacote `agente/agente/` com um `__init__.py` vazio e remover `agente/.gitkeep`, conforme a "Project Structure" do plan. O pacote não é instalado: `agente/pyproject.toml` continua sem `[build-system]`, e `uv run python -m agente`, rodado de `agente/`, resolve o pacote pelo diretório corrente.
- [X] T003 Em `agente/`, rodar `uv add starlette==1.7.0 uvicorn==0.54.0 httpx2==2.14.0 pydantic==2.14.4` (research A9). Conferir três coisas:
  - `agente/pyproject.toml` só tem dependências com `==`: `mcp==2.3.0`, `starlette==1.7.0`, `uvicorn==0.54.0`, `httpx2==2.14.0` e `pydantic==2.14.4`. O `requires-python = ">=3.10"` continua;
  - `agente/uv.lock` foi atualizado e tem uma única entrada de `starlette`, uma de `uvicorn` e uma de `httpx2`, nessas versões;
  - `agente/.python-version` continua `3.10`.
- [X] T004 [P] Em `scripts/cenarios.py`, trocar as três citações de exemplo por palavras, para que a busca de higiene também passe em `scripts/`:
  - os comentários das linhas 281 (`# W03: …`) e 315 (`# W06: …`) passam a falar do "exemplo 03" e do "exemplo 06";
  - a mensagem da linha 287 passa a `sem pausa: o exemplo 04 nao pode rodar`.

  Nenhum comportamento muda, e `python3 scripts/cenarios.py --help` funciona como antes.

---

## Phase 2: Foundational (Fatia A1)

**Purpose**: o que todas as stories usam: mensagens, gramática do pedido, trace, host MCP com sessão por turno e boot. A ferramenta de ensaio já fecha o ciclo de pausa e retry no cliente MCP, antes de existir a ponte.

**⚠️ CRITICAL**: nenhuma tarefa de story começa antes desta fase terminar.

- [X] T005 [P] Criar `agente/agente/mensagens.py` só com as constantes de `specs/002-agente-a2a/contracts/mensagens.md`, já com a emenda de T001. O texto é copiado caractere a caractere da tabela:
  - status da Task:
    - `RESERVA_CONFIRMADA`, com os campos nomeados (`Reserva {reserva} confirmada na {sala}.`);
    - `ALTERNATIVAS` (`alternativas: {}`);
    - `RESERVA_RECUSADA`;
    - `PEDIDO_INVALIDO`, com `<id>`, `<iso8601>` e `<nome>` como texto literal;
    - `SERVIDOR_INDISPONIVEL`, `ERRO_SERVIDOR` (`Erro do servidor MCP: {}`), `FERRAMENTA_INDISPONIVEL` e `RESPOSTA_INESPERADA`;
  - erros JSON-RPC: `JSON_INVALIDO`, `REQUEST_INVALIDO`, `METODO_DESCONHECIDO`, `MENSAGEM_INVALIDA`, `ID_INVALIDO`, `CONTEXTO_DIVERGENTE`, `TASK_NAO_ENCONTRADA`, `TASK_TERMINAL`, `TASK_EM_PROCESSAMENTO` e `VERSAO_NAO_SUPORTADA`;
  - boot e log: `OUVINDO`, `URL_MCP_INVALIDA`, `PORTA_INVALIDA`, `PORTA_OCUPADA`, `SEM_IPV6` e `FALHA_INTERNA` (`Falha inesperada na Task {}: {}`).

  O módulo não importa nada. Nenhum outro módulo terá literal dessas mensagens. O texto da tool em `isError` não é constante: ele passa sem alteração.
- [X] T006 [P] Criar `agente/agente/pedido.py`, puro e sem I/O, com a gramática de `specs/002-agente-a2a/contracts/pedido.md`:
  - `Pedido`, como `dataclass(frozen=True)`, com `sala`, `inicio`, `fim` e `responsavel`, todos `str`. O método `argumentos() -> dict[str, str]` devolve `{"sala", "inicio", "fim", "responsavel"}` nessa ordem, com os valores sem alteração;
  - `Escolha`, como `dataclass(frozen=True)` com `sala: str`, e `Recusa`, como `dataclass(frozen=True)` sem campos;
  - `texto_unico(mensagem: dict) -> str | None`: conta, entre as `parts` da mensagem, as que são objetos com `text` do tipo `str`. Com exatamente uma, devolve o texto com `str.strip()`. Com nenhuma ou com mais de uma, devolve `None`. Parts `raw`, `url` e `data` não contam;
  - `ler_pedido(texto: str) -> Pedido | None`, por `re.fullmatch(r"reservar +sala=(\S+) +inicio=(\S+) +fim=(\S+) +responsavel=(.+)", texto)`. A palavra e as chaves são minúsculas, a ordem é fixa e os separadores são espaços U+0020. O `responsavel` vai até o fim do texto e pode ter espaços;
  - `ler_resposta(texto: str) -> Escolha | Recusa | None`, por `re.fullmatch(r"escolha=(\S+)", texto)`. `recusar` dá `Recusa()`, qualquer outro valor dá `Escolha(valor)`, e o que não casa dá `None`.

  O módulo não confere sala, data, janela nem duração (FR-019). Ele também não compara a escolha com as alternativas: isso é feito pela ponte, contra a pendência. Os exemplos aceitos e recusados das duas tabelas de `contracts/pedido.md` dão o resultado das tabelas. A conferência é feita com um `uv run python -c` em `agente/`, sem arquivo de teste.
- [X] T007 [P] Criar `agente/agente/trace.py`, puro, com as regras da research A8:
  - `Trace`, como `dataclass(frozen=True)`, com `trace_id: str` e `flags: str`;
  - `ler_traceparent(valores: list[str]) -> Trace | None`:
    1. exige exatamente um valor. Zero valores é header ausente, e dois ou mais contam como header inválido;
    2. o valor, depois de `strip()`, começa com `([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})` (`re.match`), só com hexadecimal minúsculo;
    3. versão `ff`, trace-id todo em zeros ou parent-id todo em zeros: inválido;
    4. na versão `00`, o valor tem exatamente 55 caracteres. Numa versão maior, ele é aceito se o 56º caractere, quando existe, for `-`;
    5. um valor válido dá `Trace(trace_id, f"{int(flags, 16) & 0x01:02x}")`, que guarda só o bit `sampled`;
  - `span_recebido(valores: list[str]) -> str | None`: o parent-id do header, só quando `ler_traceparent` aceita o header;
  - `novo_trace() -> Trace`: trace-id de `secrets.token_hex(16)`, gerado de novo se vier todo em zeros, com flags `01`;
  - `traceparent(trace: Trace, proibido: str | None) -> str`: devolve `00-<trace_id>-<span>-<flags>`. O span é um `secrets.token_hex(8)` novo em cada chamada, gerado de novo se vier todo em zeros ou igual a `proibido`.

  O que sai é sempre versão `00`, e o `tracestate` não é lido. Os casos da research A8 dão o resultado descrito lá. A conferência é feita com um `uv run python -c` em `agente/`, sem arquivo de teste. Os casos são:
  - header válido, com flags `00` e com flags `ff`;
  - maiúsculo, trace-id zerado e parent-id zerado;
  - versão `ff`, versão `00` com campo extra e versão `01` colada ou com campo extra;
  - header curto, lixo, dois headers e header ausente.
- [X] T008 Criar `agente/agente/cliente_mcp.py` com a sessão por turno (research A1, A2 e A4). Depende de T003.
  - Imports:
    - `ClientSession` de `mcp.client.session`;
    - `streamable_http_client` de `mcp.client.streamable_http`;
    - `JSONRPCDispatcher` de `mcp.shared.jsonrpc_dispatcher`;
    - `MCPError` de `mcp.shared.exceptions`;
    - os tipos de `mcp.types`.

    Nunca de `mcp_types`, e nunca o `mcp.Client`.
  - Constantes de módulo:
    - `FERRAMENTA = "reservar_sala"`, `POLITICA = "politica://uso"`, `PROTOCOLO = "2026-07-28"` e `TIMEOUT = 5.0`;
    - `INFO = types.Implementation(name="agente-central-de-salas", version="1.0.0")`;
    - `DESCOBERTA = types.DiscoverResult(supported_versions=[PROTOCOLO], capabilities=types.ServerCapabilities(), result_type="complete", ttl_ms=0, cache_scope="public")`;
    - `IDS = itertools.count(1)`, o contador de ids do processo.
  - `SessaoAgente(ClientSession)`, que sobrescreve só `_build_capabilities(self, version)` e devolve `types.ClientCapabilities(elicitation=types.ElicitationCapability(form=types.FormElicitationCapability()))`. Nenhum `elicitation_callback` é passado, então nada no processo responde a uma elicitation.
  - `DespachanteComIds(JSONRPCDispatcher)`, que recebe o par de streams e o iterador de ids. Ele sobrescreve o método público `send_raw_request`: acrescenta `request_id = next(<iterador>)` às `opts` e delega. Não toca em `_allocate_id`.
  - `turno(url: str)`, um `asynccontextmanager` que:
    1. abre `streamable_http_client(url)`;
    2. cria `SessaoAgente(dispatcher=DespachanteComIds(leitura, escrita, IDS), client_info=INFO, read_timeout_seconds=TIMEOUT)` e entra nela;
    3. chama `sessao.adopt(DESCOBERTA)`, sem nenhum request e sem `server/discover`;
    4. entrega a sessão. Nada da sessão sobrevive ao bloco.

  As assinaturas exatas do `JSONRPCDispatcher`, do `ClientSession` e do `streamable_http_client` são as do `mcp==2.3.0` instalado em `agente/.venv`, que a research cita.
- [X] T009 Completar `agente/agente/cliente_mcp.py` com as chamadas e a classificação das falhas. Depende de T005 e T008.
  - `listar(sessao, tp: str)`: `sessao.list_tools(params=types.PaginatedRequestParams(_meta={"traceparent": tp}))`.
  - `ler_politica(sessao, tp: str)`: `sessao.read_resource(POLITICA, meta={"traceparent": tp}, allow_input_required=True)`.
  - `chamar(sessao, argumentos: dict[str, str], tp: str, input_responses=None, request_state=None)`:
    - monta o `tools/call` de `FERRAMENTA` com `arguments=argumentos` e `_meta={"traceparent": tp}`, mais `input_responses` e `request_state` sem alteração, quando vierem;
    - envia o request por `sessao.send_request`, com um `TypeAdapter(types.CallToolResult | types.InputRequiredResult)` de módulo;
    - devolve o `InputRequiredResult` cru, como valor;
    - não usa o `call_tool`, que dispararia um `tools/list` sem traceparent (research A4).
  - `classificar(exc: BaseException) -> str | None`, pela tabela da research A3, sem conhecer Task:

    | Sinal | Mensagem |
    |-------|----------|
    | `MCPError` com `code` `-32001` (timeout) ou `-32000` (conexão fechada) | `SERVIDOR_INDISPONIVEL` |
    | `httpx2.TransportError`, sozinho ou dentro de um grupo de exceções | `SERVIDOR_INDISPONIVEL` |
    | `MCPError` com `code` `-32700` | `RESPOSTA_INESPERADA` |
    | `pydantic.ValidationError` | `RESPOSTA_INESPERADA` |
    | qualquer outro `MCPError` | `ERRO_SERVIDOR.format(code)` |
    | qualquer outra exceção | `None`, que a ponte trata como falha interna |

    Um grupo de exceções é percorrido recursivamente por `.exceptions`, sem `except*` (Python 3.10, research A10). Se o grupo tiver um `httpx2.TransportError`, ele decide. Se não tiver, decide a primeira folha que estiver na tabela. O retorno `None` é a única precisão em relação ao plan: ele separa o sinal do SDK da falha interna, que o data-model trata com `FALHA_INTERNA`.

  A mensagem e o `data` de um `MCPError` nunca chegam à Task (FR-029). O módulo não escreve no stderr.
- [X] T010 [P] Criar `agente/agente/a2a.py` só com `criar_app(url: str) -> Starlette`, que nesta fatia devolve `Starlette(routes=[])`. Esse é o único código provisório da A1, e T017 e T021 acrescentam as rotas. Com ele, o boot já responde HTTP, com 404 em qualquer caminho.
- [X] T011 Criar `agente/agente/__main__.py` com o boot. Depende de T005 e T010.
  - Lê `MCP_URL` com `os.environ.get("MCP_URL") or "http://127.0.0.1:7301/mcp"` e confere, com `urllib.parse.urlsplit`, esquema `http` ou `https` e host não vazio. Se não passar, escreve `URL_MCP_INVALIDA` no stderr e sai com `sys.exit(1)`.
  - Lê `AGENTE_PORT` com `os.environ.get("AGENTE_PORT") or "7300"`. Se não for um inteiro de 1 a 65535, escreve `PORTA_INVALIDA` e sai com código 1.
  - Cria os sockets na porta e faz o bind, sem abrir conexão com o servidor MCP (FR-003):
    - `127.0.0.1:<porta>` é obrigatório. Se o bind falhar, o boot escreve `PORTA_OCUPADA.format(porta, erro)` e sai com código 1;
    - `[::1]:<porta>` é opcional, com `IPV6_V6ONLY` igual a 1. Se não houver IPv6 ou o bind falhar, o boot escreve `SEM_IPV6.format(porta, erro)` e segue só com `127.0.0.1`;
    - `SO_REUSEADDR` só é ligado quando `os.name == "posix"` e fora do cygwin, como faz o asyncio. No Windows, essa opção deixaria outro processo ocupar a mesma porta (research A6).
  - As duas validações acontecem antes de criar qualquer socket, e nenhuma falha de boot deixa porta aberta.
  - Por fim, escreve `OUVINDO.format(porta, url)` no stderr, com `flush=True`, e chama `uvicorn.Server(uvicorn.Config(criar_app(url), log_level="warning", access_log=False)).run(sockets=<os sockets>)`.

  O boot só imprime constantes de `mensagens.py`.
- [X] T012 [P] Criar `scripts/cenarios_a2a.py` com a base da ferramenta de ensaio e o subcomando `ciclo-mcp`. O subcomando fecha o ciclo de pausa e retry do cliente MCP, com a resposta dada à mão, antes de existir a ponte. Depende de T006, T007 e T009.
  - A base usa só a biblioteca padrão:
    - docstring com o uso;
    - `argparse` com as opções globais `--agente` (padrão `http://127.0.0.1:7300`) e `--mcp` (padrão `http://127.0.0.1:7301/mcp`);
    - `sys.stdout.reconfigure(encoding="utf-8")`, como em `scripts/cenarios.py`;
    - `texto_pedido(sala, inicio, fim, responsavel)`, que monta `reservar sala=… inicio=… fim=… responsavel=…`. Ele usa o `horario` importado de `scripts/cenarios.py`, no mesmo diretório (`from cenarios import horario`), e um `hh:mm` vira `2026-11-03Thh:mm:00-03:00`.
  - `ciclo-mcp <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]`:
    1. Só dentro da função do subcomando, põe `<raiz>/agente` em `sys.path` e importa `agente.cliente_mcp`, `agente.pedido`, `agente.trace`, `agente.mensagens` e `mcp.types`. Se o import falhar, avisa que o subcomando roda com `uv run --project agente python scripts/cenarios_a2a.py …` e sai com código 1. Os outros subcomandos nunca importam o agente.
    2. Interpreta o texto de `texto_pedido` com `pedido.ler_pedido`. O trace vem de `trace.ler_traceparent([TP])` quando `--traceparent` é válido, e de `trace.novo_trace()` nos outros casos. O span proibido vem de `trace.span_recebido`.
    3. Faz o turno de abertura num `cliente_mcp.turno(<--mcp>)`: `listar`, `ler_politica` e `chamar`, cada um com um `traceparent` novo.
       - Imprime os nomes das tools e a primeira linha do texto da política.
       - Se vier um `InputRequiredResult`, imprime a linha `mensagens.ALTERNATIVAS` com o `enum` (ou o `const`) de `sala` do `requestedSchema`, na ordem recebida. A chave do `inputRequests` e o requestState ficam só em variáveis locais.
       - Se não vier pausa, imprime o resultado e termina.
    4. Pede a resposta no stderr (`resposta (escolha=<sala> ou escolha=recusar):`) e lê uma linha da entrada padrão, que é interpretada por `pedido.ler_resposta`. Fora do formato, o subcomando termina com código 1, sem retry. Assim a resposta pode ser digitada por uma pessoa ou chegar por um `echo … |`.
    5. Faz o turno do retry num `turno` novo: `chamar` com os mesmos argumentos, o requestState sem alteração e um `traceparent` novo, com o mesmo trace.
       - O `input_responses` é `{chave: types.ElicitResult(action="accept", content={"sala": <escolha>})}` para uma escolha, ou `{chave: types.ElicitResult(action="decline")}` para a recusa.
       - A escolha vai crua: o subcomando não a compara com as alternativas.
       - Imprime o `resultType`, o `isError` e o `structuredContent` ou o texto do resultado.
    6. Se qualquer turno levantar uma exceção, o subcomando sai com código 1 e imprime a mensagem de `cliente_mcp.classificar`, ou o nome do tipo quando ela devolve `None`.
  - O subcomando nunca imprime o requestState. Textos de ajuda e comentários não citam ids.

### Fechamento da fatia A1

- [X] T013 Revisar a origem do código da fatia, em `agente/agente/` e `scripts/cenarios_a2a.py`. O código deve ter sido escrito a partir do plan, do data-model e dos contratos, e não copiado de `specs/002-agente-a2a/spike/`. Onde os dois diferem, vale o plan:

  | Ponto | Plan (deve estar no código) | Spike (não pode aparecer) |
  |-------|-----------------------------|---------------------------|
  | tipos MCP | `mcp.types` | `import mcp_types as types` |
  | sessão | `SessaoAgente`, e `turno(url)` com o timeout fixo de 5 s | `SessaoForm`, `sessao(cls=…, callback=…, timeout=…)` e `turno(url=URL, timeout=…)` |
  | chamada | `chamar(sessao, argumentos, tp, input_responses=None, request_state=None)` | `chamar(s, nome, argumentos, **kw)` |
  | ids | `IDS` no módulo, lido pelo `DespachanteComIds` | `IDS_DO_PROCESSO` e as variantes de teste |
  | trace | `ler_traceparent(valores) -> Trace \| None` e `traceparent(trace, proibido)` | tupla `(trace_id, flags)`, `novo_span(proibido)` e `tp()` |
  | configuração | `MCP_URL` e `AGENTE_PORT`, lidas do ambiente | `REPO = Path(sys.argv[1])`, `PORTA = 7311` e `SEGREDO` |
  | saída | só as constantes de `mensagens.py` | `achado(...)`, `descrever(...)`, `# noqa` e servidores de teste em thread |
- [X] T014 Checkpoint A1, o boot, com o agente recém-iniciado na porta `<pa>` e o servidor MCP desligado:
  - o `agente.log` mostra `central-de-salas agente ouvindo em http://127.0.0.1:<pa> (servidor MCP em http://127.0.0.1:<pm>/mcp)`, e o processo fica no ar mesmo sem o servidor MCP;
  - `curl -s -o /dev/null -w "%{http_code} %{time_total}\n" http://127.0.0.1:<pa>/`, e o mesmo por `localhost`, dão `404` em menos de 0,1 s. Isso mostra a escuta em `::1`. Se o boot avisou `SEM_IPV6`, só vale a medição por `127.0.0.1`;
  - um segundo agente na mesma porta sai com código 1 e `Nao foi possivel escutar em 127.0.0.1:<pa>: …`, sem derrubar o primeiro;
  - os boots com `MCP_URL=ftp://x`, `MCP_URL=http://`, `AGENTE_PORT=0` e `AGENTE_PORT=abc` saem com código 1. Os dois primeiros escrevem `URL_MCP_INVALIDA`, e os dois últimos `PORTA_INVALIDA`. Nenhum deles abre porta, o que o `netstat` confirma;
  - depois de parar o agente, `<pa>` está livre.
- [X] T015 Checkpoint A1, o ciclo de pausa e retry, contra um servidor MCP recém-iniciado na porta `<pm>`, com o stderr em `servidor.log`. O agente não participa deste ciclo, porque o `ciclo-mcp` usa o cliente MCP do agente diretamente.
  1. Rodar:

     ```bash
     echo escolha=sala-fusca | uv run --project agente python scripts/cenarios_a2a.py \
       --mcp http://127.0.0.1:<pm>/mcp ciclo-mcp sala-garagem 14:00 15:00 Marty \
       --traceparent 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
     ```

     A saída mostra as três tools, `versao: 2026-11-01`, `alternativas: sala-fusca, sala-mirante` e o resultado do retry: `complete`, sem `isError`, com `res-0003` em `sala-fusca`, das 14:00 às 15:00, para Marty.
  2. O `servidor.log` ganha exatamente estas quatro linhas, nesta ordem, em que `T` é `4bf92f3577b34da6a3ce929d0e0e4736`:

     | # | Linha |
     |---|-------|
     | 1 | `mcp method=tools/list id=1 alvo=- traceparent=00-T-<span>-01 retry=nao` |
     | 2 | `mcp method=resources/read id=2 alvo=politica://uso traceparent=00-T-<span>-01 retry=nao` |
     | 3 | `mcp method=tools/call id=3 alvo=reservar_sala traceparent=00-T-<span>-01 retry=nao` |
     | 4 | `mcp method=tools/call id=4 alvo=reservar_sala traceparent=00-T-<span>-01 retry=sim` |

     - Os ids são todos diferentes. O do retry continua a contagem, mesmo numa sessão nova.
     - O trace-id do header aparece nas quatro linhas.
     - Os quatro spans são diferentes entre si e diferentes de `00f067aa0ba902b7`.
  3. No mesmo servidor, rodar `echo escolha=recusar | … ciclo-mcp sala-garagem 14:30 15:30 Biff`, sem `--traceparent`.
     - A pausa mostra `alternativas: sala-mirante`, e o retry termina com `reservado: false`.
     - O log ganha mais quatro linhas, de novo com os ids 1 a 4, porque é outro processo.
     - As quatro têm um mesmo trace-id novo, diferente de `T`, com flags `01`, e só a última tem `retry=sim`.
  4. `grep -c "v1\." servidor.log` dá 0, e a saída dos dois `ciclo-mcp` também não mostra o requestState.
- [X] T016 Higiene e preparação do commit manual da fatia A1:
  - a busca de higiene sai vazia, e nenhum comentário nem docstring cita ids;
  - `grep -rnE '^\s*(from|import)\s+servidor_mcp' agente/agente` não acha nada;
  - `git status --short` mostra, além dos documentos de `specs/` e `.specify/`, só os arquivos da fatia:
    - `agente/.gitkeep`, como removido;
    - `agente/pyproject.toml` e `agente/uv.lock`;
    - o pacote `agente/agente/`: `__init__.py`, `__main__.py`, `mensagens.py`, `pedido.py`, `trace.py`, `cliente_mcp.py` e `a2a.py`;
    - `scripts/cenarios.py` e `scripts/cenarios_a2a.py`.

    `__pycache__/`, `.venv/` e os `*.log` ficam de fora pelo `.gitignore`;
  - o comando de staging entregue ao usuário é `git add agente/ scripts/`, que também registra a remoção do `.gitkeep`;
  - a mensagem sugerida segue o padrão dos commits da feature 001, por exemplo `feat: New - A1: pacote do agente com boot, pedido, trace e cliente MCP com sessao por turno e retry cru`;
  - a execução para aqui e entrega ao usuário a lista de arquivos, o comando de staging e a mensagem. Nenhum `git add` nem `git commit` é executado.

**Checkpoint A1**: T014 e T015 aprovados e a fatia entregue para o commit manual do usuário.

---

## Phase 3: User Story 1 - Descobrir o agente pelo Agent Card (Priority: P1) · Fatia A2

**Goal**: o card fixo do W07 no endereço well-known, sem depender do servidor MCP.

**Independent Test**: com o agente recém-iniciado e o servidor MCP ligado ou não, o subcomando `card` não acha nenhuma divergência com o W07.

- [X] T017 [P] [US1] Em `agente/agente/a2a.py`, criar a constante `CARD`: um `dict` com o conteúdo de `response.body` de `exemplos/wire/07-a2a-agent-card.json`, campo a campo e na mesma ordem.
  - Campos: `name`, `description`, `provider`, `version`, `supportedInterfaces`, `capabilities`, `defaultInputModes`, `defaultOutputModes` e `skills`.
  - `supportedInterfaces` tem a URL `http://127.0.0.1:7300/a2a`, `protocolBinding` `JSONRPC` e `protocolVersion` `1.0`.
  - Os três campos de `capabilities` ficam em `false`.
  - A skill `reservar-sala` traz nome, descrição, tags, modos e exemplo.

  O card não é lido do exemplo em tempo de execução. Os textos dele ficam junto da rota, e não em `mensagens.py` (data-model). `criar_app` ganha `Route("/.well-known/agent-card.json", card, methods=["GET"])`, em que `async def card(request)` devolve `JSONResponse(CARD)`.

  A URL do card é sempre a do W07, qualquer que seja `AGENTE_PORT`. Nenhum dado de Task, de pausa ou do servidor MCP entra no card (FR-005).
- [X] T018 [P] [US1] Em `scripts/cenarios_a2a.py`, criar o subcomando `card`:
  - faz `GET <agente>/.well-known/agent-card.json` com `urllib` e imprime o status HTTP e o corpo;
  - compara o corpo, campo a campo, com `response.body` do exemplo 07, usando `exemplo`, `divergencias` e `relatar` importados de `scripts/cenarios.py`. A saída é `igual`, ou os caminhos que divergem;
  - o código de saída é 0 só com HTTP 200 e nenhuma divergência.

---

## Phase 4: User Story 2 - Reservar uma sala livre (Priority: P2) · Fatia A2

**Goal**: Task nova por fora e o ciclo de host MCP por dentro, sem pausa: descoberta, política, chamada e artifact `reserva`.

**Independent Test**: pedir `sala-porao` das 09:00 às 10:00 para Doc e conferir:
- a Task concluída e o artifact;
- o `GetTask` da mesma Task;
- a sequência de requests no `servidor.log`.

- [X] T019 [P] [US2] Criar `agente/agente/tarefas.py`, puro e sem `await`, com o que o caminho livre usa do data-model:
  - os estados, como constantes `str`: `SUBMITTED`, `WORKING`, `INPUT_REQUIRED`, `COMPLETED`, `CANCELED` e `FAILED`, com os valores `TASK_STATE_…`, e `TERMINAIS = frozenset({COMPLETED, CANCELED, FAILED})`;
  - `novo_id(prefixo)`, que devolve `f"{prefixo}-{secrets.token_hex(6)}"`, com 12 hex minúsculos;
  - `Tarefa`, como `dataclass(slots=True)`:
    - campos de wire: `id`, `context_id`, `estado` (começa em `SUBMITTED`), `historico` (`list[dict]`), `mensagem_status` (`dict | None`) e `artifacts` (`list[dict]`);
    - campos internos: `trace` (`Trace`), `pedido` (`Pedido | None`) e `versao_politica` (`str | None`). Eles nunca vão ao wire nem ao log;
  - a mensagem do agente: `{"messageId": novo_id("msg"), "role": "ROLE_AGENT", "parts": [{"text": texto}], "taskId": id, "contextId": context_id}`. Ela é acrescentada ao histórico e guardada em `mensagem_status`, como o mesmo objeto;
  - as transições, como métodos síncronos. Cada uma confere o estado de origem e levanta `ValueError` se ele estiver errado:
    - `trabalhar()`: de `SUBMITTED` para `WORKING`;
    - `concluir(texto, conteudo_artifact)`: de `WORKING` para `COMPLETED`, com a mensagem e `artifacts = [{"artifactId": novo_id("art"), "name": "reserva", "parts": [{"text": conteudo_artifact}]}]`;
    - `falhar(texto)`: de `WORKING` para `FAILED`, com a mensagem e sem artifact;
  - o store `_TAREFAS: dict[str, Tarefa]`, com duas funções:
    - `criar(mensagem_usuario: dict, trace: Trace) -> Tarefa`. O `id` (`task-`) é gerado de novo enquanto já existir no store, e o `context_id` (`ctx-`) enquanto já for usado por outra Task. O histórico começa com o `dict` do usuário como chegou, sem campo acrescentado nem removido;
    - `obter(id) -> Tarefa | None`;
  - `para_wire(tarefa) -> dict`, que devolve `{"id", "contextId", "status": {"state"[, "message"]}, "history", "artifacts"}`:
    - `history` e `artifacts` estão sempre presentes;
    - `status.message` só aparece quando `mensagem_status` não é `None`;
    - não há `timestamp`.

  O módulo não usa `StrEnum` nem `datetime` (Python 3.10, research A10). A pendência e as transições da pausa entram em T030.
- [X] T020 [US2] Criar `agente/agente/ponte.py` com o turno de abertura no caminho livre. Depende de T009 e T019.
  - Os desfechos internos, como `dataclass(frozen=True)`: `Concluida(reserva: dict[str, str])` e `Falhou(texto: str)`. `Pausada` e `Recusada` entram na A3.
  - `async def abrir(url, tarefa, pedido, span)` tem a assinatura do plan, mais a URL do servidor MCP, que `criar_app(url)` repassa. Tudo acontece num único `cliente_mcp.turno(url)`, com um `traceparent(tarefa.trace, span)` novo em cada request:
    1. `listar`. Se a lista não tiver `reservar_sala`, ou se algum campo de `inputSchema.required` dela não estiver entre `sala`, `inicio`, `fim` e `responsavel`, o desfecho é `Falhou(FERRAMENTA_INDISPONIVEL)`, sem `tools/call` (FR-021). Só a primeira página conta.
    2. `ler_politica`. O resultado precisa ser um `ReadResourceResult` com texto em `contents[0]`, e a primeira linha precisa casar com `versao: (\S+)` (`re.fullmatch`). Senão, o desfecho é `Falhou(RESPOSTA_INESPERADA)`, sem `tools/call` (FR-022). A versão vai para `tarefa.versao_politica`.
    3. `chamar(sessao, pedido.argumentos(), tp)` e `_traduzir` do resultado.
  - `_traduzir(resultado)` tem, nesta tarefa, só a linha do sucesso: um `CallToolResult` sem erro, com `structuredContent.reservado` igual a `true` e com `reserva`, `sala`, `inicio`, `fim` e `responsavel` do tipo `str`, dá `Concluida` com esses cinco valores. T023 completa a tabela.
  - `_aplicar(tarefa, desfecho)`:
    - `Concluida` chama `tarefa.concluir(RESERVA_CONFIRMADA.format(reserva=…, sala=…), conteudo)`. O `conteudo` é `json.dumps({"reserva", "sala", "inicio", "fim", "responsavel", "politica"}, ensure_ascii=False)`, com as chaves nessa ordem e os separadores padrão `", "` e `": "`. A `politica` é `tarefa.versao_politica`, mesmo que a tool devolva outra (FR-027);
    - `Falhou` chama `tarefa.falhar(texto)`.

  `ponte.py` importa de `mcp.types` só os tipos de resultado que inspeciona.
- [X] T021 [US2] Em `agente/agente/a2a.py`, criar o endpoint `Route("/a2a", rpc, methods=["POST"])`, com `async def rpc(request)`, na ordem de `specs/002-agente-a2a/contracts/erros-jsonrpc.md`. Depende de T017, T019 e T020.
  - Constantes de protocolo no módulo:
    - os códigos `-32700`, `-32600`, `-32601`, `-32602`, `-32001`, `-32004` e `-32009`;
    - os `reason` `TASK_NOT_FOUND`, `UNSUPPORTED_OPERATION` e `VERSION_NOT_SUPPORTED`;
    - o `ErrorInfo` `{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": <reason>, "domain": "a2a-protocol.org"}`.
  - `_erro(id, code, message, reason=None)` devolve `{"jsonrpc": "2.0", "id": id, "error": {"code", "message"[, "data": [<ErrorInfo>]]}}`. O `data` só aparece nos três erros do A2A. Toda resposta JSON-RPC, de sucesso ou de erro, sai com HTTP 200.
  - Conferências comuns. Elas param no primeiro item que falhar e não criam nem alteram Task:
    1. `json.loads(await request.body())`. Um `ValueError` dá `-32700` `JSON_INVALIDO`, com `id` `null`.
    2. O corpo é um objeto com `"jsonrpc": "2.0"`, `method` do tipo `str` e `id` do tipo `str` ou `int` (nunca `bool` nem `null`). Lote e notificação caem aqui, com `-32600` `REQUEST_INVALIDO`. Daqui em diante, o `id` volta sem alteração na resposta.
    3. O header `A2A-Version`, se presente e não vazio, tem `Major.Minor` igual a `1.0` (`1.0` ou `1.0.x`). Senão, `-32009` `VERSAO_NAO_SUPORTADA`, com `VERSION_NOT_SUPPORTED`. Ausente ou vazio, vale `1.0`, que é o desvio registrado na research A5.
    4. O `method` é `SendMessage` ou `GetTask`. Senão, `-32601` `METODO_DESCONHECIDO`, inclusive para `message/send` e `tasks/get`.
    5. Os `params` são um objeto. Senão, `-32602`, com `MENSAGEM_INVALIDA` no SendMessage ou `ID_INVALIDO` no GetTask.
  - `SendMessage`:
    6. `params.message` é um objeto; `messageId` é `str` não vazio; `role` é `ROLE_USER`; `parts` é uma lista de objetos; e `taskId` e `contextId`, se vierem, são `str`. Senão, `-32602` `MENSAGEM_INVALIDA`, sem criar Task (FR-007).
    7. Sem `taskId`:
       - no mesmo trecho e sem `await`:
         - lê `valores = request.headers.getlist("traceparent")`;
         - o trace é `ler_traceparent(valores)`, ou `novo_trace()` quando ele dá `None` (FR-040);
         - chama `tarefas.criar(message, trace)` e `tarefa.trabalhar()`;
       - o texto vem de `pedido.texto_unico(message)`, e o pedido de `pedido.ler_pedido`;
       - fora do formato, chama `tarefa.falhar(PEDIDO_INVALIDO)`, sem nenhum request MCP (FR-018);
       - no formato, guarda `tarefa.pedido = pedido` e chama `await ponte.abrir(url, tarefa, pedido, span_recebido(valores))`;
       - responde `{"jsonrpc": "2.0", "id": id, "result": {"task": para_wire(tarefa)}}`, depois que a Task chega a um estado terminal (FR-014);
       - o `contextId` de uma mensagem nova é ignorado, e `configuration` e `metadata` também.
  - `GetTask`:
    6. `params.id` é `str`. Senão, `-32602` `ID_INVALIDO`.
    7. `tarefas.obter(id)`. Uma Task desconhecida dá `-32001` `TASK_NAO_ENCONTRADA`, com `TASK_NOT_FOUND` (FR-010).
    8. Responde `result.task` com `para_wire`, na hora e em qualquer estado. O `historyLength` é ignorado.

  O `SendMessage` com `taskId` entra em T024 e T033. Os handlers são `async def`, para que tudo rode no laço do asyncio (research A6 e A7). O `Content-Type` do request não é conferido.
- [X] T022 [P] [US2] Em `scripts/cenarios_a2a.py`, criar os subcomandos de A2A. A tarefa depende de T018, que mexe no mesmo arquivo:

  | Subcomando | Efeito |
  |------------|--------|
  | `pedir <sala> <hh:mm> <hh:mm> <resp> [--traceparent TP]` | `SendMessage` sem `taskId`, com o texto de `texto_pedido` |
  | `enviar <texto> [--task ID] [--context ID] [--traceparent TP]` | `SendMessage` com um texto livre. `--task` e `--context` viram o `taskId` e o `contextId` da mensagem |
  | `consultar <task>` | `GetTask` |
  | `bruto <corpo> [--header NOME:VALOR ...]` | `POST <agente>/a2a` com o corpo exatamente como foi dado, em bytes, sem passar por `json.dumps` |

  - Como no validador, cada `SendMessage` leva um `messageId` `msg-` com 12 hex novos e `role` `ROLE_USER`, e cada request leva um `id` de JSON-RPC novo.
  - `--traceparent` vira o header `traceparent`.
  - Todos os subcomandos imprimem o status HTTP e o corpo JSON. Uma resposta que não é JSON aparece como texto.
  - Quando a resposta traz uma Task, a saída mostra também um resumo: `id`, `state`, o texto da mensagem de status e o texto do artifact.

---

## Phase 5: User Story 3 - Propagar a falha da tool e as falhas da ponte (Priority: P3) · Fatia A2

**Goal**: toda falha termina a Task em `TASK_STATE_FAILED`. A falha da tool chega com o texto dela, e a falha da ponte com a mensagem fixa, sem nenhuma Task presa em `TASK_STATE_WORKING`.

**Independent Test**: pedir uma sala inexistente, um intervalo fora da política, um texto fora do formato e um pedido com o servidor MCP desligado, e conferir em cada Task o estado, a mensagem de status e o histórico.

- [X] T023 [US3] Completar `agente/agente/ponte.py` com as falhas da tool e da ponte. Depende de T020.
  - `_traduzir` ganha as outras linhas da tabela do data-model:

    | Resultado | Condição | Desfecho |
    |-----------|----------|----------|
    | `CallToolResult` com `isError: true` | `content` tem exatamente um bloco de texto | `Falhou(<texto do bloco, sem alteração>)` (FR-028) |
    | `CallToolResult` com `isError: true` | sem bloco de texto, ou com mais de um | `Falhou(RESPOSTA_INESPERADA)` |
    | `CallToolResult` sem erro | qualquer caso que não seja o sucesso de T020 | `Falhou(RESPOSTA_INESPERADA)` |
    | `InputRequiredResult` | qualquer forma, **ramo provisório** | `Falhou(RESPOSTA_INESPERADA)` |

    O ramo provisório nunca responde à elicitation nem reserva nada. T031 o substitui pela pausa.
  - A fronteira do turno, compartilhada pela abertura e pelo retry (por exemplo, `_turno(url, tarefa, passos)`):
    - Dentro do bloco da sessão, um `MCPError` ou um `pydantic.ValidationError` vira `Falhou(classificar(exc))`. O desfecho é decidido ali, sem deixar a exceção atravessar o bloco (research A3).
    - Uma exceção que sai do `async with`, como o grupo com `httpx2.TransportError` de uma queda do transporte, vira `Falhou(classificar(exc))` se ainda não havia desfecho. Se o desfecho já tinha sido decidido dentro do bloco, ele prevalece.
    - Quando `classificar` devolve `None`, o desfecho é `Falhou(RESPOSTA_INESPERADA)`, e o stderr recebe `FALHA_INTERNA.format(tarefa.id, type(exc).__name__)`. A linha traz só o nome do tipo: nem a mensagem da exceção, nem os argumentos, nem o requestState (FR-038).
    - O desfecho é sempre aplicado, para que nenhuma Task fique em `TASK_STATE_WORKING` (data-model).

  Não há retry automático em falha de conexão (research A3).
- [X] T024 [US6] Em `agente/agente/a2a.py`, tratar o `SendMessage` com `taskId` pelas conferências 8 a 11 de `contracts/erros-jsonrpc.md`, que não dependem da pausa. Depende de T021.
  8. A Task existe. Senão, `-32001` `TASK_NAO_ENCONTRADA` com `TASK_NOT_FOUND`, e nenhuma Task é criada (FR-009).
  9. O `contextId` da mensagem, se veio, é igual ao da Task. Senão, `-32602` `CONTEXTO_DIVERGENTE`, e a Task não muda (A2A §3.4.3).
  10. A Task não está em estado terminal. Senão, `-32004` `TASK_TERMINAL` com `UNSUPPORTED_OPERATION` (FR-009).
  11. A Task não está em `TASK_STATE_SUBMITTED` nem em `TASK_STATE_WORKING`. Senão, `-32004` `TASK_EM_PROCESSAMENTO` com `UNSUPPORTED_OPERATION`.

  Nenhuma dessas respostas emite request MCP ou muda a Task, e as quatro conferências rodam sem `await` (research A7). Nesta fatia, nenhuma Task chega a `TASK_STATE_INPUT_REQUIRED`, porque o ramo provisório de T023 termina o conflito em `TASK_STATE_FAILED`. A conferência 12 entra em T033.

### Fechamento da fatia A2

- [X] T025 [US3] Revisar a origem do código da fatia, em `agente/agente/a2a.py`, `agente/agente/tarefas.py`, `agente/agente/ponte.py` e `scripts/cenarios_a2a.py`, com a mesma regra de T013:

  | Ponto | Plan (deve estar no código) | Spike (não pode aparecer) |
  |-------|-----------------------------|---------------------------|
  | card | `CARD` com todos os campos do W07 | o `CARD` reduzido do spike |
  | rotas e erros | `criar_app(url)` com as conferências de `contracts/erros-jsonrpc.md` e as constantes de `mensagens.py` | `app_base()`, o `rpc` de eco e literais de erro |
  | servidor | o boot de `__main__.py` | a classe `Servidor` em thread e `soquetes(porta)` |
  | HTTP do ensaio | as funções de `scripts/cenarios.py`, importadas | o `post` e o `get` do spike |
- [X] T026 [US1] Checkpoint A2, o card (Q1), com o agente recém-iniciado e o servidor MCP desligado:
  - `python3 scripts/cenarios_a2a.py --agente http://127.0.0.1:<pa> card` dá HTTP 200 e `igual` (US1, cenários 1 e 2);
  - com um servidor MCP recém-iniciado, depois de `pedir sala-porao 09:00 10:00 Doc`, o `card` continua `igual`, com o mesmo corpo (cenário 3);
  - `curl -s -o /dev/null -w "%{time_total}\n"` no card fica abaixo de 0,1 s, tanto por `localhost` quanto por `127.0.0.1`;
  - `curl -X POST` no card e `curl -X GET` em `/a2a` dão 405, e um caminho desconhecido dá 404.
- [X] T027 [US2] Checkpoint A2, o validador, contra os dois processos recém-iniciados:
  - continuam passando `PASS 01` a `PASS 20`, e passam também `PASS 21` a `PASS 26` e `PASS 35`;
  - as verificações 27 a 34 e 36 dependem da ponte e podem falhar nesta fatia. As que passarem por acaso, como a 31 e a 34, não contam para o checkpoint;
  - o `agente.log` tem só a linha de boot, mais o `SEM_IPV6` se o boot avisou, e nenhuma `FALHA_INTERNA`. `grep -c "v1\." agente.log` dá 0.
- [X] T028 [US3] Checkpoint A2, complemento com os cenários do quickstart que o validador não cobre. Cada grupo parte dos dois processos recém-iniciados.
  1. Q3 (US2, cenários 1 a 3, 5 e 6):
     - `pedir sala-porao 09:00 10:00 Doc` dá:
       - `TASK_STATE_COMPLETED`, com `Reserva res-0003 confirmada na sala-porao.`;
       - um artifact `reserva`, cujo texto é exatamente `{"reserva": "res-0003", "sala": "sala-porao", "inicio": "2026-11-03T09:00:00-03:00", "fim": "2026-11-03T10:00:00-03:00", "responsavel": "Doc", "politica": "2026-11-01"}`;
       - um `history` com a mensagem do usuário como foi enviada e a do agente, com o mesmo `messageId` da mensagem de status e com o `taskId` e o `contextId` da Task;
       - ids que casam com `^(task|ctx|msg|art)-[0-9a-f]{12}$`;
     - `consultar <task>` devolve a mesma Task, com o mesmo histórico e o mesmo artifact;
     - `pedir sala-aquario 09:00 10:00 Doc` cria outra Task, com `id` e `contextId` novos, e o artifact repete a sala, o intervalo e o responsável do pedido;
     - o `servidor.log` tem seis linhas, todas com `retry=nao` e ids 1 a 6. Cada Task tem a sua sequência, nesta ordem: `tools/list`, `resources/read` de `politica://uso` e `tools/call` de `reservar_sala`.
  2. Q4 (US3, cenários 1 a 3 e 6): a tabela do quickstart dá `TASK_STATE_FAILED`, sem artifact, com o texto exato da tool para `sala-delorean`, para a janela, para a duração e para o intervalo invertido. No par de `sala-mirante` das 11:00 às 12:00, o primeiro conclui, e o segundo dá `Sem alternativas disponiveis no intervalo`, sem passar por `TASK_STATE_INPUT_REQUIRED`. Um `consultar` de cada Task devolve o mesmo estado e a mesma mensagem.
  3. Q5 (US3, cenários 4 e 5, e casos de borda):
     - estes textos terminam em `TASK_STATE_FAILED` com `PEDIDO_INVALIDO` e não acrescentam nenhuma linha ao `servidor.log`:
       - `enviar "reservar a garagem amanha cedo"`;
       - `enviar escolha=sala-fusca`, sem `--task`;
       - um `bruto` com uma mensagem de duas parts de texto;
     - com o servidor MCP parado e a porta `<pm>` livre, `pedir sala-porao 09:00 10:00 Doc` termina em `TASK_STATE_FAILED` com `Servidor MCP indisponivel`, em menos de 30 s (cerca de 2 s no Windows), sem `FALHA_INTERNA` no `agente.log`;
     - com um servidor MCP novo na mesma `<pm>`, e sem reiniciar o agente, o mesmo pedido conclui.
  4. Erros JSON-RPC sem pausa, de `contracts/erros-jsonrpc.md` e do Q9. Todos respondem com HTTP 200:

     | Comando | Esperado |
     |---------|----------|
     | `bruto '{nao json'` | `-32700`, com `id` `null` |
     | `bruto '[]'` | `-32600` |
     | `bruto '{"jsonrpc":"2.0","id":true,"method":"GetTask","params":{"id":"x"}}'` | `-32600` |
     | `bruto '{"jsonrpc":"2.0","id":1,"method":"message/send","params":{}}'` | `-32601` |
     | `bruto '{"jsonrpc":"2.0","id":2,"method":"SendMessage","params":{"message":{"messageId":"m","role":"ROLE_AGENT","parts":[]}}}'` | `-32602`, `MENSAGEM_INVALIDA`, e nenhuma Task criada |
     | `bruto '{"jsonrpc":"2.0","id":3,"method":"GetTask","params":{}}'` | `-32602`, `ID_INVALIDO` |
     | `bruto '{"jsonrpc":"2.0","id":4,"method":"GetTask","params":{"id":"x"}}' --header A2A-Version:0.3` | `-32009`, com `data` `VERSION_NOT_SUPPORTED` |
     | o mesmo, com `--header A2A-Version:1.0` | `-32001`, porque a versão foi aceita |
     | `consultar task-000000000000` | `-32001`, com `data` `TASK_NOT_FOUND` |
     | `enviar escolha=sala-fusca --task task-000000000000` | `-32001`, e nenhuma Task criada |
     | `enviar escolha=sala-mirante --task <concluida>`, e o mesmo para uma Task falha | `-32004`, `TASK_TERMINAL`, com `data` `UNSUPPORTED_OPERATION`. Um `consultar` mostra a Task igual, e o `servidor.log` não ganha linha |
     | `enviar escolha=sala-mirante --task <concluida> --context ctx-000000000000` | `-32602`, `CONTEXTO_DIVERGENTE` |

  Em todos os grupos, o `agente.log` não tem `FALHA_INTERNA`.
- [X] T029 [US3] Higiene e preparação do commit manual da fatia A2, com os mesmos itens de T016:
  - os arquivos são `agente/agente/a2a.py`, `agente/agente/tarefas.py`, `agente/agente/ponte.py` e `scripts/cenarios_a2a.py`;
  - o staging é `git add agente/ scripts/`;
  - a mensagem sugerida é, por exemplo, `feat: Change - A2: Agent Card, SendMessage e GetTask com reserva livre e falhas em TASK_STATE_FAILED`;
  - a execução para e entrega os três itens. Nenhum `git add` nem `git commit` é executado.

**Checkpoint A2**: T026, T027 e T028 aprovados e a fatia entregue para o commit manual do usuário.

---

## Phase 6: User Story 4 - Pausar a Task no conflito e retomar com a escolha (Priority: P4) · Fatia A3

**Goal**: a ponte. O `input_required` cru vira `TASK_STATE_INPUT_REQUIRED`, com a linha de alternativas, e a pendência fica guardada só na Task. A continuação repete o `tools/call` com um id novo, a resposta e o requestState sem alteração.

**Independent Test**: pedir `sala-garagem` das 14:00 às 15:00 e conferir a pausa. Depois, mandar uma escolha fora da lista e um texto fora do formato, e então uma escolha válida, e conferir a Task concluída, o artifact e o par de `tools/call` no `servidor.log`.

- [X] T030 [US4] Em `agente/agente/tarefas.py`, acrescentar a pendência e as transições da pausa (data-model):
  - `Pendencia`, como `dataclass(frozen=True)`, com quatro campos. Ela nunca vai ao wire nem ao log, e nunca é reconstruída:
    - `request_state: str | None`: como recebido, opaco;
    - `chave: str`: a única chave do `inputRequests`;
    - `alternativas: tuple[str, ...]`: na ordem recebida;
    - `argumentos: dict[str, str]`: os do `tools/call` original;
  - o campo `pendencia: Pendencia | None` na `Tarefa`, que fica `None` até a primeira pausa;
  - `pausar(pendencia, texto)`: de `WORKING` para `INPUT_REQUIRED`. Guarda a pendência, que substitui a anterior se houver (FR-037), e acrescenta a mensagem do agente com `texto`;
  - `repetir_pausa(mensagem_usuario)`: só em `INPUT_REQUIRED`, sem mudar de estado. Acrescenta a mensagem do usuário como chegou e uma mensagem nova do agente, com o texto da mensagem de status corrente, byte a byte. A mensagem nova passa a ser a de status, e a pendência não muda (FR-034);
  - `retomar(mensagem_usuario, trace: Trace | None)`: confere `INPUT_REQUIRED` e passa a `WORKING` no mesmo passo. Também acrescenta a mensagem do usuário, troca o trace quando `trace` não é `None` (FR-040) e zera `mensagem_status` (FR-012). A pendência fica até o desfecho do retry;
  - `concluir` e `falhar` passam a descartar a pendência (FR-037).
- [X] T031 [US4] Em `agente/agente/ponte.py`, criar `pausar(tarefa, pendencia)`, o ponto em que o `input_required` vira `TASK_STATE_INPUT_REQUIRED`, e substituir o ramo provisório de T023. Depende de T030.
  - `Pausada(pendencia)` entra entre os desfechos, e `_traduzir` passa a receber os argumentos do `tools/call`.
  - Em `_traduzir`, um `InputRequiredResult` dá `Pausada(Pendencia(request_state, chave, alternativas, argumentos))` quando tem exatamente uma entrada em `inputRequests`, com:
    - `method` `elicitation/create`;
    - `mode` `form`;
    - `requestedSchema.properties.sala` com `enum` (lista não vazia de `str`) ou `const` (`str`).

    As `alternativas` são o `enum` na ordem recebida, ou `(const,)`. Qualquer outra forma, inclusive o modo URL, dá `Falhou(RESPOSTA_INESPERADA)` (FR-030).
  - `pausar` chama `tarefa.pausar(pendencia, ALTERNATIVAS.format(", ".join(pendencia.alternativas)))`. A linha reproduz o que o servidor mandou, sem acrescentar, remover nem reordenar (FR-039). A mensagem da elicitation não é repassada (FR-038).
  - `_aplicar` leva `Pausada` a `pausar`.

  Nada responde à elicitation sem passar pelo cliente A2A: o turno termina, a sessão fecha, e a pendência vive só na Task (princípio XIII).
- [X] T032 [US4] Em `agente/agente/ponte.py`, criar a continuação com a escolha aceita. Depende de T031.
  - `receber_resposta(tarefa, mensagem, trace: Trace | None) -> Escolha | Recusa | None` é **síncrona**, porque é a parte da continuação que precisa rodar sem `await` (research A7):
    - interpreta a resposta com `texto_unico` e `ler_resposta`;
    - se a resposta estiver fora do formato, ou for uma `Escolha` cujo valor não está em `tarefa.pendencia.alternativas`, chama `tarefa.repetir_pausa(mensagem)` e devolve `None`, sem request MCP. A comparação é exata, com diferença de caixa;
    - se a resposta for válida, chama `tarefa.retomar(mensagem, trace)` e a devolve.
  - `async def retomar(url, tarefa, resposta, span)` tem a assinatura do plan, mais a URL:
    - abre um `turno(url)` novo, sem `tools/list` nem `resources/read` (FR-020);
    - chama `chamar(sessao, pendencia.argumentos, traceparent(tarefa.trace, span), input_responses={pendencia.chave: types.ElicitResult(action="accept", content={"sala": resposta.sala})}, request_state=pendencia.request_state)`. O id é novo, porque sai do contador (FR-025);
    - passa o resultado por `_traduzir` e `_aplicar`, pela mesma fronteira de T023. `Concluida` leva a sala escolhida ao artifact, e um novo `input_required` pausa a Task de novo, com a pendência nova (FR-037).

  A recusa entra em T036.
- [X] T033 [US4] Em `agente/agente/a2a.py`, acrescentar a conferência 12 ao `SendMessage` com `taskId`. Depende de T024 e T032.
  - Com a Task em `TASK_STATE_INPUT_REQUIRED`, o handler chama `resposta = ponte.receber_resposta(tarefa, message, ler_traceparent(valores))`.
  - Se a resposta não for `None`, chama `await ponte.retomar(url, tarefa, resposta, span_recebido(valores))`.
  - Responde `result.task` com `para_wire`, depois que a Task chega a `TASK_STATE_INPUT_REQUIRED` ou a um estado terminal.
  - Não há nenhum `await` entre a leitura do corpo, as conferências 8 a 11 e a chamada de `receber_resposta`.
- [X] T034 [P] [US4] Em `scripts/cenarios_a2a.py`, criar os subcomandos `replay` e `concorrer`.
  - `replay` roda a sequência do SC-003 contra os dois processos recém-iniciados:
    1. Envia ao `--mcp` o `request.body` com os `request.headers` dos exemplos 02, 03 e 04, como faz o replay de `scripts/cenarios.py`, reaproveitando `exemplo`, `post`, `pausa_de`, `com_estado`, `comparar_inteiro` e `relatar` de lá:
       - o 02 é comparado inteiro;
       - o 03 é comparado sem o valor do requestState, com a chave do `inputRequests` trocada pela que o servidor emitiu;
       - o 04 vai com a chave e o requestState reais do 03.
    2. Envia ao `<agente>/a2a` o corpo e os headers do exemplo 08. Depois, o do 09, com `params.id` trocado pelo id da Task devolvida, e o do 10, com `params.message.taskId` trocado pelo mesmo id.
    3. Compara cada resposta com o `response.httpStatus` e o `response.body` do exemplo. Antes, normaliza os dois lados: cada valor que casa com `^(task|ctx|msg|art)-[0-9a-f]{12}$` vira um rótulo por prefixo, numerado na ordem em que aparece, percorrendo as chaves em ordem alfabética. Assim só os ids gerados podem variar, e cada um precisa aparecer nos mesmos lugares dos dois lados.
    4. Imprime `igual`, ou as divergências de cada passo, e sai com 0 só se tudo for igual.
  - `concorrer <task> <texto>` dispara ao mesmo tempo dois `SendMessage` com o mesmo `taskId` e o mesmo texto, por duas threads e uma `threading.Barrier`, e imprime as duas respostas.

---

## Phase 7: User Story 5 - Recusar as alternativas (Priority: P5) · Fatia A3

**Goal**: a recusa vai ao servidor MCP como recusa da elicitation, nada é reservado, e a Task termina em `TASK_STATE_CANCELED`.

**Independent Test**: pausar uma Task, responder `escolha=recusar`, conferir o estado cancelado e confirmar, com um pedido seguinte, que nada foi reservado.

- [X] T035 [US5] Em `agente/agente/tarefas.py`, criar `cancelar(texto)`: de `WORKING` para `CANCELED`, com a mensagem, sem artifact e descartando a pendência.
- [X] T036 [US5] Em `agente/agente/ponte.py`, completar a recusa. Depende de T032 e T035.
  - Em `retomar`, uma `Recusa` manda `input_responses={pendencia.chave: types.ElicitResult(action="decline")}`, que sai sem `content` (research A3). O id é novo, e o requestState e os argumentos são os mesmos.
  - `Recusada()` entra entre os desfechos, e `_traduzir` passa a saber se o turno é o retry de uma recusa. Um `CallToolResult` sem erro, com `structuredContent.reservado` igual a `false`, dá `Recusada` só nesse caso. Depois de um `accept`, ou na abertura, ele continua dando `Falhou(RESPOSTA_INESPERADA)` (FR-030 e FR-036).
  - `_aplicar` leva `Recusada` a `tarefa.cancelar(RESERVA_RECUSADA)`.

---

## Phase 8: User Story 6 - Tratar o estado terminal como definitivo (Priority: P6) · Fatia A3

**Goal**: a parte da US6 que depende da pausa. As conferências 8 a 11 já vêm da A2 (T024). Aqui elas são conferidas com Tasks que passaram pela ponte e com uma continuação que chega durante o retry.

**Independent Test**: levar uma Task a cada estado terminal, mandar uma mensagem a cada uma, conferir o erro e confirmar por `GetTask` que nenhuma mudou. Depois, mandar duas continuações ao mesmo tempo para uma Task pausada.

- [X] T037 [US6] Revisar, em `agente/agente/a2a.py`, `agente/agente/ponte.py` e `agente/agente/tarefas.py`, que o estado terminal é definitivo agora que existem pausas e retries:
  - uma Task em `TASK_STATE_COMPLETED`, `TASK_STATE_CANCELED` ou `TASK_STATE_FAILED` nunca chega à ponte, porque a conferência 10 de T024 responde antes;
  - uma continuação que chega durante o retry encontra `TASK_STATE_WORKING` e recebe `TASK_EM_PROCESSAMENTO`, sem um segundo retry com o mesmo requestState. Isso vale porque conferir e mudar o estado acontecem sem `await` (T032 e T033);
  - um `GetTask` durante o retry devolve `TASK_STATE_WORKING` sem `message` (FR-012);
  - toda transição para um estado terminal descarta a pendência, e nenhuma transição sai de um estado terminal (o `ValueError` de T019);
  - um `taskId` desconhecido não cria Task.

---

## Phase 9: User Story 7 - Propagar o traceparent até o servidor MCP (Priority: P7) · Fatia A3

**Goal**: o mesmo trace-id em todos os requests MCP de uma Task, com um span novo em cada um, também na continuação. A abertura já usa o trace desde T021, e a continuação desde T030 e T033.

**Independent Test**: enviar pedidos e continuações com e sem o header, e conferir no `servidor.log` o trace-id e os spans de cada request.

- [X] T038 [US7] Revisar o trace de ponta a ponta em `agente/agente/a2a.py`, `agente/agente/tarefas.py` e `agente/agente/ponte.py`, pelas FR-040 e FR-041 e pela research A8:
  - numa Task nova, o trace é o do header válido, ou um trace novo (T021);
  - numa continuação, um header válido substitui o trace guardado, e um header ausente, malformado ou repetido mantém o guardado (T030 e T033);
  - o span proibido é sempre o do header do `SendMessage` corrente, e cada request MCP tem um span novo;
  - duas Tasks pausadas ao mesmo tempo nunca trocam de trace, porque o trace vive na Task.

### Fechamento da fatia A3

- [X] T039 [US7] Revisar a origem do código da fatia, em `agente/agente/tarefas.py`, `agente/agente/ponte.py`, `agente/agente/a2a.py` e `scripts/cenarios_a2a.py`, com a mesma regra de T013:

  | Ponto | Plan (deve estar no código) | Spike (não pode aparecer) |
  |-------|-----------------------------|---------------------------|
  | pausa | `pausar(tarefa, pendencia)` e a conferência da forma do `input_required` | leitura direta de `input_requests`, sem conferir `mode` nem schema |
  | atomicidade | `receber_resposta` síncrona, chamada sem `await` desde as conferências | `app_concorrencia(atomico)` e a variante com `await` |
  | retry | `chamar` com a pendência da Task | chamadas montadas à mão e `ADAPTADOR_CALL` |
  | trace | `traceparent(tarefa.trace, span)` | `tp()` do spike |
- [X] T040 [US4] Checkpoint A3, o validador e as conferências do stderr (SC-001, SC-004 a SC-007 e Q14), contra os dois processos recém-iniciados:
  - o validador mostra `PASS 01` a `PASS 36` e `resumo: 36 passaram, 0 falharam, de 36 verificacoes`, e sai com código 0;
  - `grep <trace-id impresso> servidor.log` acha as linhas dos requests das verificações 24, 27 e 30;
  - o trecho do agente são as últimas 28 linhas `mcp method=`, depois das 20 verificações diretas. Pela sequência do validador:
    - são 8 `tools/list`, 8 `resources/read`, 8 `tools/call` com `retry=nao` e 4 com `retry=sim`. Os retries são o da verificação 30, o da 32 e os dois da 33;
    - cada `tools/call` com `retry=nao` vem depois de um `tools/list` e de um `resources/read` da mesma Task, e não há `tools/list` depois de uma pausa;
    - os 28 ids são diferentes. Com o agente recém-iniciado, eles saem de 1 a 28, em ordem;
    - os 28 spans são diferentes entre si;
    - o trace-id do validador aparece em 7 linhas, das verificações 24, 27 e 30;
    - as outras 21 linhas se dividem em 6 trace-ids próprios, um por Task: a da verificação 32, as duas da 33, a da 35 e as duas da 36. Todas têm flags `01`;
  - `grep -c "v1\." servidor.log` e `grep -c "v1\." agente.log` dão 0, e o `agente.log` não tem `FALHA_INTERNA`.

  Se uma contagem divergir, a diferença é investigada contra a sequência de `validador/validar.py` antes de aceitar o checkpoint.
- [X] T041 [US4] Checkpoint A3, o replay do contrato (SC-003 e Q13). Com os dois processos recém-iniciados, `python3 scripts/cenarios_a2a.py --agente http://127.0.0.1:<pa> --mcp http://127.0.0.1:<pm>/mcp replay` dá:
  - `igual` no 02 e no 04;
  - `igual` no 03, salvo o requestState e a chave;
  - `igual` no 08, com `alternativas: sala-mirante`;
  - `igual` no 09;
  - `igual` no 10, com `Reserva res-0005 confirmada na sala-mirante.` e o artifact do exemplo.

  As únicas variações aceitas são os ids `task-`, `ctx-`, `msg-` e `art-`, e o código de saída é 0.
- [X] T042 [US4] Checkpoint A3, complemento da pausa (Q6 e Q7). Cada grupo parte dos dois processos recém-iniciados.
  1. Q6 (US4, cenários 1 a 5 e 9, e os casos de borda da resposta à pausa):
     - `pedir sala-garagem 14:00 15:00 Marty` dá `TASK_STATE_INPUT_REQUIRED`, com a mensagem exata `alternativas: sala-fusca, sala-mirante`, `artifacts` vazio e duas mensagens no histórico;
     - `consultar <task>` devolve a mesma Task pausada (cenário 2);
     - cada um destes textos, mandado com `enviar <texto> --task <task>`, mantém a Task em `TASK_STATE_INPUT_REQUIRED`:
       - `escolha=sala-aquario`, `escolha=SALA-FUSCA`, `sim`, `escolha=` e `escolha = sala-fusca`;
       - o texto `reservar sala=sala-porao inicio=2026-11-03T09:00:00-03:00 fim=2026-11-03T10:00:00-03:00 responsavel=Doc`;
       - um `bruto` com duas parts de texto e o `taskId`.

       A cada um, a mensagem de status tem o texto idêntico, byte a byte, ao do primeiro passo, com um `messageId` novo, o histórico ganha duas mensagens, e o `servidor.log` não ganha nenhuma linha (cenários 3 e 9);
     - `enviar escolha=sala-fusca --task <task>` dá `TASK_STATE_COMPLETED`, com `Reserva res-0003 confirmada na sala-fusca.` e o artifact em `sala-fusca`, das 14:00 às 15:00, para Marty, com `politica` `2026-11-01` (cenário 4). A mensagem de status é a última do histórico, com o mesmo `messageId`;
     - no `servidor.log`, essa Task tem um `tools/list`, um `resources/read` e dois `tools/call`, todos com ids diferentes. O segundo `tools/call` tem `retry=sim`, e não há `tools/list` depois da pausa (cenário 5).
  2. Q7 (US4, cenários 6 a 8):
     - `pedir sala-fusca 16:00 17:00 Lorraine` e `pedir sala-garagem 14:00 15:00 George` pausam ao mesmo tempo. Com `escolha=sala-mirante` para cada uma, as duas terminam em `TASK_STATE_COMPLETED`, com ids de reserva diferentes, cada uma no intervalo do próprio pedido (cenário 6);
     - com processos novos, `pedir sala-garagem 14:00 15:00 Marty` duas vezes, sem responder, dá exatamente a mesma linha de alternativas nas duas Tasks (cenário 7 e SC-008);
     - `escolha=sala-fusca` conclui a primeira. Na segunda, a mesma escolha termina em `TASK_STATE_FAILED` com `Sala escolhida indisponivel no intervalo`, e um `consultar` mostra o mesmo estado e o mesmo texto (cenário 8).
- [X] T043 [US5] Checkpoint A3, a recusa (Q8), com os dois processos recém-iniciados:
  - `pedir sala-garagem 14:30 15:30 Biff` pausa;
  - `enviar escolha=recusar --task <task>` dá `TASK_STATE_CANCELED`, com `Reserva recusada: nenhuma sala foi reservada.` e sem artifact. No `servidor.log`, o segundo `tools/call` dessa Task tem `retry=sim` (cenário 1);
  - `consultar <task>` devolve `TASK_STATE_CANCELED` com a mesma mensagem (cenário 3);
  - `pedir sala-fusca 14:30 15:30 Biff` conclui, o que mostra que a recusa não reservou nada (cenário 2).
- [X] T044 [US6] Checkpoint A3, o estado terminal e a concorrência (Q9 e Q12), com os dois processos recém-iniciados:
  - Monte uma Task em cada estado terminal:
    - `pedir sala-porao 09:00 10:00 Doc`, que conclui;
    - `pedir sala-garagem 14:00 15:00 Marty` seguido de `escolha=recusar`, que cancela;
    - `pedir sala-delorean 09:00 10:00 Doc`, que falha.

    `enviar escolha=sala-mirante --task <id>` para cada uma dá `-32004` `TASK_TERMINAL`, com `data` `UNSUPPORTED_OPERATION`. Um `consultar` mostra cada Task igual, e o `servidor.log` não ganha nenhuma linha (cenários 1 e 2, e SC-010).
  - Para uma Task pausada:
    - `enviar <escolha válida> --task <pausada> --context ctx-000000000000` dá `-32602` `CONTEXTO_DIVERGENTE`, e a Task continua pausada;
    - a mesma escolha com `--context <contextId da Task>` segue para o retry e conclui (A2A §3.4.3).
  - Para outra Task pausada, `concorrer <task> <escolha válida>` dá uma resposta `TASK_STATE_COMPLETED` e outra `-32004` `TASK_EM_PROCESSAMENTO`. No `servidor.log`, essa Task tem um único `tools/call` com `retry=sim` (research A7).
- [X] T045 [US7] Checkpoint A3, o trace (Q10), com os dois processos recém-iniciados. Os valores são `T=4bf92f3577b34da6a3ce929d0e0e4736`, `S=00f067aa0ba902b7`, `T2=0af7651916cd43dd8448eb211c80319c` e `S2=b7ad6b7169203331`. Os pedidos em conflito são escolhidos para ainda terem alternativas no estado corrente:

  | Passo | Esperado no `servidor.log` |
  |-------|----------------------------|
  | `pedir sala-porao 09:00 10:00 Doc --traceparent 00-$T-$S-01` | os três requests com `traceparent=00-$T-<span>-01`, com três spans diferentes entre si e diferentes de `$S` |
  | `pedir sala-garagem 14:00 15:00 Marty --traceparent 00-$T-$S-01`, e depois `enviar escolha=<alternativa> --task <task>` sem header | o retry com `$T` |
  | uma nova pausa com `$T`, e depois `enviar escolha=<alternativa> --task <task> --traceparent 00-$T2-$S2-01` | o retry com `$T2` e um span diferente de `$S2` |
  | dois `pedir` sem header | cada Task com um trace-id próprio e novo, o mesmo em todos os requests dela, com flags `01` |
  | `pedir … --traceparent` com o trace-id em maiúsculas, com `ff-$T-$S-01` ou com `00-000…0-$S-01` (trace-id zerado) | header tratado como ausente: um trace-id novo |
  | `pedir … --traceparent 00-$T-$S-00` | os requests com flags `00` |
  | duas Tasks pausadas, uma aberta com `$T` e a outra com `$T2`, e as duas continuações sem header | cada retry com o trace da própria Task |

  O trace-id que o validador imprime também aparece no `servidor.log`, como já conferido em T040.
- [X] T046 [US7] Higiene e preparação do commit manual da fatia A3, com os mesmos itens de T016:
  - os arquivos são `agente/agente/tarefas.py`, `agente/agente/ponte.py`, `agente/agente/a2a.py` e `scripts/cenarios_a2a.py`;
  - o staging é `git add agente/ scripts/`;
  - a mensagem sugerida é, por exemplo, `feat: Change - A3: ponte do input_required para TASK_STATE_INPUT_REQUIRED, continuacao, recusa e trace na continuacao`;
  - a execução para e entrega os três itens. Nenhum `git add` nem `git commit` é executado.

**Checkpoint A3**: T040 a T045 aprovados e a fatia entregue para o commit manual do usuário.

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: README do agente, saída do validador, clone limpo e cenários manuais ponta a ponta da marca M.

- [X] T047 Em `README.md`, completar "Como rodar" com a parte do agente. A parte do servidor MCP continua como está:
  - em "Pré-requisitos", o uv baixa o Python 3.10 fixado em `servidor-mcp/.python-version` e em `agente/.python-version`, e o Python do sistema serve ao validador e a `scripts/`;
  - uma subseção "Agente A2A", depois de "Servidor MCP", com:
    - `cd agente && uv sync` e `uv run python -m agente`, num terminal separado, com o servidor MCP no ar ou não;
    - a linha de boot `central-de-salas agente ouvindo em http://127.0.0.1:7300 (servidor MCP em http://127.0.0.1:7301/mcp)`, e Ctrl+C para encerrar;
    - a tabela de variáveis:
      - `MCP_URL`, com padrão `http://127.0.0.1:7301/mcp`, que aceita `http` ou `https` com host;
      - `AGENTE_PORT`, com padrão `7300`, um inteiro de 1 a 65535. Ela muda só a porta de escuta, e o card continua anunciando `http://127.0.0.1:7300/a2a`;
    - um exemplo com as duas variáveis mudadas, em bash e em PowerShell;
    - a tabela das mensagens de boot: `URL_MCP_INVALIDA`, `PORTA_INVALIDA` e `PORTA_OCUPADA`, que saem com código 1, e o aviso `SEM_IPV6`;
    - a escuta em `127.0.0.1` e em `::1`, e as Tasks em memória, que se perdem num restart do agente;
    - o que vai para o stderr do agente: só o boot e as falhas inesperadas, nunca o requestState;
  - um passo a passo com `curl` em bash, que reproduz o fluxo do SC-011 com os dois processos recém-iniciados, com o resultado esperado de cada passo:
    1. o card;
    2. `SendMessage` com `sala-garagem` das 14:00 às 15:00, que pausa com `alternativas: sala-fusca, sala-mirante`;
    3. a continuação `escolha=sala-mirante`, com o `taskId` copiado da resposta, que conclui em `sala-mirante`;
    4. o mesmo pedido de novo, que pausa com `alternativas: sala-fusca`, seguido de `escolha=recusar`, que dá `TASK_STATE_CANCELED`;
    5. um pedido para `sala-inexistente`, que dá `TASK_STATE_FAILED` com `Sala inexistente: sala-inexistente`;
    6. um `GetTask`.

    O passo a passo mostra também o header `traceparent` opcional;
  - em "Validador", troca o parágrafo que diz que as verificações 21 a 36 falham por estes três pontos:
    - com os dois processos recém-iniciados, as 36 verificações passam e o código de saída é 0;
    - com só o servidor MCP no ar, passam as verificações 1 a 20;
    - o agente também escuta em `::1`, então só os requests ao servidor MCP pagam a espera do `localhost`.

  Os comandos usam `python3` e a porta padrão. O PowerShell só aparece onde há variável de ambiente. O texto não cita ids de requisito nem de tarefa.
- [X] T048 Em `README.md`, preencher "Onde a ponte acontece", com o arquivo e a função de cada ponto, conferidos contra o código final:
  - `agente/agente/ponte.py`, `pausar`: o `input_required` cru vira `TASK_STATE_INPUT_REQUIRED`, com a linha `alternativas: …`, e a pendência fica guardada na Task. A pendência tem o requestState, a chave do `inputRequests`, as alternativas e os argumentos;
  - `agente/agente/ponte.py`, `receber_resposta` e `retomar`: a continuação confere a escolha contra a pendência e repete a pausa, sem request MCP, ou dispara o retry;
  - `agente/agente/cliente_mcp.py`, `chamar`: o requestState e o `inputResponses` voltam ao servidor sem alteração, num `tools/call` com id novo. `SessaoAgente` é o motivo pelo qual nada responde à elicitation sozinho;
  - `agente/agente/tarefas.py`: onde fica o estado das Tasks, no `dict` do processo, e a `Pendencia`.

  A seção abre com um resumo curto do caminho de um pedido, do `SendMessage` até o retry.
- [X] T049 Em `README.md`, acrescentar a "Decisões técnicas" a parte do agente, em palavras próprias e sem ids:
  - uma sessão MCP por turno da Task, com os ids de JSON-RPC saindo de um contador do processo, e por que não uma sessão por processo ou por Task;
  - o `tools/call` vai por `send_request`, para não disparar o `tools/list` escondido do `call_tool`;
  - a capability `{"elicitation": {"form": {}}}` vem de uma subclasse do `ClientSession`. Essa é uma limitação do SDK documentada, como pede o princípio X:
    - sem callback, o SDK não anuncia elicitation, e com callback anuncia `form` e `url` e responde sozinho;
    - a evidência reproduzível é `specs/002-agente-a2a/spike/spike_cliente.py`, com a saída em `specs/002-agente-a2a/spike/saida.txt` e o comando de reprodução da research;
    - o risco do método privado é mitigado pela versão travada;
  - outra limitação do SDK: os códigos `-32603` e `-32600` que ele sintetiza para corpos fora do JSON-RPC aparecem como `Erro do servidor MCP: <code>`;
  - o timeout de 5 s por request MCP, a mensagem `Servidor MCP indisponivel` e a ausência de retry automático;
  - os erros do A2A:
    - os códigos `-32001`, `-32004` e `-32009`, com `data` `google.rpc.ErrorInfo`;
    - HTTP 200 em toda resposta JSON-RPC;
    - o `A2A-Version` ausente atendido como `1.0`, um desvio registrado;
  - duas continuações ao mesmo tempo são resolvidas pelo estado da Task, sem lock;
  - as regras do trace W3C: só o bit `sampled` é repassado, há um span novo por request, e não há OpenTelemetry;
  - a escuta em `127.0.0.1` e em `::1`, e `AGENTE_PORT` com o card fixo;
  - as Tasks ficam em memória.
- [X] T050 Em `README.md`, preencher "Saída do validador" com a saída completa de uma execução nova, contra os dois processos recém-iniciados, num bloco `text`, precedida do comando usado. Depois, conferir o README inteiro:
  - ele tem exatamente as quatro seções, nesta ordem: "Como rodar", "Onde a ponte acontece", "Decisões técnicas" e "Saída do validador";
  - a busca de higiene, com o mesmo padrão, aplicada a `README.md`, sai vazia;
  - os comandos citados funcionam como estão escritos.
- [X] T051 Preparação do commit manual do polimento:
  - o arquivo é `README.md`, e o staging é `git add README.md`;
  - a mensagem sugerida é, por exemplo, `docs: README com o agente A2A, a ponte e a saida do validador`;
  - se ainda não tiver sido feito, a execução lembra também o commit de documentação: `git add .specify/memory/constitution.md specs/002-agente-a2a/`, com uma mensagem como `docs: constitution, especificacao, plano e tarefas do agente A2A`. O clone limpo de T053 e T054 precisa dos dois commits, porque o servidor espião do Q2 fica em `specs/`;
  - a execução para até o usuário confirmar os commits. Nenhum `git add` nem `git commit` é executado.
- [ ] T052 Conformidade do repositório (Q15 e itens 3 a 6 da Verificação de Conformidade), depois dos commits:
  - a busca de higiene sai vazia;
  - `grep -rnE '^\s*(from|import)\s+servidor_mcp' agente/agente` e `grep -rnE '^\s*(from|import)\s+agente' servidor-mcp/servidor_mcp` não acham nada;
  - `grep -A10 '^dependencies' agente/pyproject.toml` mostra só `==`;
  - `git diff --stat 263f17e -- dados exemplos validador` sai vazio;
  - `git ls-files agente` inclui `.python-version`, `pyproject.toml`, `uv.lock` e o pacote, e não inclui `.gitkeep`. `git ls-files servidor-mcp/uv.lock agente/uv.lock` lista os dois.
- [ ] T053 Verificação final num clone limpo do commit final, que cobre os itens 1, 2 e 9 da Verificação de Conformidade. O clone pode ser feito, por exemplo, com `git clone . <diretório temporário fora do repositório>`.
  - A verificação segue só o `README.md`, sem consultar o quickstart nem as Convenções.
  - Todo comando que o README documenta é executado como está escrito, e os blocos de PowerShell rodam no PowerShell. A única troca permitida é a porta: as portas de teste entram pelas variáveis e opções que o próprio README documenta.
  - Conferências:
    - `uv sync` funciona em `servidor-mcp/` e em `agente/`;
    - `cd servidor-mcp && uv run pytest` passa por completo (item 2);
    - boot do servidor MCP:
      - a geração e o export de `REQUEST_STATE_SECRET` funcionam em bash e em PowerShell;
      - o servidor sobe e escreve a linha de boot documentada;
      - o exemplo com `MCP_PORT` e `MCP_PATH` trocados sobe no caminho indicado, com uma porta de teste no lugar da porta do exemplo;
      - cada linha da tabela de erros de boot do README sai com código 1 e com a mensagem do README, sem abrir porta: `REQUEST_STATE_SECRET` ausente, não hexadecimal ou com menos de 32 bytes, e `MCP_PORT` fora da faixa;
    - boot do agente:
      - o agente sobe e escreve a linha de boot documentada, com o servidor MCP no ar e sem ele;
      - o exemplo com `MCP_URL` e `AGENTE_PORT` trocados funciona em bash e em PowerShell;
      - cada mensagem de boot do README aparece no caso que o README descreve e sai com código 1: URL do MCP inválida, porta fora da faixa e porta ocupada;
    - os dois processos sobem nas portas de teste pelas variáveis que o README documenta: `MCP_PORT`, `MCP_URL` e `AGENTE_PORT`;
    - contra os dois processos recém-iniciados, o validador, com `--agente` e `--mcp` nessas portas, mostra `PASS 01` a `PASS 36` e sai com código 0 (item 1);
    - com os dois processos recém-iniciados de novo, o passo a passo com `curl` do README dá os resultados que ele promete (SC-011).
  - Se algum comando do README não funcionar como está escrito, a correção vai para o README ou para o código e gera uma nova entrega de commit, como em T051.
- [ ] T054 Cenários manuais ponta a ponta da marca M da spec, no mesmo clone, cada um com os processos recém-iniciados nas portas de teste e conforme `specs/002-agente-a2a/quickstart.md`:
  1. Q2, que cobre o cenário 4 da US2, a FR-023 e a FR-024:
     - suba o servidor espião com `MCP_PORT=<pm> <python de servidor-mcp/.venv> -I specs/002-agente-a2a/spike/servidor_espiao.py . 2> espiao.log`, com `REQUEST_STATE_SECRET` exportada;
     - suba o agente com `MCP_URL=http://127.0.0.1:<pm>/mcp` e rode `pedir sala-porao 09:00 10:00 Doc`;
     - o `espiao.log` tem os três pares de linhas da tabela do Q2, com o `meta` completo, a capability só com `form` e três ids diferentes.
  2. O cenário 5 da US4 e a FR-020 (Q6, passo 5): numa pausa seguida de escolha, o `servidor.log` mostra para a Task um `tools/list`, um `resources/read` e dois `tools/call` com ids diferentes. O segundo tem `retry=sim`, e não há `tools/list` depois da pausa.
  3. O cenário 1 da US7 e as FR-040 e FR-041 (Q10): a primeira e a última linha da tabela de T045.
  4. Q11, do item 8 da Verificação de Conformidade:
     - uma Task pausa;
     - o servidor MCP é parado e sobe de novo com a mesma `REQUEST_STATE_SECRET`;
     - `escolha=sala-fusca` conclui em `sala-fusca`;
     - o log do processo novo mostra o `tools/call` com `retry=sim` e nenhum `tools/list`.
  5. O restante do item 8, na rodada do validador de T053: o trace-id impresso aparece no stderr do servidor MCP, cada Task tem um `tools/list` antes do primeiro `tools/call`, e o par pausa e retry tem ids diferentes, conferidos como em T040.

  Se algum cenário falhar, a correção volta ao código e gera uma nova entrega de commit, como em T016.

---

## Dependencies & Execution Order

### Ordem das fatias

- As fases seguem esta ordem:
  1. **A1**: T001 a T016;
  2. **A2**: T017 a T029;
  3. **A3**: T030 a T046;
  4. **polimento**: T047 a T054.
- As fatias são estritamente sequenciais. Uma fatia só começa depois que o checkpoint da anterior passou e o usuário fez o commit dela.
- Em cada fatia, a ordem de fechamento é: implementação, revisão de origem, checkpoints, higiene e entrega do commit ao usuário.

### Dentro de cada fatia

- **A1**:
  - T001 vem primeiro, porque `mensagens.py` copia a tabela emendada;
  - T002 vem antes de T003, e T004 roda em paralelo a qualquer momento;
  - T005, T006 e T007 rodam em paralelo depois de T002;
  - T008 depende de T003, e T009 depende de T005 e de T008;
  - T010 roda em paralelo depois de T003, e T011 depende de T005 e de T010;
  - T012 depende de T006, T007 e T009;
  - fechamento: T013, depois T014 e T015, depois T016.
- **A2**:
  - T017, T018 e T019 rodam em paralelo;
  - T020 depende de T019, e T021 depende de T017, T019 e T020;
  - T022 vem depois de T018, no mesmo arquivo, e corre em paralelo com a sequência de `ponte.py` e `a2a.py`;
  - T023 depende de T020, e T024 depende de T021;
  - fechamento: T025, depois T026, T027 e T028, depois T029.
- **A3**:
  - T030, T031, T032 e T033 vão em sequência, e T033 depende também de T024;
  - T034 roda em paralelo a qualquer momento da fatia;
  - T035 vem depois de T030, no mesmo arquivo, e T036 depende de T032 e de T035;
  - T037 e T038 vêm depois de T036;
  - fechamento: T039, depois os checkpoints T040 a T045, cada um com os seus processos recém-iniciados, depois T046.
- **Polimento**:
  - T047, T048, T049 e T050 vão em sequência, porque mexem no mesmo `README.md`;
  - T051 para a execução até os commits do usuário;
  - T052, T053 e T054 só rodam depois desses commits.

### Relação com as user stories

- US1, US2 e US3 fecham em A2. US4, US5 e US7 fecham em A3.
- US6 se divide entre A2 e A3:
  - em A2, T024 trata as conferências 8 a 11, que não dependem da pausa;
  - em A3, T037 e T044 cobrem as Tasks que passaram pela ponte e a continuação durante o retry.
- O trace da abertura (US7) já entra em A2, por T021. A A3 acrescenta o trace da continuação.

---

## Parallel Example: Fatia A1

```bash
# Depois de T002, os três módulos puros são independentes:
Task: "Criar agente/agente/mensagens.py com as constantes de contracts/mensagens.md"
Task: "Criar agente/agente/pedido.py com texto_unico, ler_pedido e ler_resposta"
Task: "Criar agente/agente/trace.py com ler_traceparent, span_recebido, novo_trace e traceparent"
# Em paralelo, a qualquer momento:
Task: "Trocar as citações de exemplo dos comentários de scripts/cenarios.py"
```

## Parallel Example: Fatia A2

```bash
Task: "Criar CARD e a rota do card em agente/agente/a2a.py"
Task: "Criar o subcomando card em scripts/cenarios_a2a.py"
Task: "Criar agente/agente/tarefas.py com estados, Tarefa, store e para_wire"
# depois, em sequência: ponte.abrir (T020), o endpoint /a2a (T021) e as falhas (T023 e T024)
```

## Parallel Example: Fatia A3

```bash
Task: "Criar os subcomandos replay e concorrer em scripts/cenarios_a2a.py"
# em paralelo com a sequência T030 a T036 em tarefas.py, ponte.py e a2a.py, que não se divide
```

---

## Implementation Strategy

### Base primeiro (Fatia A1)

1. Registrar `AGENTE_PORT` nos documentos, depois o pacote e as dependências.
2. Mensagens, pedido, trace e host MCP com sessão por turno, e o boot.
3. **Parar e validar**: T014 e T015. O cliente MCP pausa e faz o retry cru, com ids do contador e o trace propagado, antes de existir A2A.

### Entrega incremental

1. A1: o agente sobe nas duas pilhas de rede, e o cliente MCP fecha o ciclo de pausa e retry à mão.
2. A2: primeiro incremento usável:
   - o card;
   - a reserva livre por `SendMessage`, com o artifact;
   - o `GetTask`;
   - as falhas em `TASK_STATE_FAILED`;
   - os erros JSON-RPC.
3. A3: a ponte, que é o portão da feature:
   - a pausa e a continuação;
   - a recusa;
   - o estado terminal definitivo;
   - as Tasks simultâneas;
   - o trace na continuação;
   - o validador com 36 de 36, e o replay do SC-003.
4. Polimento: o README, a saída do validador, o clone limpo e os cenários manuais da marca M.

Cada fatia acrescenta comportamento sem quebrar os checkpoints anteriores. As linhas `PASS` de uma fatia continuam passando nas seguintes.

---

## Notes

- Há três pontos de código provisório, todos substituídos dentro da feature:
  - o `criar_app` sem rotas de T010, completado por T017 e T021;
  - o ramo de conflito de T023, que termina em `TASK_STATE_FAILED` e é substituído por T031. Ele nunca responde à elicitation nem reserva;
  - a ausência da conferência 12 em T024, completada por T033.
- `[P]` significa outro arquivo e nenhuma dependência pendente. As tarefas em `ponte.py`, `a2a.py` e `tarefas.py` de uma mesma fatia são sequenciais.
- O cenário 10 da US4, um retry que recebe outro `input_required`, está implementado por T031 e T032: a Task pausa de novo e a pendência é substituída. Ele não tem checkpoint aqui, porque o servidor da feature 001 não produz esse caminho para um agente correto. A spec o declara verificável só com um servidor MCP de teste, que o plan e o quickstart não preveem.
- O `GetTask` em `TASK_STATE_WORKING` sem `message` dura milissegundos e não é observável nos cenários. Ele é garantido por `retomar`, que zera a mensagem de status, e por `para_wire`, e é conferido na revisão de T037.
- Os checkpoints usam `127.0.0.1` e as portas de teste. O README usa os valores padrão, e T053 confirma que as variáveis documentadas bastam para rodar em outras portas.
- Nenhuma tarefa executa `git add`, `git commit` nem `git push`. Todo commit é manual, feito pelo usuário ao fim de cada fatia.
- O staging sugerido é sempre por caminho: `agente/` e `scripts/` nas fatias, `README.md` no polimento, e `specs/002-agente-a2a/` com `.specify/memory/constitution.md` no commit de documentação. Nunca `git add -A` nem `git add .`.
