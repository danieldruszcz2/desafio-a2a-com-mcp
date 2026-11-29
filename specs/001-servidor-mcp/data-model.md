# Data Model: Servidor MCP da central de salas

Todas as entidades vivem em memória. As entidades de domínio ficam em `servidor_mcp/dominio.py`, e
os modelos de wire e de MRTR ficam em `servidor_mcp/servidor.py`. Nada é escrito em disco. O
diretório `dados/` é lido no boot a partir de `Path(__file__).resolve().parents[2] / "dados"`.

## Domínio (`dominio.py`)

### Sala

| Campo | Tipo | Origem e regra |
|-------|------|----------------|
| `id` | `str` | `dados/salas.json`, único |
| `nome` | `str` | idem |
| `capacidade` | `int` | idem, usada na regra das alternativas |
| `recursos` | `list[str]` | idem, devolvido na ordem do arquivo |

- Fica fixa durante a execução, e a ordem do arquivo é preservada (FR-018).
- Implementação: `dataclass(frozen=True)`.

### Reserva

| Campo | Tipo | Regra |
|-------|------|-------|
| `id` | `str` | `res-NNNN`, com 4 dígitos |
| `sala` | `str` | id de uma `Sala` existente |
| `inicio` | `str` | texto como recebido, devolvido sem alteração |
| `fim` | `str` | idem |
| `responsavel` | `str` | livre |

- Os instantes de comparação vêm de `instante(inicio)` e `instante(fim)`, calculados quando
  necessário. O texto original nunca é reescrito (Assumptions da spec).
- As reservas iniciais vêm de `dados/reservas.json`. As criadas são acrescentadas à lista do
  `Estado` e somem no restart (FR-007).

### Politica

| Campo | Tipo | Regra |
|-------|------|-------|
| `texto` | `str` | conteúdo de `dados/politica-de-uso.md` lido com `read_text(encoding="utf-8")` (R11) |
| `versao` | `str` | valor após `versao:` na primeira linha (`2026-11-01`) (FR-008) |

### Estado (catálogo em memória)

| Campo | Tipo | Regra |
|-------|------|-------|
| `salas` | `list[Sala]` | ordem do arquivo |
| `reservas` | `list[Reserva]` | iniciais mais as criadas |
| `politica` | `Politica` | — |
| `proximo_numero` | `int` | maior número carregado + 1 (sobre os dados iniciais, 3) (FR-009) |

- Operação que muda o estado: `criar_reserva(sala, inicio, fim, responsavel) -> Reserva`. Ela gera
  o id, incrementa o contador e acrescenta a reserva.
- É a única peça mutável do processo. Não é um banco nem uma camada de serviço (princípio I).

### Regras puras (cobertas por pytest, princípio XII)

| Função | Regra |
|--------|-------|
| `instante(texto) -> datetime \| None` | Troca um `Z` final por `+00:00` e aplica `datetime.fromisoformat`. Devolve `None` se o texto não for ISO 8601 ou não tiver `tzinfo` (FR-015, R12) |
| `dentro_da_janela(a, b) -> bool` | `a` e `b` convertidos para `-03:00`: cada um `>= 08:00:00` e `<= 20:00:00`, inclusive (FR-011) |
| `duracao_ok(a, b) -> bool` | `b - a <= 2h` (FR-012) |
| `sobrepoe(a1, b1, a2, b2) -> bool` | `a1 < b2 and a2 < b1` (FR-013) |
| `conflitos(reservas, sala, a, b) -> list[Reserva]` | Reservas da mesma sala que se sobrepõem, ordenadas por `(instante(inicio), id)` (FR-019) |
| `alternativas(salas, reservas, sala, a, b) -> list[str]` | Salas sem conflito com `capacidade >=` a da pedida, exceto a própria, ordenadas por `(capacidade, id)`, no máximo 3 (FR-023) |
| `validar_pedido(estado, sala, inicio, fim) -> str \| tuple[datetime, datetime]` | Ordem da FR-010, passos 1 a 5. Devolve a mensagem exata da primeira violação, ou o intervalo já convertido |

## Wire (`servidor.py`)

Os modelos de saída são pydantic, sem alias e sem serializador próprio, para que o bloco de texto e
o `structuredContent` coincidam (R9). O JSON Schema gerado é o do W01 (ver
[contracts/tools.md](contracts/tools.md)).

| Modelo | Campos |
|--------|--------|
| `SalaOut` | `id: str`, `nome: str`, `capacidade: int`, `recursos: list[str]` |
| `ListaDeSalas` | `salas: list[SalaOut]` |
| `ConflitoOut` | `id: str`, `inicio: str`, `fim: str`, `responsavel: str` |
| `Disponibilidade` | `sala: str`, `livre: bool`, `conflitos: list[ConflitoOut]` |
| `ReservaOut` | `reserva: str \| None = None`, `reservado: bool = True`, `sala`, `inicio`, `fim`, `responsavel`, `politica`, `motivo` (todos `str \| None = None`) |

`ReservaOut` tem duas formas válidas:

- **Concluída** (FR-020 e FR-031): `reservado=True`, todos os campos de texto preenchidos e
  `motivo=None`.
- **Recusada** (FR-035): `reservado=False`, `motivo="recusado"` e os demais campos `None`.

## MRTR (`servidor.py`)

### Decisão do resolver

O resolver `escolha_de_sala(sala, inicio, fim)` devolve um destes valores:

| Valor | Quando | Efeito no SDK |
|-------|--------|---------------|
| `Falha(mensagem: str)` | Um dos passos 1 a 5 da FR-010 falhou, ou houve conflito sem alternativa | valor comum: sem pergunta, sem capability e sem requestState |
| `Livre()` | Primeira rodada, intervalo livre | idem |
| `Elicit(MENSAGEM_PERGUNTA, EscolhaDeSala)` | Conflito com alternativas, ou qualquer retry | pausa (`input_required`) ou consumo da resposta |

### EscolhaDeSala (modelo dinâmico)

- Criado por `schema_escolha(alternativas)` com `create_model` e
  `sala: Literal[tuple(alternativas)]`, `title="Sala"` e
  `description="Sala alternativa escolhida"`.
- O `title` do modelo é removido e um `const` vira `enum` de um item (R1).
- O schema renderizado é igual ao `requestedSchema` do W03.

### Rodada (contexto do request)

`_rodada: ContextVar[dict | None]` vale só durante um `tools/call`. Ela é criada pelo middleware
`selar_ofertadas` e não guarda nada depois que a resposta sai (FR-028, princípio XIII).

| Chave | Quem escreve | Significado |
|-------|--------------|-------------|
| `ofertadas` | O resolver, na pausa. O middleware, no retry, a partir do estado selado | lista exata de alternativas mostrada ao cliente |

### Estado selado (requestState)

São duas camadas, e só o SDK cifra:

1. **Envelope do SDK**, AES-256-GCM sob uma chave derivada de `REQUEST_STATE_SECRET`
   (`request_state.py:436-449`):
   - `v`;
   - `iat` e `exp` (`exp = iat + 600 s`);
   - `m = "tools/call"`;
   - `t = "reservar_sala"`;
   - `a` = digest dos argumentos;
   - `aud = "central-de-salas"`;
   - `s` = o texto da camada 2.
2. **Texto do servidor**: `{"sdk": "<estado interno do SDK, opaco>", "ofertadas": ["sala-…", …]}`,
   em JSON compacto.

O estado interno do SDK (`{"v":3,"outcomes":…,"asked":{chave: digest}}`) nunca é lido nem alterado
pelo servidor. Ele é repassado intacto.

### Transições do pedido de reserva

```text
pedido (rodada 1)
 ├─ Falha ─────────────────────────────────► complete, isError, mensagem exata
 ├─ Livre ─────────────────────────────────► complete, reserva na sala pedida (FR-020)
 ├─ Elicit, cliente sem elicitation.form ──► -32021, HTTP 400 (FR-026)
 └─ Elicit ────────────────────────────────► input_required + requestState(ofertadas) (FR-024)

retry (params.requestState presente)
 ├─ boundary: adulterado, expirado, chave errada ou argumentos divergentes ─► -32602, HTTP 400 (FR-029, FR-030)
 ├─ resolver refaz o Elicit(ofertadas) sem consultar o conflito
 │   ├─ inputResponses sem a chave emitida ─────► input_required de novo, mesmas ofertadas (FR-033)
 │   ├─ accept com sala fora das ofertadas, ou sem `sala` ─► complete, isError (texto do SDK) (FR-033)
 │   ├─ decline ou cancel ──────────────────────► complete, reservado=false, motivo="recusado" (FR-035)
 │   └─ accept com sala ofertada
 │        ├─ sala ocupada agora ───► complete, isError "Sala escolhida indisponivel no intervalo" (FR-032)
 │        └─ sala livre ───────────► complete, reserva na sala escolhida com os argumentos originais (FR-031)
```
