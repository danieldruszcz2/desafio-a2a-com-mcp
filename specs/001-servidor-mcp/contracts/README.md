# Contratos do servidor MCP

## Contrato de wire: `exemplos/wire/` (referência, não duplicado)

O contrato exato de request e response está nos exemplos do repositório. Eles são imutáveis
(princípio V) e não são copiados aqui.

| Exemplo | Fixa |
|---------|------|
| `exemplos/wire/01-tools-list.json` | o `tools/list`: as três tools, cada `inputSchema` e `outputSchema`, `cacheScope`, `ttlMs` e o `_meta.serverInfo` |
| `exemplos/wire/02-tools-call-livre.json` | a reserva livre: `structuredContent`, o bloco de texto (JSON com `indent=2`), `isError: false` e `resultType: complete` |
| `exemplos/wire/03-tools-call-conflito-input-required.json` | a pausa: `inputRequests` com uma entrada `elicitation/create` em mode `form`, a mensagem, o `requestedSchema` plano e o `requestState` |
| `exemplos/wire/04-tools-call-retry.json` | o retry com `accept`: id novo, mesmos argumentos, `inputResponses` e `requestState` ecoados, e a reserva na sala escolhida |
| `exemplos/wire/05-resources-read-politica.json` | o `resources/read` de `politica://uso` |
| `exemplos/wire/06-erro-32021-sem-elicitation.json` | o `-32021` com HTTP 400 e `data.requiredCapabilities` |
| `exemplos/wire/11-tools-call-retry-recusa.json` | o retry com `decline`: `reservado: false` e `motivo: "recusado"` |

Variações permitidas em relação aos exemplos (FR-005 e SC-002):

- os ids;
- o valor do `requestState`, que é cifrado e com nonce aleatório;
- a chave do `inputRequests`. Aqui ela é `servidor_mcp.servidor:escolha_de_sala`, e nos exemplos
  `__main__:escolha_de_sala`;
- o trecho da mensagem do `-32021` que cita essa chave.

O que a FR-036 registra no stderr está no `plan.md` e é conferido no `quickstart.md`.

## O que está aqui (e não está nos exemplos)

- [tools.md](tools.md): o contrato de cada tool e do resource. Cobre os modelos que geram os
  schemas do W01, a semântica dos campos, o `requestedSchema` com uma alternativa e as respostas de
  cada caso, inclusive os de erro, que não têm exemplo.
- [mensagens.md](mensagens.md): a tabela de textos exatos, de negócio, da pausa e do boot, e os
  textos produzidos pelo SDK, para referência.
