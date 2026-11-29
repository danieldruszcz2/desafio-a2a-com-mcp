# Contrato das tools e do resource

O JSON Schema literal de cada tool está em `exemplos/wire/01-tools-list.json`, em
`result.tools[i]`. Este documento fixa de onde ele sai (os modelos e as assinaturas, que o SDK
converte em schema) e o que cada tool responde em cada caso. Sobre o gerador:

- o `inputSchema` sai da assinatura da função. O SDK nomeia o título `<tool>Arguments` e omite os
  parâmetros preenchidos por `Resolve`;
- o `outputSchema` sai do modelo de retorno;
- para as três tools, a igualdade com o W01 foi verificada no spike (`research.md`, R9).

Mensagens citadas por nome (`SALA_INEXISTENTE` etc.) estão em [mensagens.md](mensagens.md).
Qualquer resultado com `isError: true` vem como `resultType: complete`, sem `structuredContent`, e
com um único bloco de texto que contém exatamente a mensagem.

## `listar_salas`

- **Descrição**: `DESC_LISTAR`.
- **Entrada**: nenhum parâmetro. O schema é igual a `tools[0].inputSchema`
  (`{"type":"object","properties":{},"title":"listar_salasArguments"}`).
- **Saída**: `ListaDeSalas`, igual a `tools[0].outputSchema`.

| Caso | Resultado |
|------|-----------|
| sempre | `salas` com as 5 salas na ordem de `dados/salas.json`, e o texto igual ao JSON do `structuredContent` (V03) |

## `consultar_disponibilidade`

- **Descrição**: `DESC_CONSULTAR`.
- **Entrada**: `sala: str`, `inicio: str`, `fim: str`, todos obrigatórios. O schema é igual a
  `tools[1].inputSchema`.
  - `inicio` e `fim` são ISO 8601 com fuso. `Z` é aceito e convertido, e um texto sem fuso é
    inválido.
- **Saída**: `Disponibilidade`, igual a `tools[1].outputSchema`.

Os casos são avaliados na ordem da FR-010, passos 1 a 5:

| # | Caso | Resultado |
|---|------|-----------|
| 1 | sala não existe | `isError`, `SALA_INEXISTENTE.format(sala)` |
| 2 | `inicio` ou `fim` não é data-hora com fuso | `isError`, `DATA_INVALIDA` |
| 3 | `fim <= inicio` | `isError`, `INTERVALO_INVALIDO` |
| 4 | algum extremo fora de 08:00–20:00 em -03:00 | `isError`, `FORA_DA_JANELA` |
| 5 | duração acima de 2 h | `isError`, `DURACAO_ACIMA` |
| — | válido | `{sala, livre, conflitos}`. `conflitos` lista as reservas que se sobrepõem (`id`, `inicio`, `fim`, `responsavel`, com os textos como foram gravados), ordenadas por início e depois por id. `livre` é `conflitos == []`. Nada é criado |

## `reservar_sala`

- **Descrição**: `DESC_RESERVAR`.
- **Entrada**: `sala: str`, `inicio: str`, `fim: str`, `responsavel: str`, todos obrigatórios. O
  schema é igual a `tools[2].inputSchema`.
  - O parâmetro `decisao: Annotated[ElicitationResult[Any], Resolve(escolha_de_sala)]` é omitido do
    schema pelo SDK.
- **Saída**: `ReservaOut`, igual a `tools[2].outputSchema` (todos os campos opcionais com default).

### Primeira rodada (sem `requestState`)

| # | Caso | Resultado |
|---|------|-----------|
| 1–5 | as mesmas violações de `consultar_disponibilidade` | `isError` com a mesma mensagem. Nada é criado |
| 6a | livre | reserva criada na sala pedida, no formato do W02: `reserva`, `reservado: true`, `sala`, `inicio`, `fim`, `responsavel`, `politica: "2026-11-01"`, `motivo: null` |
| 6b | conflito sem alternativa | `isError`, `SEM_ALTERNATIVAS`. Sem elicitation, sem requestState e sem exigir capability |
| 6c | conflito com alternativas e cliente com `elicitation.form` (ou `elicitation: {}`) | `resultType: input_required`, no formato do W03 |
| 6d | conflito com alternativas e cliente sem elicitation de form | erro JSON-RPC `-32021`, HTTP 400, com `data` `{"requiredCapabilities": {"elicitation": {"form": {}}}}`, no formato do W06 |

O `requestedSchema` do caso 6c é sempre plano, sem `title` no topo:

```json
{"type": "object", "required": ["sala"],
 "properties": {"sala": {"type": "string", "title": "Sala",
                         "description": "Sala alternativa escolhida",
                         "enum": ["<alternativa 1>", "...até 3"]}}}
```

As alternativas seguem a ordem da FR-023. **Com uma única alternativa, o campo continua `enum`, com
um item, e não `const`** (`research.md`, R1).

### Retry (com `requestState` e `inputResponses`)

A chave de `inputResponses` é a que veio na pausa. Os argumentos precisam ser idênticos aos da pausa.

| Caso | Resultado |
|------|-----------|
| requestState adulterado (qualquer caractere), expirado (mais de 600 s), de outra chave, de outra tool ou com argumentos divergentes | erro JSON-RPC `-32602`, `"Invalid or expired requestState"`, HTTP 400. Nada é criado |
| `inputResponses` sem a chave emitida | `input_required` de novo, com as mesmas alternativas da pausa |
| `accept` com `sala` fora das alternativas da pausa, ou `content` sem `sala` | `isError` com o texto do SDK (ver [mensagens.md](mensagens.md)). Nada é criado |
| `decline` ou `cancel` | `complete`, `isError: false`, `reservado: false`, `motivo: "recusado"` e os demais campos `null`, no formato do W11 |
| `accept` com sala oferecida que agora está ocupada (inclusive pelo mesmo requestState já usado) | `isError`, `SALA_INDISPONIVEL`. Sem nova pausa. Nada é criado |
| `accept` com sala oferecida e livre | reserva criada **na sala escolhida**, com `inicio`, `fim` e `responsavel` do pedido, no formato do W04. Vale mesmo se o conflito original não existir mais (por exemplo, depois de um restart) |

## Resource `politica://uso`

- **Leitura**: `resources/read` com `uri: "politica://uso"`. O resultado é igual a
  `exemplos/wire/05-resources-read-politica.json`, com um único conteúdo de `mimeType`
  `text/markdown` e o texto de `dados/politica-de-uso.md` com quebras `\n`.
- **Qualquer outra URI**: erro JSON-RPC `-32602`, `"Unknown resource: <uri>"`, `data.uri`, HTTP 400.

## Tool inexistente

`tools/call` com um nome desconhecido devolve `complete` com `isError: true` e o texto
`Unknown tool: <nome>`, com HTTP 200. Esse é o comportamento do SDK, e a V06 aceita.
