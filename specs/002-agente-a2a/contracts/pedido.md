# Formato do pedido e da resposta à pausa

O agente lê só o texto da mensagem A2A. Interpretar esse texto é tradução de protocolo, permitida pelo
princípio II. O agente separa os campos e não confere o conteúdo deles (FR-019): sala inexistente,
data inválida, janela, duração e sobreposição são decididas pelo servidor MCP.

## Texto da mensagem

1. A mensagem precisa ter **exatamente uma** part com o campo `text`. Sem nenhuma, ou com mais de uma,
   o texto conta como fora do formato (FR-018). Parts sem `text` (`raw`, `url`, `data`) não contam
   como part de texto.
2. O texto é usado com `str.strip()`: espaços, tabulações e quebras de linha das pontas são
   ignorados.
3. Depois disso, o texto é comparado com uma das gramáticas abaixo, por `re.fullmatch`.

## Pedido (mensagem sem `taskId`)

```text
reservar<SP>sala=<valor><SP>inicio=<valor><SP>fim=<valor><SP>responsavel=<nome>

<SP>    = um ou mais caracteres de espaço (U+0020)
<valor> = um ou mais caracteres que não sejam espaço em branco (\S+)
<nome>  = um ou mais caracteres quaisquer, exceto quebra de linha, até o fim do texto (.+)
```

Expressão: `reservar +sala=(\S+) +inicio=(\S+) +fim=(\S+) +responsavel=(.+)`

- A palavra `reservar` e as quatro chaves são minúsculas e vêm nessa ordem (FR-016).
- `responsavel` é o último campo, pode ter espaços e vai até o fim do texto.
- Os quatro valores vão como argumentos do `tools/call`, sem alteração e nessa ordem: `sala`, `inicio`,
  `fim` e `responsavel` (data-model).

| Texto | Resultado |
|-------|-----------|
| `reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Marty` | pedido |
| `  reservar   sala=sala-porao  inicio=2026-11-03T09:00:00-03:00 fim=2026-11-03T10:00:00-03:00 responsavel=Doc Brown  ` | pedido, com `responsavel` igual a `Doc Brown` |
| `reservar sala=sala-delorean inicio=amanha fim=depois responsavel=Doc` | pedido. O servidor responde `isError`, e a Task termina com o texto da tool |
| `reservar a garagem amanha cedo` | fora do formato |
| `Reservar sala=…` ou `reservar SALA=…` | fora do formato (caixa) |
| `reservar inicio=… sala=… fim=… responsavel=…` | fora do formato (ordem) |
| `reservar sala=sala-porao inicio=… fim=… responsavel=` | fora do formato (`responsavel` vazio) |
| `escolha=sala-fusca`, sem `taskId` | fora do formato (é um pedido novo) |

Um pedido fora do formato termina a Task nova em `TASK_STATE_FAILED` com `PEDIDO_INVALIDO`, sem
nenhum request MCP (FR-018).

## Resposta à pausa (mensagem com o `taskId` de uma Task em `TASK_STATE_INPUT_REQUIRED`)

```text
escolha=<valor>

<valor> = um ou mais caracteres que não sejam espaço em branco (\S+)
```

Expressão: `escolha=(\S+)`

- `escolha=recusar` é a recusa (FR-036).
- Qualquer outro valor é uma escolha de sala, comparada **exatamente** com as alternativas da
  pendência, com diferença de caixa e sem normalização (FR-034).

| Texto, com a pausa `alternativas: sala-fusca, sala-mirante` | Resultado |
|-------|-----------|
| `escolha=sala-fusca` | retry com `accept` e `{"sala": "sala-fusca"}` |
| `  escolha=sala-mirante ` | retry com `accept` e `{"sala": "sala-mirante"}` |
| `escolha=recusar` | retry com `decline` |
| `escolha=sala-aquario` | fora do `enum`: repete a pausa, sem request MCP (V29) |
| `escolha=SALA-FUSCA` | fora do `enum` (caixa): repete a pausa |
| `escolha=` | fora do formato: repete a pausa |
| `escolha = sala-fusca` | fora do formato: repete a pausa |
| `sim` | fora do formato: repete a pausa |
| `reservar sala=sala-porao inicio=… fim=… responsavel=Doc` | fora do formato: repete a pausa, sem abrir Task nova |

Repetir a pausa significa: a Task continua em `TASK_STATE_INPUT_REQUIRED`, a mensagem do usuário
entra no histórico, e uma mensagem nova do agente traz o texto da pausa idêntico, byte a byte, como
mensagem de status. A pendência não muda, e uma escolha válida enviada depois ainda conclui a Task
(FR-034).
