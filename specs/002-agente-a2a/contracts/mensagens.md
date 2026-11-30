# Tabela de mensagens do agente

Todas são constantes de `agente/agente/mensagens.py`, cada uma definida em um único lugar
(princípio VI e FR-031). Nenhum outro módulo repete um desses literais. Seguem o estilo do servidor
MCP: sem acento e em texto simples. Nenhuma inclui o requestState, a chave do `inputRequests` ou a
mensagem da elicitation (FR-038).

## Status da Task (texto da única part da mensagem do agente)

| Constante | Texto exato | Estado da Task | Quando |
|-----------|-------------|----------------|--------|
| `RESERVA_CONFIRMADA` | `Reserva {reserva} confirmada na {sala}.` | `TASK_STATE_COMPLETED` | desfecho `Concluida`, com `reserva` e `sala` do `structuredContent` (FR-027) |
| `ALTERNATIVAS` | `alternativas: {}`, com os ids unidos por `", "` | `TASK_STATE_INPUT_REQUIRED` | a pausa, e a repetição dela (FR-032 e FR-034) |
| `RESERVA_RECUSADA` | `Reserva recusada: nenhuma sala foi reservada.` | `TASK_STATE_CANCELED` | desfecho `Recusada` (FR-036) |
| `PEDIDO_INVALIDO` | `Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>` | `TASK_STATE_FAILED` | pedido fora do formato, sem request MCP (FR-018). `<id>`, `<iso8601>` e `<nome>` são texto literal |
| `SERVIDOR_INDISPONIVEL` | `Servidor MCP indisponivel` | `TASK_STATE_FAILED` | timeout, conexão recusada ou conexão fechada (FR-026 e research A3) |
| `ERRO_SERVIDOR` | `Erro do servidor MCP: {}`, com o `code` do erro | `TASK_STATE_FAILED` | erro de JSON-RPC do servidor MCP. A mensagem e o `data` do erro não são repassados (FR-029) |
| `FERRAMENTA_INDISPONIVEL` | `Ferramenta reservar_sala indisponivel no servidor MCP` | `TASK_STATE_FAILED` | `reservar_sala` ausente do `tools/list`, ou com um campo obrigatório que o pedido não tem (FR-021) |
| `RESPOSTA_INESPERADA` | `Resposta inesperada do servidor MCP` | `TASK_STATE_FAILED` | qualquer outra resposta fora do contrato (FR-022 e FR-030; casos no data-model) |
| (sem constante) | o texto do bloco de `content` da tool, sem alteração | `TASK_STATE_FAILED` | `isError: true` (FR-028) |

Na prática, sobre os dados iniciais:

- `Reserva res-0003 confirmada na sala-porao.`
- `alternativas: sala-fusca, sala-mirante`
- `alternativas: sala-mirante`, quando sobra uma só, no `enum` de um item ou no `const`
- `Erro do servidor MCP: -32602`, por exemplo com o requestState expirado
- `Sala inexistente: sala-delorean`, o texto da tool

A resposta à pausa fora do formato não tem mensagem própria: ela repete `ALTERNATIVAS` com as mesmas
alternativas da pendência, byte a byte (FR-034).

## Erros JSON-RPC do endpoint `/a2a` (`error.message`)

Os códigos, a ordem e o `data` estão em [erros-jsonrpc.md](erros-jsonrpc.md).

| Constante | Texto exato | Código |
|-----------|-------------|--------|
| `JSON_INVALIDO` | `Corpo nao e JSON valido` | `-32700` |
| `REQUEST_INVALIDO` | `Request JSON-RPC 2.0 invalido` | `-32600` |
| `METODO_DESCONHECIDO` | `Metodo nao suportado: use SendMessage ou GetTask` | `-32601` |
| `MENSAGEM_INVALIDA` | `Parametros invalidos: message exige messageId, role ROLE_USER e parts` | `-32602` |
| `ID_INVALIDO` | `Parametros invalidos: GetTask exige id` | `-32602` |
| `CONTEXTO_DIVERGENTE` | `Parametros invalidos: contextId nao corresponde a Task` | `-32602` |
| `TASK_NAO_ENCONTRADA` | `Task nao encontrada` | `-32001` |
| `TASK_TERMINAL` | `Task em estado terminal nao aceita novas mensagens` | `-32004` |
| `TASK_EM_PROCESSAMENTO` | `Task em processamento: consulte o estado com GetTask` | `-32004` |
| `VERSAO_NAO_SUPORTADA` | `Versao do A2A nao suportada: este agente fala 1.0` | `-32009` |

## Boot e log (stderr do agente)

| Constante | Texto exato | Quando |
|-----------|-------------|--------|
| `OUVINDO` | `central-de-salas agente ouvindo em http://127.0.0.1:{} (servidor MCP em {})`, com a porta e a URL do MCP | depois de abrir os sockets |
| `URL_MCP_INVALIDA` | `MCP_URL invalida: use uma URL http:// ou https:// com host` | `MCP_URL` sem esquema `http` ou `https`, ou sem host; sai com código 1, antes de abrir a porta |
| `PORTA_INVALIDA` | `AGENTE_PORT invalida: use um numero entre 1 e 65535` | `AGENTE_PORT` que não é um inteiro de 1 a 65535; sai com código 1, antes de abrir a porta |
| `PORTA_OCUPADA` | `Nao foi possivel escutar em 127.0.0.1:{}: {}`, com a porta e o erro do sistema | o bind de `127.0.0.1` falha; sai com código 1 |
| `SEM_IPV6` | `Aviso: sem escuta em [::1]:{} ({}); clientes que usam localhost podem demorar`, com a porta e o erro do sistema | o bind de `::1` falha; o agente segue só com `127.0.0.1` (research A6) |

Com a porta padrão `7300`, os textos impressos são os mesmos de antes da variável `AGENTE_PORT`.
| `FALHA_INTERNA` | `Falha inesperada na Task {}: {}`, com o id da Task e o nome do tipo da exceção | uma exceção que não é do protocolo escapou da ponte; a Task termina com `RESPOSTA_INESPERADA` (data-model) |

As linhas de log nunca trazem o requestState, a chave do `inputRequests`, os argumentos do pedido nem
a mensagem de uma exceção, só o nome do tipo dela (FR-038).
