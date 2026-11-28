"""Textos exatos emitidos pelo servidor. Nenhum outro módulo repete estes literais."""

# Erros de negócio, devolvidos como resultado com isError e o texto exato.
SALA_INEXISTENTE = "Sala inexistente: {}"
DATA_INVALIDA = "Data invalida: inicio e fim devem estar em ISO 8601 com fuso"
INTERVALO_INVALIDO = "Intervalo invalido: fim deve ser posterior a inicio"
FORA_DA_JANELA = "Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00"
DURACAO_ACIMA = "Duracao acima do limite: a politica permite no maximo 2 horas"
SEM_ALTERNATIVAS = "Sem alternativas disponiveis no intervalo"
SALA_INDISPONIVEL = "Sala escolhida indisponivel no intervalo"

# Textos fixados pelo contrato de wire.
MENSAGEM_PERGUNTA = "A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa."
DESCRICAO_ESCOLHA = "Sala alternativa escolhida"
MOTIVO_RECUSADO = "recusado"
DESC_LISTAR = "Lista todas as salas com capacidade e recursos."
DESC_CONSULTAR = "Diz se uma sala esta livre no intervalo, e quais reservas conflitam."
DESC_RESERVAR = "Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar."
# Mesmo texto que o SDK usa para requestState rejeitado, para que o cliente veja uma resposta única.
ESTADO_INVALIDO = "Invalid or expired requestState"

# Boot: escritas no stderr antes de sair com código 1. Nunca incluem o valor do segredo.
SEGREDO_AUSENTE = (
    "REQUEST_STATE_SECRET ausente: gere 32 bytes aleatorios em hexadecimal "
    "(64 caracteres) e exporte a variavel"
)
SEGREDO_NAO_HEX = "REQUEST_STATE_SECRET invalido: o valor precisa ser hexadecimal"
SEGREDO_CURTO = (
    "REQUEST_STATE_SECRET curto: sao exigidos pelo menos 32 bytes "
    "(64 caracteres hex), vieram {}"
)
PORTA_INVALIDA = "MCP_PORT invalida: use um numero entre 1 e 65535"
