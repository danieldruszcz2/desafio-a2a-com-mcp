# Feature Specification: Agente A2A da central de salas

**Feature Branch**: sem branch dedicada (trabalho em `main`); diretório `specs/002-agente-a2a`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description:

> Nome curto da feature: agente-a2a. Especifique o agente da central de salas, com código em
> agente/: por dentro, host MCP (cliente HTTP do servidor-mcp já entregue); por fora, servidor
> A2A v1.0 com binding JSON-RPC 2.0 sobre HTTP. Fontes, em ordem de autoridade: (1)
> exemplos/wire/07 a 10, o contrato A2A exato, e 01 a 06 e 11, o contrato MCP que o agente
> consome; (2) validador/validar.py, verificações 21 a 36, o aceite; (3) o enunciado do desafio
> (README original do starter, commit `263f17e`), seções "Comportamento esperado", "Requisitos"
> itens 3, 4 e 5, "Contratos", os critérios "Agente como host MCP", "Agente como servidor A2A" e
> "A ponte", e o "Fluxo do avaliador". Organize em user stories: descoberta pelo Agent Card,
> reserva no caminho livre, falha propagada da tool, pausa e retomada, recusa, estado terminal e
> propagação do traceparent. A spec descreve o quê e o porquê; SDK e estrutura de código ficam
> para o plan. Decisões já tomadas, registradas como requisitos: porta 7300 com `/a2a` e o card
> no well-known; URL do MCP por variável de ambiente; descoberta por Task (tools/list,
> resources/read, tools/call); `_meta` completo e headers espelhados; regras do traceparent;
> formato fixo do pedido e da resposta; linha exata da pausa; escolha fora do enum; retry com id
> novo e recusa como decline; isError como FAILED; artifact e mensagem de sucesso; estado
> terminal definitivo; Tasks em memória e isoladas; o agente não calcula conflito, política nem
> alternativas.

**Notação de rastreio**: `V24` é a verificação 24 de `validador/validar.py`; `W08` é o exemplo
`exemplos/wire/08-*.json`; `F7` é o passo 7 do "Fluxo do avaliador" do README original do
starter (commit `263f17e`); `M` é uma verificação manual do item 8 da Verificação de
Conformidade da constituição.

**Dados iniciais usados nos cenários** (de `dados/`): salas `sala-aquario` (4), `sala-porao`
(6), `sala-garagem` (12), `sala-fusca` (12) e `sala-mirante` (20), com capacidade entre
parênteses; reservas `res-0001` (sala-garagem, 14:00–15:00, Marty) e `res-0002` (sala-fusca,
16:00–17:00, Jennifer); política na versão `2026-11-01`. Todos os horários dos cenários são do
dia 2026-11-03 em -03:00, e cada cenário parte dos dois processos recém-iniciados. Os pedidos
são escritos de forma abreviada: "pedir `sala-garagem` das 14:00 às 15:00 para Marty" é o texto
`reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00
responsavel=Marty`, enviado em um `SendMessage` sem `taskId`.

## Clarifications

### Session 2026-11-29

- Q: Como o agente trata uma resposta à pausa fora do formato `escolha=<valor>`, como `sim`,
  `escolha=` sem valor ou um novo `reservar ...` enviado com o `taskId` da Task pausada? → A: A
  Task não falha. Ela continua em `TASK_STATE_INPUT_REQUIRED` com uma nova mensagem do agente
  idêntica, byte a byte, à linha de alternativas da pausa, sem request MCP e sem mudar a
  pendência, exatamente como a escolha fora do `enum`. Não existe mensagem de resposta inválida.
- Q: Na continuação, o trace-id de um header `traceparent` válido substitui o guardado na Task?
  → A: Sim, confirmado como estava. Ele é usado nos requests MCP da continuação e passa a ser o
  guardado na Task.
- Q: Que unicidade se exige dos ids de JSON-RPC dos requests MCP do agente? → A: O obrigatório é
  que o retry tenha id diferente do request inicial e que nenhum id se repita dentro da mesma
  Task. Unicidade no processo inteiro é desejável, não obrigatória.
- Q: Como a spec chama quem usa o agente pela linha de comando? → A: "um cliente com `curl`".
  "Fluxo do avaliador" fica só como o nome da seção do README original do starter.
- Q: Enquanto uma Task está em `TASK_STATE_SUBMITTED` ou `TASK_STATE_WORKING`, inclusive no
  meio do retry, o `status` dela traz uma `message`? → A: Não. Nesses dois estados o status não
  traz `message`. A regra "mensagem de status igual à última mensagem do agente" vale só para
  `TASK_STATE_INPUT_REQUIRED` e para os estados terminais.

## User Scenarios & Testing *(mandatory)*

O cliente do agente é qualquer programa que fale A2A: o validador, um cliente com `curl` e,
no cenário do desafio, outros agentes da empresa. O agente não tem regra de sala: ele traduz o
pedido A2A em chamadas ao servidor MCP da feature `001-servidor-mcp` e traduz as respostas de
volta. Todas as histórias são obrigatórias para o aceite. A prioridade indica a ordem de
construção, e cada história pode ser testada sozinha contra os dois processos recém-iniciados.

### User Story 1 - Descobrir o agente pelo Agent Card (Priority: P1)

Um cliente A2A que não conhece o agente busca o Agent Card no endereço well-known e descobre,
só por ele, quem é o agente, onde fica o endpoint JSON-RPC, qual versão de protocolo ele fala e
que sabe reservar salas.

**Why this priority**: sem o card nenhum cliente encontra o agente nem sabe como chamá-lo. É o
menor corte que já prova o processo no ar, na porta e no caminho certos.

**Independent Test**: com o agente recém-iniciado, e o servidor MCP ligado ou não, fazer
`GET /.well-known/agent-card.json` e comparar o corpo com W07.

**Acceptance Scenarios**:

1. **Given** o agente recém-iniciado, **When** o cliente faz `GET` em
   `/.well-known/agent-card.json`, **Then** a resposta é HTTP 200 com um JSON igual ao do W07:
   identidade `Central de Salas` versão `1.0.0`, `supportedInterfaces` com a URL
   `http://127.0.0.1:7300/a2a`, `protocolBinding` `JSONRPC` e `protocolVersion` `1.0`,
   capabilities de streaming, push notifications e card estendido em `false`, modos `text/plain`
   e uma única skill de `id` `reservar-sala`. (V21, V22, V23, W07, F3)
2. **Given** o agente recém-iniciado e o servidor MCP desligado, **When** o cliente busca o
   card, **Then** recebe o mesmo card, porque publicar a identidade não depende do servidor MCP.
3. **Given** o agente já atendeu pedidos de reserva, **When** o cliente busca o card de novo,
   **Then** o card é idêntico ao da primeira busca e não traz nada de nenhuma Task.

---

### User Story 2 - Reservar uma sala livre (Priority: P2)

Um cliente A2A envia o pedido em texto, no formato fixo, para um intervalo livre. O agente abre
uma Task, descobre as tools do servidor MCP, lê a política, chama a reserva e conclui a Task com
um artifact que descreve a reserva criada, já com a versão da política.

**Why this priority**: é o caminho principal de valor e exercita as duas pontas da ponte sem a
pausa: Task nova por fora e o ciclo completo de host MCP por dentro.

**Independent Test**: enviar o pedido de `sala-porao` das 09:00 às 10:00 para Doc, conferir a
Task concluída e o artifact, consultar a mesma Task por `GetTask` e ler no stderr do servidor
MCP a sequência de requests que o agente emitiu.

**Acceptance Scenarios**:

1. **Given** os dados iniciais, **When** o cliente pede `sala-porao` das 09:00 às 10:00 para
   Doc, **Then** a resposta traz uma Task nova, com `id` e `contextId` próprios, no estado
   `TASK_STATE_COMPLETED`, com a mensagem de status `Reserva res-0003 confirmada na sala-porao.`
   e um único artifact de `name` `reserva` cujo texto é
   `{"reserva": "res-0003", "sala": "sala-porao", "inicio": "2026-11-03T09:00:00-03:00", "fim": "2026-11-03T10:00:00-03:00", "responsavel": "Doc", "politica": "2026-11-01"}`.
   (V24, V25, W10)
2. **Given** a Task do cenário 1, **When** o cliente envia `GetTask` com o `id` dela, **Then**
   recebe a mesma Task, com `id`, `contextId`, estado `TASK_STATE_COMPLETED`, o histórico e o
   artifact. (V26, W09)
3. **Given** a Task do cenário 1, **When** se lê o histórico dela, **Then** ele traz, em ordem,
   a mensagem do usuário como chegou e a mensagem do agente igual à mensagem de status, com
   `taskId` e `contextId` da Task. (W08, W10)
4. **Given** a Task do cenário 1, **When** se observa o stderr do servidor MCP, **Then**
   aparecem, nesta ordem e com ids de JSON-RPC diferentes, um `tools/list`, um `resources/read`
   de `politica://uso` e um `tools/call` de `reservar_sala`, todos com o `_meta` completo e a
   capability de elicitation em form mode. (M, W01, W02, W05)
5. **Given** duas reservas livres pedidas uma depois da outra, **When** o agente as atende,
   **Then** cada uma tem a sua Task, com `id` e `contextId` distintos, e cada Task faz a sua
   própria descoberta, com um `tools/list` antes do seu `tools/call`.
6. **Given** os dados iniciais, **When** o cliente pede `sala-aquario` das 09:00 às 10:00 para
   Doc, **Then** os argumentos do `tools/call` são exatamente `sala`, `inicio`, `fim` e
   `responsavel` do pedido, como no W02, e nenhum deles é alterado pelo agente.

---

### User Story 3 - Propagar a falha da tool e as falhas da ponte (Priority: P3)

Quando o servidor MCP recusa o pedido por regra de negócio, a Task termina em
`TASK_STATE_FAILED` com a mensagem da tool, sem alteração, visível ao cliente. Quando a falha é
da própria ponte (pedido fora do formato, servidor MCP inalcançável ou resposta fora do
contrato), a Task também termina em `TASK_STATE_FAILED`, com uma mensagem fixa do agente.

**Why this priority**: é assim que as regras de negócio do servidor chegam ao cliente A2A sem
que o agente as reimplemente. Também garante que nenhuma Task fica presa em
`TASK_STATE_WORKING`.

**Independent Test**: pedir uma sala inexistente, um intervalo fora da política, um texto fora
do formato e um pedido com o servidor MCP desligado, e conferir estado, mensagem de status e
histórico de cada Task.

**Acceptance Scenarios**:

1. **Given** os dados iniciais, **When** o cliente pede `sala-delorean` das 09:00 às 10:00 para
   Doc, **Then** a Task termina em `TASK_STATE_FAILED`, com a mensagem de status exatamente
   igual ao texto da tool, `Sala inexistente: sala-delorean`, a mesma mensagem como última
   entrada do histórico e nenhum artifact. (V35, F10)
2. **Given** os dados iniciais, **When** o cliente pede `sala-aquario` das 07:00 às 08:00, das
   09:00 às 12:00 ou das 10:00 às 09:00, **Then** cada Task termina em `TASK_STATE_FAILED` com o
   texto que a tool devolveu (janela, duração ou intervalo inválido), sem alteração.
3. **Given** `sala-mirante` reservada das 11:00 às 12:00, **When** o cliente pede a mesma sala
   no mesmo intervalo, **Then** a Task termina em `TASK_STATE_FAILED` com
   `Sem alternativas disponiveis no intervalo`, sem passar por `TASK_STATE_INPUT_REQUIRED`.
4. **Given** o agente no ar, **When** o cliente envia `reservar a garagem amanha cedo` sem
   `taskId`, **Then** a Task termina em `TASK_STATE_FAILED` com a mensagem
   `Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>`,
   e o servidor MCP não recebe nenhum request.
5. **Given** o servidor MCP desligado, **When** o cliente faz um pedido válido, **Then** a Task
   termina em `TASK_STATE_FAILED` com `Servidor MCP indisponivel`, a resposta chega antes do
   timeout do cliente, e o agente continua atendendo os pedidos seguintes.
6. **Given** uma Task terminada em `TASK_STATE_FAILED`, **When** o cliente envia `GetTask`,
   **Then** recebe a Task no mesmo estado, com a mesma mensagem.

---

### User Story 4 - Pausar a Task no conflito e retomar com a escolha (Priority: P4)

Quando a sala pedida está ocupada, o servidor MCP responde `input_required` com as alternativas
e um requestState opaco. O agente não responde sozinho nem fica esperando: pausa a Task em
`TASK_STATE_INPUT_REQUIRED` com a lista de alternativas e guarda, ligado só àquela Task, tudo o
que precisa para repetir a chamada. Quando o cliente volta com a escolha, referenciando a Task,
o agente repete o `tools/call` original com um id novo, leva a resposta e o requestState sem
alteração, e conclui a Task.

**Why this priority**: é a ponte que dá nome ao desafio, o ponto em que o estado nomeado do MCP
(requestState) encontra o estado nomeado do A2A (Task). Depende do caminho livre.

**Independent Test**: pedir `sala-garagem` das 14:00 às 15:00, conferir a pausa e a linha de
alternativas, mandar uma escolha fora da lista e um texto fora do formato, depois uma escolha
válida, e conferir a Task concluída, o artifact e o par de `tools/call` no stderr do servidor
MCP.

**Acceptance Scenarios**:

1. **Given** `res-0001`, **When** o cliente pede `sala-garagem` das 14:00 às 15:00 para Marty,
   **Then** a Task fica em `TASK_STATE_INPUT_REQUIRED` com a mensagem de status exatamente
   `alternativas: sala-fusca, sala-mirante`, sem prefixo nem saudação, na ordem do `enum`
   recebido, o histórico com a mensagem do usuário e essa mensagem do agente, e `artifacts`
   vazio. (V27, V28, W08, F7)
2. **Given** a Task pausada do cenário 1, **When** o cliente envia `GetTask`, **Then** recebe a
   Task em `TASK_STATE_INPUT_REQUIRED`, com a mesma mensagem e o mesmo histórico. (W09)
3. **Given** a Task pausada do cenário 1, **When** o cliente envia `escolha=sala-aquario` com o
   `taskId` dela, **Then** a Task continua em `TASK_STATE_INPUT_REQUIRED` com a mensagem de
   status idêntica, byte a byte, à da pausa, e o servidor MCP não recebe nenhum request. (V29)
4. **Given** a Task pausada do cenário 1, **When** o cliente envia `escolha=sala-fusca` com o
   `taskId` dela, **Then** o agente repete o `tools/call` de `reservar_sala` com um id de
   JSON-RPC novo, os mesmos argumentos do pedido, `inputResponses` com a mesma chave recebida
   no `inputRequests`, `action` `accept` e `content` `{"sala": "sala-fusca"}`, e o requestState
   idêntico ao recebido; a Task termina em `TASK_STATE_COMPLETED` com a mensagem
   `Reserva res-0003 confirmada na sala-fusca.` e o artifact `reserva` em `sala-fusca`, das
   14:00 às 15:00, para Marty, com `politica` `2026-11-01`. (V30, W04, W10, F8)
5. **Given** o cenário 4, **When** se observa o stderr do servidor MCP, **Then** aparecem dois
   `tools/call` dessa Task com ids diferentes, o da pausa e o do retry, e o do retry com a marca
   de retry. (M, F6)
6. **Given** os dados iniciais, **When** o cliente pede `sala-fusca` das 16:00 às 17:00 para
   Lorraine e `sala-garagem` das 14:00 às 15:00 para George, as duas Tasks ficam pausadas ao
   mesmo tempo, e o cliente responde `escolha=sala-mirante` a cada uma, **Then** as duas
   terminam em `TASK_STATE_COMPLETED`, cada uma com a sua reserva, de ids diferentes, em
   `sala-mirante`, no intervalo do seu próprio pedido. (V33)
7. **Given** os dados iniciais, **When** o cliente faz o mesmo pedido em conflito duas vezes
   seguidas, sem responder a nenhuma das pausas, **Then** as duas Tasks trazem exatamente a
   mesma linha de alternativas. (V36)
8. **Given** duas Tasks pausadas para `sala-garagem` das 14:00 às 15:00, **When** a primeira
   escolhe `sala-fusca` e conclui, e a segunda também escolhe `sala-fusca`, **Then** a segunda
   termina em `TASK_STATE_FAILED` com o texto da tool,
   `Sala escolhida indisponivel no intervalo`.
9. **Given** a Task pausada do cenário 1, **When** o cliente envia, com o `taskId` dela, um
   texto fora do formato da resposta à pausa (`sim`, `escolha=` sem valor ou um novo pedido
   `reservar sala=sala-porao inicio=2026-11-03T09:00:00-03:00 fim=2026-11-03T10:00:00-03:00 responsavel=Doc`),
   **Then** a Task continua em `TASK_STATE_INPUT_REQUIRED` com a mensagem de status idêntica,
   byte a byte, à da pausa, o servidor MCP não recebe nenhum request, e uma escolha válida
   enviada em seguida ainda conclui a Task, porque a pendência não mudou.
10. **Given** uma Task pausada, **When** o retry recebe do servidor MCP um novo `input_required`,
    **Then** a Task volta a `TASK_STATE_INPUT_REQUIRED` com a linha das novas alternativas, e o
    requestState e a chave guardados passam a ser os novos. Com o servidor da feature
    `001-servidor-mcp` esse caminho não ocorre para um agente correto; ele é verificável com um
    servidor MCP de teste.
11. **Given** qualquer execução das histórias 1 a 7, **When** se procura o requestState em
    todas as respostas do agente, incluindo card, `SendMessage`, `GetTask` e erros, **Then** ele
    não aparece em nenhuma. (V34)

---

### User Story 5 - Recusar as alternativas (Priority: P5)

Diante da pausa, o cliente pode não querer nenhuma das alternativas. A recusa é levada ao
servidor MCP como a recusa da elicitation, nada é reservado, e a Task termina em
`TASK_STATE_CANCELED`.

**Why this priority**: fecha o ciclo da pausa com o outro desfecho previsto pelo protocolo. É
pequena e depende da história 4.

**Independent Test**: pausar uma Task, responder `escolha=recusar`, conferir o estado
cancelado e confirmar, com um pedido seguinte, que nada foi reservado.

**Acceptance Scenarios**:

1. **Given** uma Task pausada com o pedido de `sala-garagem` das 14:30 às 15:30 para Biff,
   **When** o cliente envia `escolha=recusar` com o `taskId` dela, **Then** o agente repete o
   `tools/call` com id novo, `inputResponses` com a mesma chave e só `action` `decline`, sem
   `content`, e o requestState sem alteração; o servidor responde sem reservar, e a Task termina
   em `TASK_STATE_CANCELED` com a mensagem `Reserva recusada: nenhuma sala foi reservada.` e
   sem artifact. (V32, W11, F9)
2. **Given** a recusa do cenário 1, **When** o cliente pede `sala-fusca` das 14:30 às 15:30,
   **Then** a reserva é concluída, o que mostra que a recusa não reservou nada.
3. **Given** a Task cancelada do cenário 1, **When** o cliente envia `GetTask`, **Then** recebe
   a Task em `TASK_STATE_CANCELED`, com a mesma mensagem.

---

### User Story 6 - Tratar o estado terminal como definitivo (Priority: P6)

Uma Task concluída, cancelada ou falha não volta a trabalhar. Qualquer `SendMessage` que a
referencie é recusado com erro de JSON-RPC, sem efeito sobre ela e sem request ao servidor MCP.
Uma Task que o agente não conhece também é erro.

**Why this priority**: protege o produto de uma Task concluída e impede um segundo retry com o
mesmo requestState. Depende apenas de existir uma Task terminal.

**Independent Test**: levar uma Task a cada estado terminal, enviar a ela uma nova mensagem,
conferir o erro e confirmar por `GetTask` que ela não mudou; consultar um id inventado.

**Acceptance Scenarios**:

1. **Given** a Task concluída da história 4, **When** o cliente envia `escolha=sala-mirante`
   com o `taskId` dela, **Then** a resposta é um erro de JSON-RPC, o servidor MCP não recebe
   nenhum request, e um `GetTask` seguinte mostra a Task igual, em `TASK_STATE_COMPLETED`.
   (V31)
2. **Given** uma Task em `TASK_STATE_CANCELED` e outra em `TASK_STATE_FAILED`, **When** o
   cliente envia qualquer mensagem a cada uma, **Then** as duas respostas são erro de JSON-RPC e
   as Tasks não mudam.
3. **Given** o agente no ar, **When** o cliente envia `GetTask` com um `id` que o agente nunca
   emitiu, **Then** a resposta é um erro de JSON-RPC de Task não encontrada.
4. **Given** o agente no ar, **When** o cliente envia `SendMessage` com um `taskId` que o agente
   nunca emitiu, **Then** a resposta é um erro de JSON-RPC de Task não encontrada, e nenhuma
   Task é criada.

---

### User Story 7 - Propagar o traceparent até o servidor MCP (Priority: P7)

Quem chama o agente pode mandar o header `traceparent`. O mesmo trace-id segue no `_meta` de
todos os requests MCP daquela Task, com um span-id novo em cada um, e aparece no stderr do
servidor MCP. Assim uma reserva pode ser seguida de ponta a ponta, do cliente A2A até a tool.

**Why this priority**: é observabilidade, não muda o resultado da reserva. Vem por último
porque atravessa todas as histórias anteriores.

**Independent Test**: enviar pedidos e continuações com e sem o header e conferir, no stderr do
servidor MCP, o trace-id e os span-ids de cada request.

**Acceptance Scenarios**:

1. **Given** um pedido livre enviado com o header
   `traceparent: 00-<trace-id T>-<span-id S>-01`, **When** o agente o atende, **Then** o
   `tools/list`, o `resources/read` e o `tools/call` dessa Task levam no `_meta` um
   `traceparent` com o trace-id T, cada um com um span-id diferente dos outros e diferente de S,
   e o stderr do servidor MCP mostra T. (M, F5)
2. **Given** uma Task pausada aberta com o trace-id T, **When** a continuação chega sem o
   header, **Then** o retry leva o trace-id T.
3. **Given** uma Task pausada aberta com o trace-id T, **When** a continuação chega com o
   header de trace-id T2, **Then** o retry leva o trace-id T2.
4. **Given** um pedido enviado sem o header, **When** o agente o atende, **Then** a Task ganha
   um trace-id novo, e todos os requests MCP dela levam esse mesmo trace-id; duas Tasks abertas
   sem header têm trace-ids diferentes.
5. **Given** um pedido com um `traceparent` malformado, **When** o agente o atende, **Then** o
   header é tratado como ausente, e a Task ganha um trace-id novo.
6. **Given** duas Tasks pausadas ao mesmo tempo, abertas com trace-ids diferentes, **When** as
   duas continuações chegam sem header, **Then** cada retry leva o trace-id da sua própria Task.

---

### Edge Cases

- Escolha com valor que não está no `enum` da pausa corrente, inclusive o id de uma sala que
  existe (`escolha=sala-aquario`) ou uma caixa diferente (`escolha=SALA-FUSCA`): a Task continua
  pausada com a mesma linha, sem request ao servidor MCP. A comparação é exata.
- Texto que não segue o formato da resposta à pausa (`sim`, `escolha=` sem valor, mensagem sem
  part de texto ou com mais de uma, um pedido `reservar ...` novo enviado com o `taskId` da Task
  pausada): recebe o mesmo tratamento da escolha fora do `enum`. A Task continua pausada com a
  mesma linha, sem request ao servidor MCP, e a pendência não muda.
- Texto `escolha=...` enviado sem `taskId`: é um pedido novo fora do formato, e a Task nova
  termina em `TASK_STATE_FAILED` com a mensagem de pedido inválido.
- Espaços no começo e no fim do texto são ignorados. O nome do responsável pode ter espaços,
  porque é o último campo e vai até o fim do texto.
- Data inválida, sala inexistente, janela, duração e intervalo invertido não são conferidos pelo
  agente: o pedido segue ao servidor MCP, e o `isError` volta como `TASK_STATE_FAILED` com o
  texto da tool.
- Pausa com uma única alternativa: o servidor pode restringir `sala` por `enum` de um item ou
  por `const`. Nos dois casos a linha é `alternativas: <id>`.
- Retry depois de o requestState expirar (mais de 10 minutos de pausa): o servidor MCP responde
  erro de protocolo, e a Task termina em `TASK_STATE_FAILED` com a mensagem fixa do erro do
  servidor MCP, que cita só o código.
- Servidor MCP reiniciado entre a pausa e a continuação: o agente ecoa o requestState guardado,
  e o retry conclui normalmente, porque o estado da pausa viaja no requestState.
- Agente reiniciado: as Tasks em memória se perdem. `GetTask` e continuações com ids antigos
  recebem erro de Task não encontrada.
- Duas continuações da mesma Task enviadas quase ao mesmo tempo: só a primeira é processada. A
  segunda encontra a Task fora de `TASK_STATE_INPUT_REQUIRED` e é recusada com erro, sem
  disparar um segundo retry.
- Servidor MCP que não oferece `reservar_sala` no `tools/list`, ou cuja política não declara a
  versão na primeira linha: a Task termina em `TASK_STATE_FAILED` com a mensagem fixa do caso, e
  nenhum `tools/call` é emitido.
- Servidor MCP lento ou que não responde: o agente desiste depois de um limite de tempo e
  termina a Task em `TASK_STATE_FAILED` com `Servidor MCP indisponivel`.
- A versão da política no artifact é a lida do resource no início da Task, mesmo que a tool
  devolva outro valor no resultado.

## Requirements *(mandatory)*

### Functional Requirements

**Processo e endereços**

- **FR-001**: O agente DEVE atender HTTP na porta 7300, acessível por `127.0.0.1` e por
  `localhost`, com o endpoint JSON-RPC do A2A em `/a2a` e o Agent Card em
  `/.well-known/agent-card.json`.
- **FR-002**: A URL do servidor MCP DEVE vir de variável de ambiente, com o padrão
  `http://127.0.0.1:7301/mcp`.
- **FR-003**: O agente DEVE ser um processo independente do servidor MCP e falar com ele só por
  HTTP, como um cliente MCP de verdade. Ele DEVE subir e publicar o card mesmo com o servidor
  MCP desligado, porque só fala com ele quando uma Task precisa.

**Agent Card**

- **FR-004**: `GET /.well-known/agent-card.json` DEVE responder HTTP 200 com um JSON igual ao
  do W07, campo a campo: `name`, `description`, `provider`, `version`, `supportedInterfaces`
  (URL `http://127.0.0.1:7300/a2a`, `protocolBinding` `JSONRPC`, `protocolVersion` `1.0`),
  `capabilities` (`streaming`, `pushNotifications` e `extendedAgentCard` em `false`),
  `defaultInputModes`, `defaultOutputModes` e a skill `reservar-sala` com nome, descrição, tags,
  modos e exemplo. (V21, V22, V23, W07)
- **FR-005**: O card DEVE ser fixo: o mesmo conteúdo em toda busca, sem dado de Task, de pausa
  ou do servidor MCP.

**Endpoint A2A**

- **FR-006**: O endpoint `/a2a` DEVE aceitar JSON-RPC 2.0 por `POST` com os métodos
  `SendMessage` e `GetTask` da A2A v1.0. Outros métodos DEVEM ser recusados com erro de método
  não encontrado, e corpos que não sejam JSON-RPC válido com os erros padrão do JSON-RPC, sem
  criar nem alterar Task.
- **FR-007**: Um `SendMessage` DEVE trazer `message` com `messageId`, `role` `ROLE_USER` e
  `parts`. Sem isso, a resposta DEVE ser erro de parâmetros inválidos (`-32602`), sem criar
  Task.
- **FR-008**: Um `SendMessage` sem `taskId` DEVE abrir uma Task nova, com `id` e `contextId`
  gerados pelo agente e únicos no processo. Os ids gerados pelo agente seguem a forma dos
  exemplos: `task-`, `ctx-`, `msg-` e `art-` seguidos de 12 dígitos hexadecimais minúsculos.
  (W08)
- **FR-009**: Um `SendMessage` com `taskId` DEVE ser aceito só quando a Task existe e está em
  `TASK_STATE_INPUT_REQUIRED`. Task desconhecida DEVE dar erro de Task não encontrada. Task em
  estado terminal ou em processamento DEVE dar erro de operação não suportada. Nos dois casos a
  Task não muda e nenhum request MCP é emitido. Os códigos são os definidos pela A2A v1.0
  (`TaskNotFoundError` e `UnsupportedOperationError`), e o plan confirma os valores numéricos.
  (V31)
- **FR-010**: `GetTask` DEVE receber `id` e devolver a Task com o estado corrente. Id
  desconhecido DEVE dar erro de Task não encontrada.
- **FR-011**: As respostas de `SendMessage` e de `GetTask` DEVEM ter a forma de W08 a W10:
  `result.task` com `id`, `contextId`, `status` (`state` e, conforme a FR-012, `message`),
  `history` e `artifacts`.
  Podem variar apenas os ids gerados pelo agente. (V26, W08, W09, W10)
- **FR-012**: O `history` DEVE trazer as mensagens da Task em ordem: as do usuário como
  chegaram, sem campo acrescentado ou removido, e as do agente com `messageId` novo, `role`
  `ROLE_AGENT`, uma única part de texto, `taskId` e `contextId`. Em `TASK_STATE_INPUT_REQUIRED`
  e nos estados terminais, a mensagem de status DEVE ser a última mensagem do agente no
  histórico, com o mesmo `messageId`. Em `TASK_STATE_SUBMITTED` e `TASK_STATE_WORKING`, o status
  NÃO DEVE trazer `message`, nem durante o retry de uma Task que já pausou. `artifacts` DEVE ser
  uma lista vazia enquanto a Task não estiver concluída. (W08, W10)
- **FR-013**: Toda Task DEVE começar em `TASK_STATE_SUBMITTED` e passar por
  `TASK_STATE_WORKING` antes de chegar a `TASK_STATE_INPUT_REQUIRED` ou a um estado terminal
  (`TASK_STATE_COMPLETED`, `TASK_STATE_CANCELED` ou `TASK_STATE_FAILED`). Uma continuação aceita
  DEVE levar a Task de volta a `TASK_STATE_WORKING`, exceto a resposta que não gera retry
  (FR-034: escolha fora do `enum` ou texto fora do formato), que a mantém pausada. Estado
  terminal é definitivo. `GetTask` DEVE refletir o estado corrente a qualquer momento, inclusive
  durante o processamento.
- **FR-014**: O `SendMessage` DEVE responder depois que a Task chegar a
  `TASK_STATE_INPUT_REQUIRED` ou a um estado terminal, nunca antes. Não há streaming nem push
  notification.
- **FR-015**: As Tasks DEVEM ficar em memória no processo do agente, isoladas por Task: o
  pedido, o trace, a versão da política e a pendência de uma Task nunca são lidos nem alterados
  pelo processamento de outra. Elas não sobrevivem a um restart do agente.

**Interpretação do pedido e da resposta à pausa**

- **FR-016**: O pedido DEVE ser o texto da única part de texto da mensagem, sem os espaços do
  começo e do fim, no formato
  `reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>`: a palavra `reservar` e
  os quatro campos nessa ordem, separados por um ou mais espaços, cada chave escrita exatamente
  assim, em minúsculas. Os
  valores de `sala`, `inicio` e `fim` são não vazios e sem espaço. O valor de `responsavel` é
  não vazio e vai até o fim do texto.
- **FR-017**: A resposta à pausa DEVE ser o texto da única part de texto da mensagem, sem os
  espaços do começo e do fim, no formato `escolha=<valor>`, com valor não vazio e sem espaço. O
  valor `recusar` é a recusa, e qualquer outro valor é uma escolha de sala.
- **FR-018**: Um pedido fora do formato (FR-016) DEVE terminar a Task nova em
  `TASK_STATE_FAILED` com a mensagem de pedido inválido (FR-031), sem emitir nenhum request MCP.
  Uma resposta à pausa fora do formato (FR-017), inclusive um novo pedido `reservar ...` enviado
  com o `taskId` da Task pausada, NÃO DEVE terminar a Task: ela recebe o tratamento da escolha
  fora do `enum` (FR-034). Nos dois casos, uma mensagem sem part de texto, ou com mais de uma,
  conta como fora do formato.
- **FR-019**: O agente NÃO DEVE conferir o conteúdo dos valores do pedido (existência da sala,
  validade das datas, janela, duração, sobreposição). Isso é decisão do servidor MCP, e o
  resultado volta pela FR-028.

**Host MCP**

- **FR-020**: Para cada Task, antes do primeiro `tools/call`, o agente DEVE enviar `tools/list`
  e depois `resources/read` de `politica://uso`, nessa ordem. A continuação de uma Task pausada
  reutiliza o que a Task já descobriu e não repete esses dois requests. (M, W01, W05)
- **FR-021**: O agente NÃO DEVE ter lista fixa de tools. Ele escolhe `reservar_sala` entre as
  tools devolvidas pelo `tools/list` da Task e confere que os campos obrigatórios do
  `inputSchema` dela são cobertos pelos campos do pedido. Se a tool não vier, ou o schema exigir
  um campo que o pedido não tem, a Task DEVE terminar em `TASK_STATE_FAILED` com a mensagem fixa
  do caso, sem `tools/call`.
- **FR-022**: A versão da política DEVE ser lida da primeira linha do texto do resource, na
  forma `versao: <valor>`, e guardada na Task. Se a primeira linha não tiver essa forma, a Task
  DEVE terminar em `TASK_STATE_FAILED` com a mensagem de resposta inesperada, sem `tools/call`.
- **FR-023**: Todo request MCP DEVE levar no `_meta` dos `params`, como em W01 a W05:
  `io.modelcontextprotocol/protocolVersion` `2026-07-28`, `io.modelcontextprotocol/clientInfo`
  com `name` `agente-central-de-salas` e `version` `1.0.0`,
  `io.modelcontextprotocol/clientCapabilities` igual a `{"elicitation": {"form": {}}}` e o
  `traceparent` da FR-041. Nada é omitido por ter sido enviado antes: cada request é completo por
  si só.
- **FR-024**: Todo request MCP DEVE levar os headers `Content-Type: application/json`,
  `Accept: application/json, text/event-stream`, `MCP-Protocol-Version: 2026-07-28` e
  `Mcp-Method` com o método do corpo; em `tools/call`, `Mcp-Name` com o nome da tool, e em
  `resources/read`, `Mcp-Name` com a URI. Os headers DEVEM bater com o corpo. (W01 a W05)
- **FR-025**: Cada request MCP emitido pelo agente DEVE ter um id de JSON-RPC que não se repete
  entre os requests da mesma Task, e o retry DEVE ter id diferente do request inicial que ele
  repete. Ids únicos no processo inteiro são desejáveis, mas não obrigatórios. (M, F6)
- **FR-026**: Cada request MCP DEVE ter um limite de tempo, fixado no plan e menor que o timeout
  de 30 segundos do validador. Estourado o limite, ou sem conexão com o servidor, a Task DEVE
  terminar em `TASK_STATE_FAILED` com `Servidor MCP indisponivel`.

**Tradução dos resultados da tool**

- **FR-027**: Um `tools/call` com resultado `complete`, sem erro e com `reservado` igual a
  `true` no `structuredContent` DEVE concluir a Task em `TASK_STATE_COMPLETED` com a mensagem
  `Reserva <reserva> confirmada na <sala>.` e um único artifact, com `artifactId` próprio,
  `name` `reserva` e uma part de texto com o JSON
  `{"reserva": ..., "sala": ..., "inicio": ..., "fim": ..., "responsavel": ...,
  "politica": ...}`, com as chaves nessa ordem e a serialização do W10 (`": "` entre chave e
  valor e `", "` entre pares). Os cinco primeiros valores vêm do `structuredContent`, e
  `politica` é a versão lida do resource (FR-022). Na continuação, `sala` é a sala escolhida.
  (V24, V25, V30, W10)
- **FR-028**: Um `tools/call` com `isError` igual a `true` DEVE terminar a Task em
  `TASK_STATE_FAILED`, com o texto do resultado da tool, sem alteração, como mensagem de status e
  como última mensagem do histórico. (V35)
- **FR-029**: Um erro de JSON-RPC do servidor MCP, em qualquer request da Task, DEVE terminar a
  Task em `TASK_STATE_FAILED` com a mensagem fixa `Erro do servidor MCP: <code>`, citando só o
  código. A mensagem e o `data` do erro não são repassados.
- **FR-030**: Uma resposta do servidor MCP que não se encaixe em nenhum caso desta spec (corpo
  que não é JSON-RPC, `resultType` desconhecido, `inputRequests` sem exatamente uma entrada
  `elicitation/create` em form mode com `sala` restrita por `enum` ou `const`, `reservado`
  igual a `false` depois de um `accept`) DEVE terminar a Task em `TASK_STATE_FAILED` com a
  mensagem de resposta inesperada.
- **FR-031**: As mensagens do agente DEVEM ser constantes com texto exato, cada uma definida em
  um único lugar:

  | Situação | Estado da Task | Mensagem exata |
  |----------|----------------|----------------|
  | Reserva concluída | `TASK_STATE_COMPLETED` | `Reserva <reserva> confirmada na <sala>.` |
  | Pausa | `TASK_STATE_INPUT_REQUIRED` | `alternativas: <ids separados por ", ">` |
  | Recusa concluída | `TASK_STATE_CANCELED` | `Reserva recusada: nenhuma sala foi reservada.` |
  | Pedido fora do formato | `TASK_STATE_FAILED` | `Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>` |
  | Erro de execução da tool | `TASK_STATE_FAILED` | o texto da tool, sem alteração |
  | Servidor MCP inalcançável ou sem resposta no prazo | `TASK_STATE_FAILED` | `Servidor MCP indisponivel` |
  | Erro de JSON-RPC do servidor MCP | `TASK_STATE_FAILED` | `Erro do servidor MCP: <code>` |
  | `reservar_sala` ausente ou incompatível no `tools/list` | `TASK_STATE_FAILED` | `Ferramenta reservar_sala indisponivel no servidor MCP` |
  | Qualquer outra resposta fora do contrato | `TASK_STATE_FAILED` | `Resposta inesperada do servidor MCP` |

  Nas duas primeiras linhas e na do erro de JSON-RPC, as partes entre `<` e `>` são substituídas
  pelos valores; na linha do pedido fora do formato, `<id>`, `<iso8601>` e `<nome>` são texto
  literal. A resposta à pausa fora do formato não tem mensagem própria: repete a da pausa
  (FR-034).

**A ponte: pausa, retomada e recusa**

- **FR-032**: Um `tools/call` com `resultType` igual a `input_required` DEVE pôr a Task em
  `TASK_STATE_INPUT_REQUIRED` com a mensagem exata `alternativas: <ids>`, com os ids na ordem do
  `enum` de `sala` no `requestedSchema` (ou o valor do `const`, quando houver uma só
  alternativa), separados por vírgula e espaço, sem prefixo nem saudação. O agente DEVE receber
  esse `input_required` cru: nada responde à elicitation sem passar pelo cliente A2A. (V27, V28,
  W03, W08)
- **FR-033**: Ao pausar, o agente DEVE guardar na Task, e só nela, a pendência: o requestState
  como recebido, a chave do `inputRequests`, as alternativas e os argumentos do `tools/call`
  original. A pendência NÃO DEVE ser aberta, interpretada, reconstruída nem exposta. (V33)
- **FR-034**: Uma resposta à pausa que não gera retry, ou seja, uma escolha cujo valor não está
  entre as alternativas da pendência ou um texto fora do formato da FR-017, DEVE manter a Task em
  `TASK_STATE_INPUT_REQUIRED`, com uma nova mensagem do agente cujo texto é idêntico, byte a
  byte, ao da pausa, sem emitir nenhum request MCP. A pendência não muda. (V29)
- **FR-035**: Uma escolha válida DEVE gerar o retry: o mesmo `tools/call`, com o mesmo `name` e
  os mesmos `arguments` do request original, um id de JSON-RPC novo, `inputResponses` com uma
  única entrada, de chave igual à recebida e valor
  `{"action": "accept", "content": {"sala": "<escolha>"}}`, e o requestState idêntico ao
  recebido, além do `_meta` completo. O resultado do retry é traduzido pelas FR-027 a FR-030.
  (V30, V33, W04, W10)
- **FR-036**: `escolha=recusar` DEVE gerar o mesmo retry com o valor `{"action": "decline"}`,
  sem `content`. Se o servidor responder `complete`, sem erro e com `reservado` igual a `false`,
  a Task DEVE terminar em `TASK_STATE_CANCELED` com a mensagem de recusa e sem artifact. Outros
  resultados seguem as FR-028 a FR-030. (V32, W11)
- **FR-037**: Se o retry voltar com outro `input_required`, a Task DEVE pausar de novo pela
  FR-032, e a nova pendência substitui a anterior. Quando a Task chega a um estado terminal, a
  pendência DEVE ser descartada.
- **FR-038**: O requestState e a chave do `inputRequests` NÃO DEVEM aparecer no card, no
  artifact, nas mensagens de status ou do histórico, nas respostas de erro nem em log do agente.
  A mensagem da elicitation também não é repassada: o cliente vê só a linha de alternativas.
  (V34)
- **FR-039**: O agente NÃO DEVE calcular conflito, política nem alternativas, nem guardar
  reservas. A linha de alternativas reproduz o que o servidor mandou, sem acrescentar, remover ou
  reordenar.

**Trace**

- **FR-040**: Cada `SendMessage` que traz um header `traceparent` válido pelo W3C Trace Context
  DEVE definir o trace-id usado nos requests MCP que ele dispara, e esse trace-id, com as flags
  do header, passa a ser o guardado na Task. Um `SendMessage` sem header, ou com header
  inválido, usa o trace-id guardado na Task. Uma Task aberta sem header válido DEVE gerar um
  trace-id novo, aleatório, com flags `01`, e guardá-lo. (M, F5)
- **FR-041**: O `traceparent` do `_meta` de cada request MCP DEVE ter a forma
  `00-<trace-id>-<span-id>-<flags>`, com o trace-id da FR-040 e um span-id novo e aleatório em
  cada request, diferente do span-id recebido no header.

**Determinismo e documentação**

- **FR-042**: O agente NÃO DEVE depender de provedor de LLM. O mesmo pedido sobre o mesmo estado
  do servidor DEVE produzir o mesmo estado de Task e o mesmo texto de mensagem, exceto os ids
  gerados e o trace. (V36)
- **FR-043**: O README DEVE explicar como subir o agente e qual variável aponta o servidor MCP,
  indicar o ponto em que o `input_required` vira `TASK_STATE_INPUT_REQUIRED` e o ponto em que o
  requestState volta ao servidor, dizer onde fica o estado das Tasks e trazer a saída completa
  da última execução do validador.

### Key Entities

- **Agent Card**: identidade pública e fixa do agente (W07): nome, provedor, versão, interface
  JSON-RPC com URL e versão de protocolo, capabilities, modos e a skill `reservar-sala`.
- **Task**: unidade de trabalho do A2A. Para o cliente, tem `id`, `contextId`, status (estado e,
  fora de `TASK_STATE_SUBMITTED` e `TASK_STATE_WORKING`, mensagem), histórico e artifacts. Por
  dentro, guarda também o pedido interpretado, a tool descoberta, a versão da política, o trace
  (trace-id e flags) e, quando pausada, a pendência. Vive só em memória.
- **Pedido**: texto no formato fixo com `sala`, `inicio`, `fim` e `responsavel`. O agente só o
  separa em campos, sem validar o conteúdo.
- **Resposta à pausa**: texto `escolha=<id>` ou `escolha=recusar`, enviado com o `taskId` da
  Task pausada.
- **Pendência**: o que a Task pausada precisa para o retry: requestState opaco, chave do
  `inputRequests`, alternativas na ordem recebida e argumentos do `tools/call` original. É
  isolada por Task e nunca exposta.
- **Artifact `reserva`**: produto da Task concluída: o JSON com `reserva`, `sala`, `inicio`,
  `fim`, `responsavel` e `politica`.
- **Contexto de trace**: trace-id e flags guardados na Task, de onde sai o `traceparent` de cada
  request MCP, com span-id novo em cada um.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Com os dois processos recém-iniciados, as verificações 21 a 36 do validador passam
  todas (16 de 16), e a execução completa termina com 36 de 36 e código de saída 0.
- **SC-002**: O card servido pelo agente é igual ao W07 em 100% dos campos.
- **SC-003**: Com os dois processos recém-iniciados, depois de enviar W02, W03 e W04 direto ao
  servidor MCP (o retry com o requestState e a chave reais), os corpos de W08, W09 e W10
  enviados ao agente produzem respostas iguais às do contrato campo a campo, com
  `alternativas: sala-mirante` e a reserva `res-0005`. As únicas diferenças permitidas são os ids
  gerados pelo agente (`task-`, `ctx-`, `msg-`, `art-`).
- **SC-004**: Em uma execução completa do validador, 100% das Tasks que chegam ao servidor MCP
  mostram no stderr dele um `tools/list` antes do seu primeiro `tools/call`, e nenhum request do
  agente é rejeitado por `_meta` incompleto, capability ausente ou header divergente.
- **SC-005**: 100% dos requests MCP de uma Task aberta com `traceparent` levam o trace-id desse
  header, e 100% dos span-ids emitidos são distintos entre si. O trace-id que o validador imprime
  é encontrado no stderr do servidor MCP.
- **SC-006**: Em 100% das reservas que passam pela pausa, o id do retry é diferente do id do
  request inicial, e nenhum id de JSON-RPC se repete entre os requests MCP de uma mesma Task.
- **SC-007**: O requestState aparece em 0 respostas do agente ao longo de uma execução completa
  do validador e dos passos 3 e 7 a 10 do "Fluxo do avaliador", incluindo card, `SendMessage`,
  `GetTask` e erros.
- **SC-008**: O mesmo pedido em conflito, repetido sobre o mesmo estado, produz em 100% das
  repetições a mesma linha de alternativas.
- **SC-009**: Duas ou mais Tasks pausadas ao mesmo tempo concluem, cada uma, com a sua própria
  reserva, sem troca de requestState, em 100% das execuções.
- **SC-010**: 100% dos `SendMessage` dirigidos a Tasks em estado terminal são recusados com
  erro, sem nenhum request MCP e sem mudança na Task.
- **SC-011**: Seguindo só o README, um cliente com `curl` completa os passos 3 e 7 a 10 do
  "Fluxo do avaliador" com os resultados esperados: card conferido, pausa com
  `sala-fusca, sala-mirante`, conclusão em `sala-mirante`, recusa em `TASK_STATE_CANCELED` e
  `Sala inexistente: sala-inexistente` em `TASK_STATE_FAILED`.
- **SC-012**: Com o servidor MCP local, cada `SendMessage` responde em menos de 5 segundos. Com o
  servidor MCP desligado, a Task chega a `TASK_STATE_FAILED` antes dos 30 segundos de timeout do
  validador.

## Assumptions

- O código do agente vive em `agente/`, como processo independente. O servidor MCP é o da
  feature `001-servidor-mcp`, já entregue, e não muda nesta feature.
- Só a versão de protocolo MCP `2026-07-28` e a A2A `1.0` são exercitadas. Um request A2A sem o
  header de versão do A2A é atendido como `1.0`, porque o validador não envia esse header.
- O servidor MCP responde cada request com um único corpo JSON, e não com fluxo de eventos, como
  fixa a feature `001-servidor-mcp`. O `tools/list` cabe em uma página só.
- O formato do resultado da tool que o agente lê é o de W02, W04 e W11 (`resultType`,
  `isError`, `content` com um bloco de texto e `structuredContent`). Os textos de erro da tool
  chegam sem prefixo do SDK, mas o agente repassa o texto que vier, com ou sem prefixo.
- O `contextId` enviado pelo cliente não é usado: toda Task nova recebe um `contextId` próprio.
  Refinamento de Task, `referenceTaskIds`, continuidade entre Tasks e `historyLength` estão fora
  de escopo. `configuration` e `metadata` do `SendMessage` são ignorados.
- Só o pedido fora do formato termina a Task em `TASK_STATE_FAILED`. Na resposta à pausa, um
  texto que não seja `escolha=<valor>` recebe o tratamento que o enunciado dá à escolha fora do
  `enum`: a Task continua pausada e repete as alternativas. Assim a Task pausada só sai de
  `TASK_STATE_INPUT_REQUIRED` por uma escolha válida ou pela recusa, e um erro de digitação do
  cliente não descarta uma pendência ainda válida.
- Na continuação, o trace-id do header, quando vier, substitui o guardado na Task. Assim uma
  segunda continuação sem header usa o último trace-id recebido.
- As mensagens do agente seguem o estilo das mensagens do servidor MCP, sem acento.
- O agente pode registrar a própria atividade no stderr, mas o que se exige de log é o do
  servidor MCP. O log do agente nunca traz o requestState.
- Fora de escopo: autenticação e `securitySchemes`, streaming, SSE e push notification,
  `CancelTask` e listagem de Tasks, card estendido e assinatura do card, persistência das Tasks
  em disco, spans de OpenTelemetry e interface gráfica.
