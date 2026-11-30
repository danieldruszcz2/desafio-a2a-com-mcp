"""Textos do agente, cada um definido só aqui.

Sem acento e em texto simples, no estilo do servidor MCP. Nenhum texto inclui o requestState, a chave
do inputRequests ou a mensagem de uma elicitation.
"""

# --- status da Task (texto da única part da mensagem do agente) ----------------------------

RESERVA_CONFIRMADA = "Reserva {reserva} confirmada na {sala}."
ALTERNATIVAS = "alternativas: {}"
RESERVA_RECUSADA = "Reserva recusada: nenhuma sala foi reservada."
PEDIDO_INVALIDO = (
    "Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>"
)
SERVIDOR_INDISPONIVEL = "Servidor MCP indisponivel"
ERRO_SERVIDOR = "Erro do servidor MCP: {}"
FERRAMENTA_INDISPONIVEL = "Ferramenta reservar_sala indisponivel no servidor MCP"
RESPOSTA_INESPERADA = "Resposta inesperada do servidor MCP"

# --- erros JSON-RPC do endpoint /a2a (error.message) ---------------------------------------

JSON_INVALIDO = "Corpo nao e JSON valido"
REQUEST_INVALIDO = "Request JSON-RPC 2.0 invalido"
METODO_DESCONHECIDO = "Metodo nao suportado: use SendMessage ou GetTask"
MENSAGEM_INVALIDA = "Parametros invalidos: message exige messageId, role ROLE_USER e parts"
ID_INVALIDO = "Parametros invalidos: GetTask exige id"
CONTEXTO_DIVERGENTE = "Parametros invalidos: contextId nao corresponde a Task"
TASK_NAO_ENCONTRADA = "Task nao encontrada"
TASK_TERMINAL = "Task em estado terminal nao aceita novas mensagens"
TASK_EM_PROCESSAMENTO = "Task em processamento: consulte o estado com GetTask"
VERSAO_NAO_SUPORTADA = "Versao do A2A nao suportada: este agente fala 1.0"

# --- boot e log (stderr do agente) ---------------------------------------------------------

OUVINDO = "central-de-salas agente ouvindo em http://127.0.0.1:{} (servidor MCP em {})"
URL_MCP_INVALIDA = "MCP_URL invalida: use uma URL http:// ou https:// com host"
PORTA_INVALIDA = "AGENTE_PORT invalida: use um numero entre 1 e 65535"
PORTA_OCUPADA = "Nao foi possivel escutar em 127.0.0.1:{}: {}"
SEM_IPV6 = "Aviso: sem escuta em [::1]:{} ({}); clientes que usam localhost podem demorar"
FALHA_INTERNA = "Falha inesperada na Task {}: {}"
