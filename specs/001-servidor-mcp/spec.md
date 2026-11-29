# Feature Specification: Servidor MCP da central de salas

**Feature Branch**: sem branch dedicada (trabalho em `main`); diretório `specs/001-servidor-mcp`

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description:

> Nome curto da feature: servidor-mcp. Especifique o servidor MCP da central de salas, com código
> em servidor-mcp/. Fontes, em ordem de autoridade: (1) exemplos/wire/01 a 06 e 11, o contrato
> exato; (2) validador/validar.py, verificações 1 a 20, o aceite; (3) no enunciado do desafio (README original do starter, commit
> `263f17e`), as seções
> "Regras de negócio e semântica de erros", "Requisitos" itens 1 e 2, "Contratos" e os critérios
> de aceite "Servidor MCP" e "MRTR". Organize em user stories por capacidade: listar salas,
> consultar disponibilidade, reservar no caminho livre, reservar com conflito via MRTR e
> rejeições de protocolo. Os requisitos devem ser testáveis, e os critérios de aceite
> rastreáveis às verificações do validador. A spec descreve o quê e o porquê; SDK e estrutura
> de código ficam para o plan. Decisões já tomadas: ordem de validação; janela em -03:00;
> sobreposição semiaberta; regra das alternativas; ids res-NNNN; semântica da recusa;
> argumentos divergentes no retry; escolha e disponibilidade no retry (falha fica para o
> clarify); requestState válido por 10 minutos; identidade central-de-salas 1.0.0; reservas em
> memória, requestState sobrevivendo a restart.

**Notação de rastreio**: `V07` é a verificação 7 de `validador/validar.py`; `W03` é o exemplo
`exemplos/wire/03-*.json`; `M` é uma verificação manual do item 8 da Verificação de
Conformidade da constituição.

**Dados iniciais usados nos cenários** (de `dados/`): salas `sala-aquario` (4), `sala-porao`
(6), `sala-garagem` (12), `sala-fusca` (12) e `sala-mirante` (20), com capacidade entre
parênteses; reservas `res-0001` (sala-garagem, 2026-11-03 14:00–15:00, Marty) e `res-0002`
(sala-fusca, 2026-11-03 16:00–17:00, Jennifer); política na versão `2026-11-01`. Todos os
horários dos cenários são do dia 2026-11-03 em -03:00.

## Clarifications

### Session 2026-11-28

- Q: Como a janela de uso se aplica aos extremos do intervalo? → A: Cada extremo, convertido
  para -03:00, fica entre 08:00 e 20:00, inclusive (`inicio` e `fim`, cada um, >= 08:00 e
  <= 20:00). Assim 22:00–00:00 viola a janela.
- Q: A spec fixa o conteúdo do requestState? → A: Não. O requisito é de resultado: o
  requestState, junto com os argumentos que ele valida, basta para concluir o pedido sem
  memória no servidor, e sobrevive a restart. A escolha do retry é válida se pertencer às
  alternativas do pedido original, seladas no estado ou recalculadas no momento do retry. O
  plan decide conforme o que o SDK oferece.
- Q: O caminho livre e o conflito sem alternativa dispensam a capability de elicitation? → A:
  Esse é o comportamento desejado, condicionado ao momento em que o SDK verifica a capability.
  Se o SDK exigir a capability antes de saber se vai perguntar, a limitação é documentada no
  README (princípio X), sem contorno. O validador não cobre esses casos.
- Q: Qual a resposta para data-hora inválida ou sem fuso? → A: `isError` com a mensagem exata
  `Data invalida: inicio e fim devem estar em ISO 8601 com fuso`. O fuso `Z` é aceito e
  convertido.
- Q: O que acontece quando a sala escolhida não está mais livre no retry? → A: `isError` com a
  mensagem exata `Sala escolhida indisponivel no intervalo`, sem nova pausa.
- Q: O que acontece quando a resposta do retry não traz uma escolha válida? → A: Escolha fora
  das alternativas, `content` sem `sala` ou chave diferente produzem a resposta que o SDK gerar
  ao validar a resposta contra o `requestedSchema` (`isError` com o texto do SDK quando a sala
  não foi oferecida ou o `content` não traz `sala`; nova pausa, com as mesmas alternativas,
  quando `inputResponses` não traz a chave emitida), sem tratamento próprio. O plan confirma o
  comportamento.
- Q: Como se mede o tamanho de `REQUEST_STATE_SECRET`? → A: O valor é hexadecimal. O servidor
  o decodifica e exige pelo menos 32 bytes decodificados. Um valor que não seja hex válido
  também falha no boot.
- Q: Quem pede o conflito em `sala-fusca` que precede o W11 no SC-002? → A: Jennifer, para que
  os argumentos batam com os do W11.
- Q: O que mais entra na linha de log de cada request? → A: O nome da tool ou a URI, quando
  houver, e uma marca de retry quando o request traz requestState, sem registrar o valor dele.
- Q: No retry, se a sala escolhida foi oferecida na pausa mas já está ocupada, qual resposta o
  servidor dá? → A: Sempre `isError` com `Sala escolhida indisponivel no intervalo` (FR-032),
  e nunca a resposta do SDK da FR-033. O plan garante que a escolha seja validada contra as
  alternativas oferecidas na pausa. Se o SDK não permitir, a limitação é documentada (princípio
  X).
- Q: No retry, e se o conflito que causou a pausa não existir mais (por exemplo, depois de um
  restart que perdeu a reserva em memória)? → A: O servidor honra a escolha e reserva a sala
  escolhida, se estiver livre. Se ela estiver ocupada, vale a FR-032. A sala pedida
  originalmente não é reservada no lugar dela.

## User Scenarios & Testing *(mandatory)*

Os clientes do servidor são programas que falam MCP: o agente da central de salas (feature
seguinte), o validador e ferramentas de inspeção. Todas as histórias são obrigatórias para o
aceite. A prioridade indica a ordem de construção, e cada história pode ser testada sozinha
contra um servidor recém-iniciado.

### User Story 1 - Descobrir o servidor e listar as salas (Priority: P1)

Um cliente MCP descobre o que o servidor oferece e obtém o catálogo de salas e a política de
uso. Cada request traz no `_meta` tudo o que o servidor precisa, e nada depende de um request
anterior.

**Why this priority**: sem descoberta e catálogo nenhum cliente sabe o que chamar. Também é o
menor corte que já exercita transporte, `_meta` obrigatório, resultado estruturado e log.

**Independent Test**: com o servidor recém-iniciado, enviar `tools/list`, `tools/call` de
`listar_salas` e `resources/read` de `politica://uso`, e comparar as respostas com W01 e W05.

**Acceptance Scenarios**:

1. **Given** o servidor recém-iniciado, **When** o cliente envia `tools/list` com `_meta`
   completo, **Then** o resultado lista exatamente `listar_salas`, `consultar_disponibilidade`
   e `reservar_sala`, cada uma com `inputSchema` do tipo objeto e com o `outputSchema` do W01,
   e o `_meta` do resultado identifica o servidor como `central-de-salas` `1.0.0`. (V01, V02,
   W01)
2. **Given** o servidor recém-iniciado, **When** o cliente chama `listar_salas` sem
   argumentos, **Then** o `structuredContent` traz as cinco salas de `dados/salas.json`, na
   ordem do arquivo, com `id`, `nome`, `capacidade` e `recursos`, e o bloco de texto traz o
   mesmo JSON serializado. (V03)
3. **Given** o servidor recém-iniciado, **When** o cliente lê `politica://uso`, **Then** o
   resultado traz um único conteúdo com `uri` `politica://uso`, `mimeType` `text/markdown` e o
   texto exato de `dados/politica-de-uso.md`, incluindo `versao: 2026-11-01`. (V07, W05)
4. **Given** qualquer um dos requests acima com `traceparent` no `_meta`, **When** o servidor
   o recebe, **Then** o stderr ganha uma linha com o método, o id e o traceparent daquele
   request. (M)

---

### User Story 2 - Consultar a disponibilidade de uma sala (Priority: P2)

Um cliente pergunta se uma sala está livre em um intervalo e, se não estiver, quais reservas
conflitam. A consulta aplica as mesmas validações de sala e de política que a reserva e
devolve os mesmos erros, sem criar nada.

**Why this priority**: concentra as regras puras de domínio (janela, duração, intervalo,
sobreposição) e as mensagens exatas de erro, sem o peso de criar reserva nem de pausar.

**Independent Test**: com os dados iniciais, consultar intervalos livres, ocupados e
inválidos e conferir `livre`, `conflitos` e as mensagens de erro.

**Acceptance Scenarios**:

1. **Given** os dados iniciais, **When** o cliente consulta `sala-garagem` das 14:00 às 15:00,
   **Then** o resultado traz `livre` igual a `false` e `conflitos` com `res-0001` (`inicio`,
   `fim` e `responsavel` Marty).
2. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` das 09:00 às
   10:00, **Then** o resultado traz `livre` igual a `true` e `conflitos` vazio.
3. **Given** os dados iniciais, **When** o cliente consulta `sala-garagem` das 15:00 às 16:00,
   intervalo encostado em `res-0001`, **Then** a sala está livre.
4. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` das 07:00 às
   08:00, **Then** o resultado tem `isError` igual a `true` com a mensagem
   `Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00`. (V10)
5. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` das 09:00 às
   12:00, **Then** o resultado tem `isError` igual a `true` com a mensagem
   `Duracao acima do limite: a politica permite no maximo 2 horas`. (V11)
6. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` das 10:00 às
   09:00, **Then** o resultado tem `isError` igual a `true` com a mensagem
   `Intervalo invalido: fim deve ser posterior a inicio`. (V12)
7. **Given** os dados iniciais, **When** o cliente consulta `sala-delorean`, **Then** o
   resultado tem `isError` igual a `true` com a mensagem `Sala inexistente: sala-delorean`.
8. **Given** uma reserva criada antes no mesmo processo, **When** o cliente consulta um
   intervalo que a sobrepõe, **Then** essa reserva aparece em `conflitos`.
9. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` com `inicio`
   `2026-11-03T09:00:00`, sem fuso, **Then** o resultado tem `isError` igual a `true` com a
   mensagem `Data invalida: inicio e fim devem estar em ISO 8601 com fuso`.
10. **Given** os dados iniciais, **When** o cliente consulta `sala-aquario` das 22:00 às 00:00
    do dia seguinte, **Then** o resultado tem `isError` igual a `true` com a mensagem de janela.

---

### User Story 3 - Reservar uma sala em intervalo livre (Priority: P3)

Um cliente pede uma reserva em um intervalo livre e dentro da política. O servidor cria a
reserva na hora e devolve o resultado completo, já com a versão da política aplicada.

**Why this priority**: é o caminho principal de valor e a base que o MRTR estende. Depende
das validações da história 2.

**Independent Test**: em um servidor recém-iniciado, reenviar o W02 e comparar a resposta,
e depois consultar o mesmo intervalo para ver a reserva criada.

**Acceptance Scenarios**:

1. **Given** o servidor recém-iniciado, **When** o cliente reserva `sala-aquario` das 09:00
   às 10:00 para Doc, **Then** o resultado é `complete`, sem erro, com `structuredContent`
   igual a `reserva` `res-0003`, `reservado` `true`, `sala`, `inicio`, `fim`, `responsavel`
   Doc, `politica` `2026-11-01` e `motivo` `null`, e o bloco de texto traz o mesmo JSON. (W02)
2. **Given** a reserva do cenário 1, **When** o cliente consulta `sala-aquario` das 09:30 às
   10:30, **Then** a consulta mostra `res-0003` em conflito.
3. **Given** a reserva do cenário 1, **When** o cliente cria outra reserva livre, **Then** ela
   recebe `res-0004`.
4. **Given** os dados iniciais, **When** o cliente reserva `sala-delorean`, **Then** o
   resultado tem `isError` igual a `true` com a mensagem `Sala inexistente: sala-delorean`.
   (V09)
5. **Given** os dados iniciais, **When** o cliente reserva fora da janela, acima de duas horas
   ou com intervalo invertido, **Then** recebe os mesmos erros da história 2 e nada é criado.
6. **Given** um cliente que declara `clientCapabilities` vazio, **When** ele reserva em
   intervalo livre, **Then** a reserva é criada normalmente, porque o servidor não precisou
   perguntar nada. Esse é o comportamento desejado, condicionado ao momento em que o SDK
   verifica a capability (ver FR-026). O validador não cobre este cenário.

---

### User Story 4 - Reservar com conflito via MRTR (Priority: P4)

Quando o intervalo pedido está ocupado, o servidor não falha nem fica esperando. Ele termina
a resposta pedindo ao cliente uma escolha entre salas alternativas e devolve, junto, um
requestState protegido por integridade. O cliente volta depois com um request novo, com
outro id, trazendo a resposta e o requestState sem alteração. O servidor conclui o pedido só
com o requestState e os argumentos que ele valida, sem memória da pausa.

**Why this priority**: é o centro do desafio. O servidor não tem sessão, e a pausa precisa
viajar inteira no requestState.

**Independent Test**: reenviar W03 e W04 em sequência, com o requestState real obtido no W03,
e depois repetir com recusa (W11) e com o servidor reiniciado entre a pausa e o retry.

**Acceptance Scenarios**:

1. **Given** `res-0001`, **When** um cliente que declara elicitation em form mode reserva
   `sala-garagem` das 14:00 às 15:00 para Marty, **Then** o resultado tem `resultType` igual a
   `input_required`, um `inputRequests` com uma única entrada do tipo `elicitation/create` em
   mode `form`, com a mensagem
   `A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa.` e o
   `requestedSchema` plano com `sala` restrita a `["sala-fusca", "sala-mirante"]`, nessa ordem,
   e um `requestState` não vazio. Nada é reservado. (V13, V14, W03)
2. **Given** a pausa do cenário 1, **When** o cliente faz o retry com id novo, a mesma chave
   em `inputResponses`, `action` `accept` com `sala` `sala-fusca` e o requestState sem
   alteração, **Then** o resultado é `complete`, sem erro, com a reserva em `sala-fusca` das
   14:00 às 15:00 para Marty. (W04)
3. **Given** `res-0002`, **When** o cliente reserva `sala-fusca` das 16:00 às 17:00, recebe a
   pausa e faz o retry escolhendo `sala-garagem`, **Then** a reserva é concluída em
   `sala-garagem` com o intervalo e o responsável do pedido original. (V16)
4. **Given** uma pausa para `sala-garagem` das 09:00 às 10:00 pedida por Doc, **When** o retry
   reenvia argumentos divergentes (`sala-mirante`, 13:00–14:00, Biff), **Then** ou o servidor
   rejeita o retry, ou conclui com os valores do pedido original (09:00–10:00, Doc). Nunca
   surge reserva com os valores divergentes. (V18)
5. **Given** a pausa do cenário 1, **When** o retry traz `action` `decline` ou `cancel`,
   **Then** o resultado é `complete`, sem erro, com `reservado` `false`, `motivo`
   `recusado` e os demais campos `null`, e nada é reservado. (V19, W11)
6. **Given** `sala-mirante` reservada das 11:00 às 12:00, **When** o cliente pede a mesma sala
   no mesmo intervalo, **Then** não há elicitation e o resultado tem `isError` igual a `true`
   com a mensagem `Sem alternativas disponiveis no intervalo`, porque nenhuma sala tem
   capacidade igual ou maior que 20. (V20)
7. **Given** uma pausa emitida e ainda dentro da validade, **When** o servidor é reiniciado com
   a mesma chave e o cliente envia o retry, **Then** a reserva é concluída. (M)
8. **Given** uma reserva que passou pela pausa, **When** se observa o stderr do servidor,
   **Then** aparecem dois `tools/call` com ids diferentes, o da pausa e o do retry. (M)
9. **Given** duas pausas para `sala-garagem` das 14:00 às 15:00, ambas oferecendo `sala-fusca`
   e `sala-mirante`, **When** o primeiro retry escolhe `sala-fusca` e conclui, e o segundo
   também escolhe `sala-fusca`, **Then** o segundo recebe `isError` igual a `true` com a
   mensagem `Sala escolhida indisponivel no intervalo`, sem nova pausa e sem reservar nada.

---

### User Story 5 - Rejeitar requests fora do protocolo (Priority: P5)

O servidor recusa, com o erro de protocolo certo, os requests que não pode atender com
segurança: `_meta` incompleto, tool ou resource inexistente, cliente que não pode receber a
pergunta e requestState inválido.

**Why this priority**: são as garantias que impedem sessão implícita e adulteração do estado.
Cada rejeição é independente e testável isoladamente.

**Independent Test**: enviar cada request inválido abaixo a um servidor recém-iniciado e
conferir código JSON-RPC e status HTTP, e confirmar que nada foi reservado.

**Acceptance Scenarios**:

1. **Given** qualquer request sem `io.modelcontextprotocol/protocolVersion` no `_meta`,
   **When** chega ao servidor, **Then** a resposta é erro `-32602` com HTTP 400. (V04)
2. **Given** qualquer request sem `io.modelcontextprotocol/clientCapabilities` no `_meta`,
   **When** chega ao servidor, **Then** a resposta é erro `-32602` com HTTP 400. (V05)
3. **Given** um request válido já atendido, **When** o mesmo cliente envia outro request sem
   os campos obrigatórios do `_meta`, **Then** ele também é rejeitado, porque nada é herdado
   do request anterior.
4. **Given** uma chamada a `voar_delorean`, **When** chega ao servidor, **Then** ela é
   recusada, por erro `-32602` ou por resultado com `isError` igual a `true`. (V06)
5. **Given** um `resources/read` de `politica://inexistente`, **When** chega ao servidor,
   **Then** a resposta é erro `-32602`, nunca um `contents` vazio. (V08)
6. **Given** `res-0001`, **When** um cliente que declarou `clientCapabilities` vazio reserva
   `sala-garagem` das 14:00 às 15:00, **Then** a resposta é erro `-32021` com HTTP 400 e
   `data.requiredCapabilities` igual a `{"elicitation": {"form": {}}}`, e nada é reservado.
   (V15, W06)
7. **Given** o requestState de uma pausa, **When** o retry traz esse requestState com qualquer
   caractere alterado, **Then** a resposta é erro `-32602` e nada é reservado. (V17)
8. **Given** o requestState de uma pausa emitida há mais de 10 minutos, **When** o retry o
   apresenta, **Then** a resposta é erro `-32602` e nada é reservado.

---

### Edge Cases

- Intervalos encostados (um termina às 15:00, outro começa às 15:00) não conflitam.
- `inicio` exatamente às 08:00, `fim` exatamente às 20:00 e duração de exatamente 2 horas são
  aceitos.
- Horários enviados com outro fuso (por exemplo `Z`) são convertidos para -03:00 antes da
  checagem de janela. Conflito e duração comparam instantes, não texto.
- Um intervalo que atravessa a meia-noite sempre viola a janela ou a duração. Se um extremo
  fica depois das 20:00 ou antes das 08:00, viola a janela (22:00–00:00 é um exemplo). Se os
  dois extremos ficam na janela em dias diferentes, a duração passa de 12 horas.
- Data-hora sem fuso, só a data, ou texto que não seja ISO 8601 é data inválida. Qualquer fuso
  explícito, inclusive `Z`, é aceito e convertido para -03:00.
- Datas no passado são aceitas. Nenhuma regra depende da data de hoje.
- Quando um request viola mais de uma regra, só a primeira na ordem de validação é
  reportada. Por exemplo, sala inexistente com intervalo invertido devolve
  `Sala inexistente: <id>`.
- Mais de três salas candidatas: só as três primeiras na ordem definida são oferecidas.
- Uma única alternativa: o schema da elicitation restringe `sala` a esse único valor.
- Reservas criadas durante a execução contam para conflitos e para o cálculo de alternativas.
- Conflito sem alternativa vindo de cliente sem elicitation: o comportamento desejado é o erro
  de execução `Sem alternativas disponiveis no intervalo`, não `-32021`, porque não há pergunta
  a fazer. Isso depende do momento em que o SDK verifica a capability (ver FR-026), e o
  validador não cobre este caso.
- Restart: as reservas criadas se perdem e voltam os dados iniciais. Um requestState emitido
  antes do restart continua válido até expirar, e a checagem de disponibilidade no retry usa
  o estado do processo novo.
- Conflito que sumiu antes do retry (por exemplo, a reserva que ocupava a sala pedida se
  perdeu no restart): vale a escolha do cliente. O servidor reserva a sala escolhida se ela
  estiver livre, ou responde conforme a FR-032. A sala pedida originalmente não é reservada no
  lugar dela (FR-031).
- O mesmo requestState reapresentado depois de já ter concluído uma reserva: o servidor não
  mantém registro de estados usados, porque isso seria guardar a pausa em memória. A checagem
  de disponibilidade no retry impede reservar duas vezes a mesma sala no mesmo intervalo (ver
  FR-032).
- Alterar um único caractere do requestState, inclusive o último, é detectado. Não existem
  duas grafias aceitas para o mesmo estado.

## Requirements *(mandatory)*

### Functional Requirements

**Transporte e protocolo**

- **FR-001**: O servidor DEVE atender MCP em Streamable HTTP, em um endpoint único no caminho
  `/mcp` da porta 7301. Porta e caminho PODEM ser trocados por variável de ambiente, desde que
  esses sejam os padrões.
- **FR-002**: Cada resposta DEVE ser um único corpo JSON (`application/json`), e não um fluxo
  de eventos, mesmo quando o cliente aceita os dois formatos.
- **FR-003**: Todo request DEVE trazer no `_meta` os campos
  `io.modelcontextprotocol/protocolVersion` e `io.modelcontextprotocol/clientCapabilities`.
  Faltando qualquer um, a resposta DEVE ser erro `-32602` com HTTP 400. Versão e capabilities
  DEVEM ser lidas apenas do request corrente, nunca inferidas de request anterior nem de
  conexão. (V04, V05)
- **FR-004**: O servidor DEVE se identificar como `central-de-salas`, versão `1.0.0`, no
  `serverInfo` do `_meta` de cada resultado, e DEVE declarar as capabilities de tools e de
  resources.
- **FR-005**: Os resultados DEVEM seguir a forma de W01 a W06 e W11: `resultType` igual a
  `complete` em todo resultado que não seja a pausa, mais os campos e a estrutura mostrados
  nos exemplos. Podem variar apenas os ids, o valor do requestState, a chave do
  `inputRequests` (atribuída pelo servidor, podendo variar conforme o módulo do resolver) e as
  mensagens de erro que citam essa chave, como a do `-32021`.

**Domínio e dados**

- **FR-006**: Na inicialização, o servidor DEVE carregar em memória as salas de
  `dados/salas.json`, as reservas de `dados/reservas.json` e a política de
  `dados/politica-de-uso.md`. Nenhum arquivo de `dados/` é escrito.
- **FR-007**: Reservas criadas DEVEM ficar visíveis para todas as consultas e reservas
  seguintes do mesmo processo, e NÃO sobrevivem a um restart.
- **FR-008**: A versão da política é o valor declarado na primeira linha do arquivo
  (`versao: 2026-11-01`) e DEVE constar no campo `politica` de toda reserva concluída.
- **FR-009**: Os ids de reserva DEVEM ser sequenciais no formato `res-NNNN`, com quatro
  dígitos, a partir do maior id carregado. Sobre os dados iniciais, a primeira reserva criada é
  `res-0003`.

**Validação de pedidos (`consultar_disponibilidade` e `reservar_sala`)**

- **FR-010**: As duas tools DEVEM validar nesta ordem: (1) a sala existe; (2) `inicio` e `fim`
  são datas válidas; (3) `fim` é posterior a `inicio`; (4) a janela; (5) a duração. Em
  `reservar_sala`, o passo (6) é o conflito. A primeira regra violada determina a resposta, e
  as seguintes não são avaliadas.
- **FR-011**: Janela: cada extremo do intervalo, convertido para -03:00, DEVE estar entre 08:00
  e 20:00, inclusive. Ou seja, `inicio` e `fim`, cada um, são maiores ou iguais a 08:00 e
  menores ou iguais a 20:00.
- **FR-012**: Duração: `fim` menos `inicio` DEVE ser no máximo 2 horas.
- **FR-013**: Sobreposição: duas reservas da mesma sala conflitam se, e somente se,
  `a.inicio < b.fim` e `b.inicio < a.fim`.
- **FR-014**: As violações de negócio DEVEM ser devolvidas como resultado `complete` com
  `isError` igual a `true` e a mensagem exata no bloco de texto. Cada mensagem é uma constante
  definida em um único lugar. Um prefixo acrescentado pelo SDK é tolerado pelo
  aceite, mas o texto da mensagem não muda.

  | Situação | Mensagem exata |
  |----------|----------------|
  | Sala não existe | `Sala inexistente: <id informado>` |
  | `inicio` ou `fim` não é data-hora ISO 8601 com fuso | `Data invalida: inicio e fim devem estar em ISO 8601 com fuso` |
  | `inicio` ou `fim` fora da janela | `Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00` |
  | Duração acima de 2 horas | `Duracao acima do limite: a politica permite no maximo 2 horas` |
  | `fim` menor ou igual a `inicio` | `Intervalo invalido: fim deve ser posterior a inicio` |
  | Conflito sem nenhuma alternativa | `Sem alternativas disponiveis no intervalo` |
  | Sala escolhida no retry não está mais livre | `Sala escolhida indisponivel no intervalo` |

  (V09, V10, V11, V12, V20)
- **FR-015**: Quando `inicio` ou `fim` não for uma data-hora ISO 8601 válida com fuso, a tool
  DEVE devolver `isError` igual a `true` com a mensagem
  `Data invalida: inicio e fim devem estar em ISO 8601 com fuso`. Data-hora sem fuso é
  inválida. O fuso `Z` é aceito e convertido para -03:00, assim como qualquer outro fuso
  explícito.

**Tools**

- **FR-016**: `tools/list` DEVE expor exatamente três tools, com estes nomes e descrições, e com
  `inputSchema` do tipo objeto e `outputSchema` com os mesmos campos, tipos e obrigatoriedade
  do W01. (V01, V02)

  | Tool | Parâmetros obrigatórios | Descrição |
  |------|-------------------------|-----------|
  | `listar_salas` | nenhum | `Lista todas as salas com capacidade e recursos.` |
  | `consultar_disponibilidade` | `sala`, `inicio`, `fim` | `Diz se uma sala esta livre no intervalo, e quais reservas conflitam.` |
  | `reservar_sala` | `sala`, `inicio`, `fim`, `responsavel` | `Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar.` |

- **FR-017**: Todo resultado de tool sem erro DEVE trazer `structuredContent` conforme o
  `outputSchema` declarado e um bloco de texto com o mesmo JSON serializado. (V03)
- **FR-018**: `listar_salas` DEVE devolver `salas` com todas as salas carregadas, na ordem do
  arquivo, cada uma com `id`, `nome`, `capacidade` e `recursos`.
- **FR-019**: `consultar_disponibilidade` DEVE devolver `sala`, `livre` e `conflitos`, sendo
  `conflitos` a lista das reservas que sobrepõem o intervalo (`id`, `inicio`, `fim`,
  `responsavel`), ordenada por `inicio` e depois por `id`. `livre` é `true` se, e somente se,
  `conflitos` estiver vazia. A consulta nunca cria nem altera reservas.
- **FR-020**: `reservar_sala` em intervalo livre e válido DEVE criar a reserva e devolver
  `reserva`, `reservado` igual a `true`, `sala`, `inicio`, `fim`, `responsavel`, `politica` e
  `motivo` igual a `null`. (W02)

**Resource**

- **FR-021**: O servidor DEVE expor o resource `politica://uso`, com `mimeType`
  `text/markdown` e o texto exato de `dados/politica-de-uso.md`. (V07, W05)
- **FR-022**: `resources/read` de qualquer outra URI DEVE devolver erro `-32602`, nunca um
  `contents` vazio. (V08)

**MRTR na reserva com conflito**

- **FR-023**: Alternativas DEVEM ser as salas livres no intervalo pedido, com capacidade maior
  ou igual à da sala pedida, exceto a própria sala pedida, ordenadas por capacidade crescente e
  depois por id em ordem alfabética, no máximo três. Só o servidor calcula alternativas.
- **FR-024**: Quando o intervalo conflita e há ao menos uma alternativa, `reservar_sala` DEVE
  responder `resultType` igual a `input_required`, com um `inputRequests` de uma única
  entrada, cuja chave o servidor escolhe, e um `requestState` não vazio, sem reservar nada. A
  entrada é um `elicitation/create` em mode `form`, com a mensagem
  `A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa.` e um
  `requestedSchema` plano com uma única propriedade obrigatória `sala`, do tipo string,
  restrita às alternativas na ordem da FR-023. (V13, V14, W03)
- **FR-025**: Quando o intervalo conflita e não há alternativa, a reserva DEVE falhar com a
  mensagem `Sem alternativas disponiveis no intervalo`, sem elicitation e sem requestState.
  (V20)
- **FR-026**: Quando o servidor precisaria perguntar (conflito com alternativa) e o
  `clientCapabilities` do request não declara elicitation em form mode, a resposta DEVE ser
  erro `-32021`, com HTTP 400 e `data.requiredCapabilities` igual a
  `{"elicitation": {"form": {}}}`, sem reservar nada. (V15, W06) O comportamento desejado é
  que o caminho livre, os erros de execução e o conflito sem alternativa não exijam essa
  capability. Isso depende do momento em que o SDK a verifica: se ele exigir a capability
  antes de saber se vai perguntar, a limitação é documentada no README com evidência
  (princípio X), sem contorno. O validador não cobre esses casos.
- **FR-027**: O requestState, junto com os argumentos que ele valida, DEVE bastar para concluir
  o pedido sem memória no servidor, e DEVE continuar válido depois de um restart com a mesma
  chave. Ele é protegido por integridade com a chave da FR-034 e expira 10 minutos após a
  emissão. O conteúdo pode ser legível, e a spec não fixa o que ele carrega: o plan decide
  conforme o que o SDK oferece.
- **FR-028**: Entre o `input_required` e o retry, o servidor NÃO DEVE guardar em memória nada
  sobre a pausa, nem manter request aberto ou iniciar request para o cliente. O retry DEVE ser
  concluído apenas com o requestState e os argumentos que ele valida, e um retry válido DEVE
  funcionar depois de um restart do servidor com a mesma chave. (M)
- **FR-029**: No retry, `inputResponses` e `requestState` chegam dentro de `params`. Depois da
  checagem do `_meta` (FR-003), o servidor DEVE verificar integridade e expiração do
  requestState antes de olhar a resposta ou os argumentos, inclusive em uma recusa. Se a
  verificação falhar, a resposta DEVE ser erro `-32602`, sem reservar nada. Qualquer alteração
  no texto do requestState, mesmo de um único caractere, DEVE ser rejeitada. (V17)
- **FR-030**: Argumentos do retry que divergem do pedido original NÃO DEVEM tomar efeito: o
  servidor rejeita o estado ou usa os valores do pedido original. A escolha entre os dois
  caminhos fica para o plan. (V18)
- **FR-031**: Com `action` igual a `accept`, uma `sala` que pertence às alternativas do pedido
  original e essa sala livre no momento do retry, o servidor DEVE criar a reserva na sala
  escolhida, com `inicio`, `fim` e `responsavel` do pedido original, e devolver o mesmo formato
  da FR-020. A pertinência é verificada contra as alternativas oferecidas na pausa. O plan
  decide, conforme o que o SDK oferece, se elas ficam seladas no requestState ou são
  reconstituídas no retry, desde que uma sala oferecida e depois ocupada chegue à FR-032 e não
  à FR-033. A escolha vale mesmo que o conflito original não exista mais no retry: o servidor
  nunca reserva a sala pedida originalmente no lugar da escolhida. (V16, W04)
- **FR-032**: Quando a sala escolhida foi oferecida na pausa mas não está mais livre no
  momento do retry, o servidor DEVE devolver `isError` igual a `true` com a mensagem exata
  `Sala escolhida indisponivel no intervalo`, sem nova pausa e sem reservar nada. Esta regra
  prevalece sobre a FR-033. Se o SDK impedir que esse caso chegue até ela, a limitação é
  documentada no README com evidência (princípio X).
- **FR-033**: Quando o retry não traz uma escolha válida (`sala` que não foi oferecida na
  pausa, `content` sem `sala` ou `inputResponses` sem a chave emitida), a resposta DEVE ser a
  que o SDK produzir ao validar a resposta contra o `requestedSchema` (`isError` com o texto do
  SDK quando a sala não foi oferecida ou o `content` não traz `sala`; nova pausa, com as mesmas
  alternativas, quando `inputResponses` não traz a chave emitida), sem tratamento próprio e sem
  reservar nada. O plan confirma o comportamento.
- **FR-034**: A chave de integridade DEVE vir da variável de ambiente `REQUEST_STATE_SECRET`,
  em hexadecimal. O servidor decodifica o valor e exige pelo menos 32 bytes decodificados (64
  caracteres hex). Se a variável faltar, não for hex válido ou tiver menos de 32 bytes
  decodificados, o servidor DEVE falhar no boot, com mensagem clara no stderr, antes de aceitar
  conexões. Nenhum segredo fica no código nem no repositório.
- **FR-035**: Com `action` igual a `decline` ou `cancel`, o resultado DEVE ser `complete`, com
  `isError` ausente ou `false`, `reservado` igual a `false`, `motivo` igual a `recusado` e os
  demais campos `null`, sem reservar nada. (V19, W11)

**Observabilidade, determinismo e documentação**

- **FR-036**: Cada request MCP recebido, inclusive os rejeitados, DEVE gerar no stderr uma
  linha com o método, o id de JSON-RPC, o nome da tool (em `tools/call`) ou a URI (em
  `resources/read`) quando houver, o valor do `traceparent` do `_meta` (ou a indicação de que
  ele não veio) e uma marca de retry quando o request traz requestState. O valor do
  requestState nunca é registrado. Não há OpenTelemetry. (M)
- **FR-037**: O servidor NÃO DEVE depender de provedor de LLM. Os mesmos dados e a mesma
  sequência de requests DEVEM produzir os mesmos resultados, exceto o valor do requestState.
- **FR-038**: O README DEVE explicar como subir o servidor, como gerar e exportar
  `REQUEST_STATE_SECRET` (nunca o valor usado), como o requestState é protegido e por quanto
  tempo vale.

### Key Entities

- **Sala**: espaço reservável. Tem `id`, `nome`, `capacidade` e `recursos`. Fixa durante a
  execução.
- **Reserva**: ocupação de uma sala em um intervalo semiaberto. Tem `id` (`res-NNNN`), `sala`,
  `inicio`, `fim` e `responsavel`. As iniciais vêm de `dados/`, e as criadas vivem só em
  memória.
- **Política de uso**: documento versionado (`2026-11-01`) com as regras de janela, duração e
  sobreposição. É servido como resource e tem a versão citada nas reservas.
- **Alternativa**: sala candidata calculada pelo servidor para um pedido em conflito.
- **Pedido selado (requestState)**: estado protegido por integridade e com expiração que,
  junto com os argumentos que valida, basta para concluir o pedido sem memória no servidor. O
  conteúdo é decisão do plan. É opaco para o cliente, que só o guarda e ecoa.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Contra um servidor recém-iniciado, as verificações 1 a 20 do validador passam
  todas (20 de 20).
- **SC-002**: Reenviados em ordem a um servidor recém-iniciado (W01, W02, W03, W04, W05, e um
  conflito em `sala-fusca` das 16:00 às 17:00 pedido por Jennifer, seguido de W11), os exemplos
  produzem respostas iguais às do contrato campo a campo. As diferenças permitidas são o valor
  do requestState, que vem de uma pausa real, e a chave do `inputRequests`, atribuída pelo
  servidor e podendo variar conforme o módulo do resolver. Nos retries, essa chave é a que o
  servidor emitiu. W06 coincide em código, status HTTP e `data`, e a mensagem pode diferir
  onde cita a chave.
- **SC-003**: 100% dos retries válidos concluem a reserva quando o servidor é reiniciado entre
  a pausa e o retry, dentro dos 10 minutos de validade.
- **SC-004**: 100% das alterações de um único caractere em um requestState são rejeitadas com
  `-32602`, em qualquer posição testada, inclusive a última.
- **SC-005**: Um retry apresentado depois dos 10 minutos de validade é rejeitado, e o mesmo
  retry antes disso é aceito.
- **SC-006**: 100% dos requests recebidos aparecem no stderr com método, id e traceparent, e o
  trace-id impresso pelo validador pode ser encontrado no stderr.
- **SC-007**: O mesmo pedido em conflito, repetido sobre o mesmo estado, oferece em 100% das
  repetições a mesma lista de alternativas na mesma ordem.
- **SC-008**: Subir o servidor sem `REQUEST_STATE_SECRET`, com valor que não seja hex válido
  ou com menos de 32 bytes decodificados falha em 100% das tentativas antes de aceitar
  conexões.

## Assumptions

- O código do servidor vive em `servidor-mcp/`, como processo independente. O agente e o lado
  A2A são de outra feature e estão fora de escopo aqui.
- Só a versão de protocolo `2026-07-28` é exercitada pelo contrato e pelo aceite.
- O fuso -03:00 é fixo, sem horário de verão.
- `inicio` e `fim` são devolvidos como recebidos no pedido. Conflito e duração comparam
  instantes, e a janela compara a hora local em -03:00.
- `REQUEST_STATE_SECRET` é lido como hexadecimal, e o mínimo de 32 bytes vale para o valor
  decodificado. O README orienta gerar 32 bytes aleatórios em hexadecimal (64 caracteres).
- Não há registro de requestStates já usados. A proteção contra reserva dupla vem da checagem
  de disponibilidade no retry.
- O espelhamento de headers (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`) e a recusa com
  `-32020` quando não batem com o corpo são comportamento do transporte e não são exigência
  específica desta feature.
- O status HTTP dos demais erros de protocolo (tool inexistente, resource inexistente,
  requestState inválido) segue o SDK, porque o contrato só fixa o HTTP 400 de
  `_meta` incompleto e de `-32021`.
- Fora de escopo: autenticação, streaming e SSE, prompts, subscriptions, progress, persistência
  em disco, concorrência de escrita e spans de OpenTelemetry.
