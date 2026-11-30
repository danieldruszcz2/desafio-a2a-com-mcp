# Erros JSON-RPC do endpoint `/a2a`

O `/a2a` aceita só `POST`. Os outros métodos HTTP recebem 405 do Starlette, e os caminhos
desconhecidos recebem 404 (research A6). Todo `POST` recebe **HTTP 200** e um corpo JSON-RPC 2.0, com
sucesso ou erro (research A5). Nenhum erro cria, altera ou consulta Task além do que a tabela diz, e
nenhum emite request MCP.

## Forma do erro

```json
{"jsonrpc": "2.0", "id": <id do request ou null>, "error": {"code": <int>, "message": "<texto>", "data": [<ErrorInfo>]}}
```

- `id`: o do request, quando ele chegou a ser lido e é uma string ou um inteiro. Nos outros casos,
  `null`.
- `message`: a constante de [mensagens.md](mensagens.md).
- `data`: só nos três erros do A2A, com um único objeto (A2A §3.3.2 e §9.5):

  ```json
  {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "<REASON>", "domain": "a2a-protocol.org"}
  ```

  Os erros padrão do JSON-RPC vão sem `data`.

## Ordem de conferência e códigos

A conferência para no primeiro item que falhar.

| # | Conferência | Código | `message` | `reason` | Efeito |
|---|-------------|--------|-----------|----------|--------|
| 1 | o corpo é JSON | `-32700` | `JSON_INVALIDO` | — | nenhum; `id` `null` |
| 2 | o corpo é um objeto com `"jsonrpc": "2.0"`, `method` `str` e `id` `str` ou `int` (não `bool`, não `null`). Lote (array) e notificação (sem `id`) caem aqui | `-32600` | `REQUEST_INVALIDO` | — | nenhum |
| 3 | o header `A2A-Version`, se presente e não vazio, tem `Major.Minor` igual a `1.0` (`1.0` ou `1.0.x`) | `-32009` | `VERSAO_NAO_SUPORTADA` | `VERSION_NOT_SUPPORTED` | nenhum. Um header ausente ou vazio vale `1.0` (desvio da §3.6.2, research A5) |
| 4 | `method` é `SendMessage` ou `GetTask` | `-32601` | `METODO_DESCONHECIDO` | — | nenhum |
| 5 | `params` é um objeto | `-32602` | `MENSAGEM_INVALIDA` (SendMessage) ou `ID_INVALIDO` (GetTask) | — | nenhum |

### `SendMessage`

| # | Conferência | Código | `message` | `reason` | Efeito |
|---|-------------|--------|-----------|----------|--------|
| 6 | `params.message` é um objeto; `messageId` é `str` não vazio; `role` é `ROLE_USER`; `parts` é uma lista de objetos; `taskId` e `contextId`, se presentes, são `str` | `-32602` | `MENSAGEM_INVALIDA` | — | nenhuma Task criada (FR-007) |
| 7 | sem `taskId`: cria a Task | — | — | — | segue o data-model; responde quando a Task chega a `TASK_STATE_INPUT_REQUIRED` ou a um terminal (FR-014) |
| 8 | com `taskId`: a Task existe | `-32001` | `TASK_NAO_ENCONTRADA` | `TASK_NOT_FOUND` | nenhuma Task criada (FR-009) |
| 9 | `contextId`, se presente, é igual ao da Task | `-32602` | `CONTEXTO_DIVERGENTE` | — | a Task não muda (A2A §3.4.3) |
| 10 | a Task não está em estado terminal | `-32004` | `TASK_TERMINAL` | `UNSUPPORTED_OPERATION` | a Task não muda (FR-009 e V31) |
| 11 | a Task não está em `TASK_STATE_SUBMITTED` nem em `TASK_STATE_WORKING` | `-32004` | `TASK_EM_PROCESSAMENTO` | `UNSUPPORTED_OPERATION` | a Task não muda e nenhum segundo retry é disparado (research A7) |
| 12 | a Task está em `TASK_STATE_INPUT_REQUIRED`: confere a resposta à pausa | — | — | — | a resposta fora do formato ou fora do `enum` repete a pausa; a válida gera o retry (data-model) |

Os itens 8 a 12 rodam sem `await` entre eles e a mudança de estado. Assim, duas continuações
simultâneas nunca passam as duas pelo item 11 (research A7).

### `GetTask`

| # | Conferência | Código | `message` | `reason` | Efeito |
|---|-------------|--------|-----------|----------|--------|
| 6 | `params.id` é `str` | `-32602` | `ID_INVALIDO` | — | nenhum |
| 7 | a Task existe | `-32001` | `TASK_NAO_ENCONTRADA` | `TASK_NOT_FOUND` | nenhum (FR-010) |
| 8 | devolve `result.task` com o estado corrente, inclusive `TASK_STATE_WORKING` sem `message` | — | — | — | nenhum; `historyLength` é ignorado |

## Fora da conferência

- O `Content-Type` do request não é conferido: o corpo é lido como JSON de qualquer forma. O validador
  envia `application/json`.
- `configuration` e `metadata` do `SendMessage` são ignorados, e o `SendMessage` sempre espera a Task
  chegar a um estado interrompido ou terminal (Assumptions da spec e A2A §3.2.2).
- Parts que não sejam de texto (`raw`, `url`, `data`) não são erro JSON-RPC: a mensagem fica sem part
  de texto e vale como fora do formato (FR-018).
- O `id` do request é devolvido sem alteração na resposta, de sucesso ou de erro.

## Exemplos

Task desconhecida, no `GetTask` com `"id": "task-000000000000"`:

```json
{"jsonrpc": "2.0", "id": "a1b2c3", "error": {"code": -32001, "message": "Task nao encontrada", "data": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "TASK_NOT_FOUND", "domain": "a2a-protocol.org"}]}}
```

`SendMessage` para a Task já concluída do W10 (V31):

```json
{"jsonrpc": "2.0", "id": "d4e5f6", "error": {"code": -32004, "message": "Task em estado terminal nao aceita novas mensagens", "data": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "UNSUPPORTED_OPERATION", "domain": "a2a-protocol.org"}]}}
```
