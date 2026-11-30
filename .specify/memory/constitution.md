<!--
Sync Impact Report
- Versão: 2.0.0 → 2.0.1 (PATCH: o princípio XI deixa explícito que o código dos SDKs nas
  versões travadas e especificações publicadas também são fontes citáveis)
- 2.0.0 (MAJOR: princípio XI redefinido)
- Princípio modificado: XI, que passa de "Higiene do repositório" para "Rastreabilidade e
  higiene do repositório". Os artefatos de especificação passam a ser versionados e citam só
  fontes versionadas.
- Verificação de Conformidade: item 3 reescrito
- Histórico: 1.0.0 (princípios I a XII); 1.1.0 (princípio XIII, esclarecimento do II e itens
  8 e 9 da conformidade)
- Templates dependentes: não alterados (leem a constituição em tempo de execução)
- TODOs pendentes: nenhum
-->

# Constituição do central-de-salas

## Princípios Fundamentais

### I. Protocolo acima de domínio

O domínio é o mínimo necessário para exercitar os protocolos. Salas e reservas são
carregadas em memória a partir dos arquivos JSON de `dados/`. É proibido usar ORM, banco de
dados ou camada de serviços.

Justificativa: o que se avalia é a fidelidade ao protocolo, não a modelagem do negócio.

### II. Dois processos, só HTTP

`servidor-mcp/` e `agente/` são processos independentes que se comunicam exclusivamente
por HTTP. O agente NUNCA importa código do servidor. O agente não implementa regra de sala:
conflito, política de uso e alternativas são decisões do servidor MCP. O papel do agente é
traduzir entre protocolos.

Interpretar o pedido no formato fixo e conferir a escolha do usuário contra o enum recebido
na elicitation são tradução de protocolo, e isso é permitido ao agente. O que lhe é vedado é
calcular conflito, política ou alternativas.

### III. Sem sessão de protocolo

Todo request MCP carrega o `_meta` completo. Nada é inferido de um request anterior nem de
uma conexão aberta. Manter o objeto cliente vivo entre chamadas é permitido, mas a correção
de nenhuma chamada pode depender disso.

### IV. Determinismo e zero LLM

Nenhum processo depende de provedor de LLM. A mesma entrada produz sempre a mesma saída:
mesma decisão, mesmas alternativas na mesma ordem e mesmo texto. Valores gerados por
construção (ids de request e de task, requestState selado) ficam fora dessa comparação.

### V. Contrato e aceite

`exemplos/wire/` é o contrato de wire e `validador/validar.py` é o teste de aceite.
`dados/`, `validador/` e `exemplos/` são imutáveis: nenhuma entrega altera esses diretórios.

Justificativa: se o contrato ou o juiz pudessem mudar, passar no aceite não provaria nada.

### VI. Mensagens de erro de negócio únicas

Cada mensagem de erro de negócio é uma constante com texto exato, definida em um único lugar
do processo que a emite. Nenhum literal dessas mensagens aparece duplicado no código.

### VII. requestState selado e opaco

O requestState é selado com a chave lida de `REQUEST_STATE_SECRET`, com no mínimo 32 bytes.
Se a chave faltar ou for curta, o servidor MCP falha no boot. Nunca há segredo no código. O
agente trata o requestState como opaco: guarda e ecoa, mas nunca o abre, interpreta ou expõe
ao cliente A2A.

Justificativa: chave estável permite que um requestState sobreviva ao restart do servidor, e
a opacidade impede que o agente vire dono de regra de sala.

### VIII. Observabilidade mínima

Cada request MCP recebido é registrado no stderr com método, id e traceparent. Não se usa
OpenTelemetry.

### IX. Versões travadas

Cada processo fixa todas as dependências diretas com `==` no seu `pyproject.toml` e versiona
o seu `uv.lock`. O projeto exige Python >= 3.10, e cada processo tem `.python-version` em
3.10.

### X. Limitação do SDK documentada, não contornada

Uma limitação real do SDK é documentada no README com evidência reproduzível. Ela não é
contornada reescrevendo o protocolo à mão.

### XI. Rastreabilidade e higiene do repositório

`specs/` e `.specify/` documentam o processo (especificação, clarificações, pesquisa, plano e
tarefas) e são versionados junto com o código. Os artefatos citam apenas fontes versionadas
(`exemplos/wire/`, `validador/`, `dados/` e o enunciado do desafio, que é o README original do
starter, commit `263f17e`) ou públicas e reproduzíveis (o código dos SDKs nas versões travadas
nos `uv.lock` e especificações publicadas). Notas de trabalho e configuração local do agente não
são versionadas nem citadas. A rastreabilidade entre requisito, tarefa e código fica nas specs: código,
comentários e docstrings não carregam ids de requisito ou de tarefa e descrevem as decisões com
palavras próprias.

### XII. Testes enxutos

pytest cobre apenas regras de domínio puras: janela de horário, duração, sobreposição e
ordenação das alternativas. O validador é o teste de integração. TDD não é exigido.

### XIII. Pausa é estado nomeado, não espera

O servidor MCP não guarda em memória nenhum estado da pausa entre o input_required e o retry:
todo o estado necessário viaja no requestState. Nenhum processo mantém request aberto
aguardando resposta do usuário. O servidor termina a resposta pedindo a informação, e o
cliente volta com um request novo, com id de JSON-RPC novo. O agente recebe o input_required
cru, porque o cliente MCP nunca responde a elicitation automaticamente, e guarda o estado
pendente associado à Task, isolado por Task.

## Escopo e Componentes

- `servidor-mcp/`: servidor MCP sobre HTTP, dono de todas as regras de sala.
- `agente/`: agente A2A sobre HTTP, cliente do servidor MCP e tradutor entre os protocolos.
- `dados/`, `exemplos/wire/` e `validador/`: insumos imutáveis (Princípio V).

## Verificação de Conformidade

Uma entrega só está pronta quando:

1. `validador/validar.py` passa por completo contra os dois processos recém-iniciados e
   termina com código de saída 0.
2. Os testes pytest de domínio passam.
3. Uma busca no código de `servidor-mcp/` e de `agente/` não encontra ids de requisito ou de
   tarefa, e os artefatos de `specs/` citam apenas fontes versionadas (Princípio XI).
4. Nenhum arquivo de `agente/` importa módulo de `servidor-mcp/`, e vice-versa.
5. Nenhum `pyproject.toml` tem dependência direta sem `==`, e os dois `uv.lock` estão
   versionados.
6. `git diff` contra o commit inicial não mostra alteração em `dados/`, `exemplos/` ou
   `validador/`.
7. Subir o servidor MCP sem `REQUEST_STATE_SECRET`, ou com valor de menos de 32 bytes,
   falha no boot.
8. Verificações manuais:
   - um retry com requestState válido conclui a reserva mesmo com o servidor MCP reiniciado
     entre a pausa e o retry;
   - o stderr do servidor MCP mostra o trace-id enviado pelo validador;
   - o stderr do servidor MCP mostra um tools/list antes do primeiro tools/call do agente;
   - o stderr do servidor MCP mostra ids diferentes no par pausa/retry.
9. O README tem as seções "Como rodar", "Onde a ponte acontece", "Decisões técnicas" e
   "Saída do validador", e os comandos dele funcionam a partir de um clone limpo.

## Governança

Esta constituição prevalece sobre qualquer outra prática do projeto. Specs, planos e tarefas
devem verificar conformidade com ela, e um desvio só é aceito com justificativa registrada no
plano da feature.

Emendas são feitas editando este documento, com a versão atualizada por versionamento
semântico: MAJOR quando um princípio é removido ou redefinido de forma incompatível, MINOR
quando um princípio ou seção é adicionado ou ampliado, e PATCH para esclarecimento de
redação. Toda emenda atualiza a data de última emenda.

**Version**: 2.0.1 | **Ratified**: 2026-11-28 | **Last Amended**: 2026-11-29
