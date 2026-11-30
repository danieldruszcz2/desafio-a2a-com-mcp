"""Tasks do agente: estados, transições, store em memória e a forma de wire.

Puro e sem await. Cada transição é um método síncrono que confere o estado de origem, e por isso
conferir e mudar acontecem no mesmo passo do laço do asyncio. As Tasks vivem só neste processo e se
perdem no restart.
"""

import secrets
from dataclasses import dataclass, field

from .pedido import Pedido
from .trace import Trace

SUBMITTED = "TASK_STATE_SUBMITTED"
WORKING = "TASK_STATE_WORKING"
INPUT_REQUIRED = "TASK_STATE_INPUT_REQUIRED"
COMPLETED = "TASK_STATE_COMPLETED"
CANCELED = "TASK_STATE_CANCELED"
FAILED = "TASK_STATE_FAILED"
TERMINAIS = frozenset({COMPLETED, CANCELED, FAILED})

PAPEL_AGENTE = "ROLE_AGENT"
ARTIFACT_RESERVA = "reserva"


def novo_id(prefixo: str) -> str:
    return f"{prefixo}-{secrets.token_hex(6)}"


@dataclass(frozen=True)
class Pendencia:
    """O que a pausa guarda para o retry, só na Task.

    Nunca vai ao wire nem ao log, e nunca é reconstruída: o retry usa exatamente estes valores.
    """

    # Como recebido no input_required: opaco, só ecoado.
    request_state: str | None
    # A única chave do inputRequests.
    chave: str
    # As salas oferecidas, na ordem recebida.
    alternativas: tuple[str, ...]
    # Os argumentos do tools/call original.
    argumentos: dict[str, str]


@dataclass(slots=True, kw_only=True)
class Tarefa:
    # Campos que vão ao wire, por para_wire.
    id: str
    context_id: str
    estado: str = SUBMITTED
    historico: list[dict] = field(default_factory=list)
    mensagem_status: dict | None = None
    artifacts: list[dict] = field(default_factory=list)
    # Campos internos: nunca vão ao wire nem ao log. A pendência só existe enquanto a Task espera
    # a escolha, e cada estado terminal a descarta.
    trace: Trace
    pedido: Pedido | None = None
    versao_politica: str | None = None
    pendencia: Pendencia | None = None

    def trabalhar(self) -> None:
        self._exigir(SUBMITTED)
        self.estado = WORKING

    def pausar(self, pendencia: Pendencia, texto: str) -> None:
        """Guarda a pendência, que substitui a de uma pausa anterior, e pede a escolha."""
        self._exigir(WORKING)
        self.pendencia = pendencia
        self._responder(texto)
        self.estado = INPUT_REQUIRED

    def repetir_pausa(self, mensagem_usuario: dict) -> None:
        """Resposta que não gera retry: a Task segue pausada, com a mesma pergunta e pendência."""
        self._exigir(INPUT_REQUIRED)
        texto = self.mensagem_status["parts"][0]["text"]
        self.historico.append(mensagem_usuario)
        self._responder(texto)

    def retomar(self, mensagem_usuario: dict, trace: Trace | None) -> None:
        """Uma resposta válida: volta a TASK_STATE_WORKING no mesmo passo em que confere a pausa.

        A pendência fica até o desfecho do retry. Um trace vindo de header válido substitui o
        guardado.
        """
        self._exigir(INPUT_REQUIRED)
        self.estado = WORKING
        self.historico.append(mensagem_usuario)
        if trace is not None:
            self.trace = trace
        self.mensagem_status = None

    def concluir(self, texto: str, conteudo_artifact: str) -> None:
        self._exigir(WORKING)
        self.artifacts = [
            {
                "artifactId": novo_id("art"),
                "name": ARTIFACT_RESERVA,
                "parts": [{"text": conteudo_artifact}],
            }
        ]
        self._responder(texto)
        self.pendencia = None
        self.estado = COMPLETED

    def cancelar(self, texto: str) -> None:
        self._exigir(WORKING)
        self._responder(texto)
        self.pendencia = None
        self.estado = CANCELED

    def falhar(self, texto: str) -> None:
        self._exigir(WORKING)
        self._responder(texto)
        self.pendencia = None
        self.estado = FAILED

    def _exigir(self, origem: str) -> None:
        if self.estado != origem:
            raise ValueError(f"transicao a partir de {self.estado}, esperado {origem}")

    def _responder(self, texto: str) -> None:
        """Acrescenta a mensagem do agente ao histórico e a torna a mensagem de status."""
        mensagem = {
            "messageId": novo_id("msg"),
            "role": PAPEL_AGENTE,
            "parts": [{"text": texto}],
            "taskId": self.id,
            "contextId": self.context_id,
        }
        self.historico.append(mensagem)
        self.mensagem_status = mensagem


_TAREFAS: dict[str, Tarefa] = {}


def criar(mensagem_usuario: dict, trace: Trace) -> Tarefa:
    """Cria a Task em TASK_STATE_SUBMITTED, com a mensagem do usuário como chegou."""
    id_tarefa = novo_id("task")
    while id_tarefa in _TAREFAS:
        id_tarefa = novo_id("task")
    contextos = {tarefa.context_id for tarefa in _TAREFAS.values()}
    id_contexto = novo_id("ctx")
    while id_contexto in contextos:
        id_contexto = novo_id("ctx")
    tarefa = Tarefa(
        id=id_tarefa, context_id=id_contexto, historico=[mensagem_usuario], trace=trace
    )
    _TAREFAS[id_tarefa] = tarefa
    return tarefa


def obter(id_tarefa: str) -> Tarefa | None:
    return _TAREFAS.get(id_tarefa)


def para_wire(tarefa: Tarefa) -> dict:
    status: dict = {"state": tarefa.estado}
    if tarefa.mensagem_status is not None:
        status["message"] = tarefa.mensagem_status
    return {
        "id": tarefa.id,
        "contextId": tarefa.context_id,
        "status": status,
        "history": tarefa.historico,
        "artifacts": tarefa.artifacts,
    }
