# Tabela de mensagens

## Definidas pelo servidor (`servidor_mcp/mensagens.py`)

Cada texto é uma constante única, e nenhum outro módulo repete o literal (princípio VI).

### Erros de negócio (`isError: true`, texto exato no bloco)

| Constante | Texto exato | Quando |
|-----------|-------------|--------|
| `SALA_INEXISTENTE` | `Sala inexistente: {}` (formatado com o id recebido) | passo 1 da FR-010 |
| `DATA_INVALIDA` | `Data invalida: inicio e fim devem estar em ISO 8601 com fuso` | passo 2 |
| `INTERVALO_INVALIDO` | `Intervalo invalido: fim deve ser posterior a inicio` | passo 3 |
| `FORA_DA_JANELA` | `Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00` | passo 4 |
| `DURACAO_ACIMA` | `Duracao acima do limite: a politica permite no maximo 2 horas` | passo 5 |
| `SEM_ALTERNATIVAS` | `Sem alternativas disponiveis no intervalo` | conflito sem candidata (FR-025) |
| `SALA_INDISPONIVEL` | `Sala escolhida indisponivel no intervalo` | retry com sala ofertada e ocupada (FR-032) |

### Textos de contrato

| Constante | Texto exato | Onde aparece |
|-----------|-------------|--------------|
| `MENSAGEM_PERGUNTA` | `A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa.` | `params.message` da elicitation (W03) |
| `DESCRICAO_ESCOLHA` | `Sala alternativa escolhida` | `requestedSchema.properties.sala.description` (W03) |
| `MOTIVO_RECUSADO` | `recusado` | `structuredContent.motivo` na recusa (W11) |
| `DESC_LISTAR` | `Lista todas as salas com capacidade e recursos.` | descrição da tool (W01) |
| `DESC_CONSULTAR` | `Diz se uma sala esta livre no intervalo, e quais reservas conflitam.` | idem |
| `DESC_RESERVAR` | `Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar.` | idem |
| `ESTADO_INVALIDO` | `Invalid or expired requestState` | `-32602` do middleware quando o texto interno do estado não tem o formato esperado. É o mesmo texto do SDK, para que o cliente veja uma resposta única |

### Boot (stderr, saída com código 1, antes de aceitar conexões)

| Constante | Texto exato | Quando |
|-----------|-------------|--------|
| `SEGREDO_AUSENTE` | `REQUEST_STATE_SECRET ausente: gere 32 bytes aleatorios em hexadecimal (64 caracteres) e exporte a variavel` | variável não definida ou vazia |
| `SEGREDO_NAO_HEX` | `REQUEST_STATE_SECRET invalido: o valor precisa ser hexadecimal` | `bytes.fromhex` falha |
| `SEGREDO_CURTO` | `REQUEST_STATE_SECRET curto: sao exigidos pelo menos 32 bytes (64 caracteres hex), vieram {}` (formatado com o número de bytes) | menos de 32 bytes decodificados |
| `PORTA_INVALIDA` | `MCP_PORT invalida: use um numero entre 1 e 65535` | `MCP_PORT` não é um inteiro nesse intervalo |

As mensagens de boot nunca incluem o valor do segredo.

## Produzidas pelo SDK (referência; não são constantes do servidor)

Textos observados no `mcp==2.3.0` (`research.md`, R4, R5, R8 e R10). Servem para os testes manuais
e para o README. O código não os replica, exceto `ESTADO_INVALIDO`, explicado acima.

| Situação | Código / HTTP | Texto |
|----------|---------------|-------|
| `_meta` sem uma das chaves obrigatórias | `-32602` / 400 | `params._meta is missing the required envelope key(s): <chave>` |
| header `MCP-Protocol-Version`, `Mcp-Method` ou `Mcp-Name` diverge do corpo | `-32020` / 400 | `<header> header does not match …` |
| cliente sem elicitation de form quando o servidor vai perguntar | `-32021` / 400 | `Client did not declare the form elicitation capability required by resolver 'servidor_mcp.servidor:escolha_de_sala'` |
| requestState adulterado, expirado, de outra chave ou com argumentos divergentes | `-32602` / 400 | `Invalid or expired requestState`, `data: {"reason": "invalid_request_state"}` |
| resource inexistente | `-32602` / 400 | `Unknown resource: <uri>`, `data: {"uri": …}` |
| tool inexistente | `isError` / 200 | `Unknown tool: <nome>` |
| retry com `content` fora do schema ou sem `sala` | `isError` / 200 | `Error executing tool reservar_sala: Resolver 'servidor_mcp.servidor:escolha_de_sala' received an accepted elicitation whose content does not match the requested schema` |
| argumentos que não batem com o `inputSchema` (tipo errado, campo faltando) | `isError` / 200 | `Error executing tool <tool>: <erro de validação do pydantic>`. É o esperado pelo código (`tools/base.py:151-156`), mas o spike não exercitou este caso |
