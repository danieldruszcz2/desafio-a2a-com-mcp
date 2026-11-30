# Contratos do agente A2A

## Contrato de wire: `exemplos/wire/` (referência, não duplicado)

O contrato exato de request e response está nos exemplos do repositório. Eles são imutáveis
(princípio V), e este diretório não os copia.

### O que o agente expõe (A2A v1.0, JSON-RPC 2.0 sobre HTTP)

| Exemplo | Fixa |
|---------|------|
| `exemplos/wire/07-a2a-agent-card.json` | o Agent Card em `GET /.well-known/agent-card.json`: identidade, `supportedInterfaces` (URL `http://127.0.0.1:7300/a2a`, `protocolBinding` `JSONRPC`, `protocolVersion` `1.0`), `capabilities`, modos e a skill `reservar-sala` |
| `exemplos/wire/08-a2a-send-message.json` | o `SendMessage` sem `taskId`. O `params.message` traz `messageId`, `role` `ROLE_USER` e `parts` com `text`. A resposta é `result.task`, com `id`, `contextId`, `status` (com `state` e `message`), `history` e `artifacts` vazio, em `TASK_STATE_INPUT_REQUIRED` |
| `exemplos/wire/09-a2a-get-task-input-required.json` | o `GetTask` com `params.id` e a mesma Task pausada |
| `exemplos/wire/10-a2a-send-message-continuacao.json` | a continuação com `taskId`: a mensagem do usuário entra no histórico como chegou, e a Task termina com o artifact `reserva` |

### O que o agente consome (MCP 2026-07-28, como cliente)

| Exemplo | O que fixa para o agente |
|---------|--------------------|
| `exemplos/wire/01-tools-list.json` | o `tools/list` e o `_meta` completo de todo request: `protocolVersion`, `clientInfo` (`agente-central-de-salas`, `1.0.0`), `clientCapabilities` igual a `{"elicitation": {"form": {}}}` e `traceparent` |
| `exemplos/wire/02-tools-call-livre.json` | o `tools/call` de `reservar_sala` com os quatro argumentos e o resultado completo, com `structuredContent` |
| `exemplos/wire/03-tools-call-conflito-input-required.json` | o `input_required` que o agente recebe cru: `inputRequests` com uma entrada e o `requestState` |
| `exemplos/wire/04-tools-call-retry.json` | o retry: id novo, os mesmos `arguments`, `inputResponses` com a chave recebida e `accept`, e o `requestState` ecoado |
| `exemplos/wire/05-resources-read-politica.json` | o `resources/read` de `politica://uso`, com a versão na primeira linha do texto |
| `exemplos/wire/06-erro-32021-sem-elicitation.json` | o erro que o agente evita ao declarar a capability |
| `exemplos/wire/11-tools-call-retry-recusa.json` | o retry com `decline` e sem `content`, e o resultado com `reservado: false` |

### Variações permitidas em relação aos exemplos

- Os ids gerados pelo agente: `task-`, `ctx-`, `msg-` e `art-`, cada um seguido de 12 hex minúsculos
  (FR-008 e SC-003).
- Os ids de JSON-RPC dos requests MCP. Eles saem de um contador do processo, nunca se repetem no
  processo e são sempre diferentes no par pausa e retry (research A4).
- O `traceparent` de cada request MCP, com o trace-id da Task e um span-id novo (FR-041).
- O valor do `requestState` e a chave do `inputRequests`, que vêm do servidor da feature 001. A chave
  é `servidor_mcp.servidor:escolha_de_sala`, e não `__main__:escolha_de_sala`.
- O que depende do estado do servidor, como a linha de alternativas e os ids de reserva. Com os dois
  processos recém-iniciados e a sequência do SC-003, esses valores saem iguais aos do W08 ao W10.

Quem escreve os headers MCP (`Content-Type`, `Accept`, `MCP-Protocol-Version`, `Mcp-Method` e
`Mcp-Name`) e as chaves reservadas do `_meta` é o SDK, não o agente (research A2). O cenário Q2 do
[quickstart](../quickstart.md) confere os dois no stderr do servidor.

## O que está aqui (e não está nos exemplos)

- [mensagens.md](mensagens.md): os textos exatos do agente, de status da Task, de erro JSON-RPC e de
  boot.
- [erros-jsonrpc.md](erros-jsonrpc.md): os erros do endpoint `/a2a`, com a ordem em que são conferidos,
  o código, o `data` e o efeito sobre a Task. Nenhum exemplo de wire cobre um erro A2A.
- [pedido.md](pedido.md): a gramática do texto do pedido e da resposta à pausa, com exemplos aceitos e
  recusados.
