"""Consulta passiva do spooler do Windows, independente do adaptador gráfico."""
import math
import time
from pathlib import PureWindowsPath
from typing import Any


class EnvioIncerto(RuntimeError):
    """O lote pode ter sido enviado. Exige conferência antes de outra tentativa."""


class PrazoFila(EnvioIncerto, TimeoutError):
    """O prazo expirou depois do possível envio."""


# Flags de PRINTER_INFO_2 e JOB_INFO_1 são diferentes.
_ERROS_IMPRESSORA = (
    0x01 | 0x02 | 0x04  # pausa, erro, remoção pendente
    | 0x08 | 0x10 | 0x20 | 0x40  # papel, alimentação manual
    | 0x80 | 0x800 | 0x1000  # offline, saída cheia, indisponível
    | 0x40000 | 0x80000 | 0x100000 | 0x200000 | 0x400000 | 0x800000
    # sem toner, falha de página, intervenção, memória, porta, servidor
)
_ERROS_TRABALHO = (
    0x01 | 0x02 | 0x04  # pausa, erro, exclusão em curso
    | 0x20 | 0x40 | 0x100 | 0x200 | 0x400 | 0x800  # offline, papel, excluído, bloqueio, intervenção, reinício
)


def _consultar(auto: Any, impressora: str) -> list[dict]:
    auto.checkpoint()
    spool = getattr(auto, "spool", None)
    if spool is None:
        import win32print as spool

    handle = spool.OpenPrinter(impressora)
    try:
        info = spool.GetPrinter(handle, 2)
        if info["Status"] & _ERROS_IMPRESSORA or info.get("Attributes", 0) & 0x400:
            raise RuntimeError("Impressora pausada, offline ou com erro.")
        auto.checkpoint()
        trabalhos = spool.EnumJobs(handle, 0, 1000, 1)
        if info.get("cJobs", 0) > 0 and not trabalhos:
            raise RuntimeError("Trabalho detectado sem identificação entre consultas da fila.")
        for job in trabalhos:
            if job["Status"] & _ERROS_TRABALHO:
                raise RuntimeError(f"Trabalho com erro, pausa ou remoção (status {job['Status']}).")
        return trabalhos
    finally:
        spool.ClosePrinter(handle)


def exigir_fila_vazia(auto: Any) -> None:
    """Bloqueia o início se houver trabalhos ou falha na impressora configurada."""
    if _consultar(auto, auto.cfg["impressora"]):
        raise RuntimeError("Há trabalhos na fila. Aguarde antes de iniciar.")
    auto.checkpoint()


def _monitorar(auto: Any, quantidade: int, enviado_em: float) -> None:
    tempos = auto.cfg["tempos"]
    nome = auto.cfg["impressora"]
    minimo = tempos["apos_enviar"] + quantidade * tempos["segundos_por_etiqueta"]
    intervalo = tempos["intervalo_fila"]
    limite = tempos["limite_fila"]
    if not all(map(math.isfinite, (minimo, intervalo, limite, enviado_em))):
        raise ValueError("Tempo de fila não finito.")
    if quantidade < 1 or minimo < 0 or intervalo <= 0 or limite <= 0:
        raise ValueError("Quantidade ou tempos de fila inválidos.")
    prazo = enviado_em + max(limite, minimo + 5)
    modelo = PureWindowsPath(auto.cfg.get("modelo_btw", "")).name.casefold()
    vistos: set[int] = set()
    notificado = False
    observador = vars(auto).pop("_observador_fila", None) if hasattr(auto, "__dict__") else None
    try:
        while True:
            auto.checkpoint()
            pg = getattr(auto, "pg", None)
            if pg is not None:
                pg.failSafeCheck()
            if auto.cfg["impressora"] != nome:
                raise EnvioIncerto("A impressora mudou durante a espera.")
            trabalhos = _consultar(auto, nome)
            if observador is not None and observador.detectado():
                notificado = True
            auto.checkpoint()
            agora = time.monotonic()
            if agora >= prazo:
                raise PrazoFila("Tempo da fila esgotado. Confira o lote antes de reimprimir.")
            for job in trabalhos:
                # O driver pode omitir o documento ou fornecer um nome genérico.
                documento = PureWindowsPath(job.get("pDocument") or "").name.casefold()
                if modelo and documento.endswith(".btw") and documento != modelo:
                    raise EnvioIncerto("A fila indica outro documento BTW.")
                identificador = job.get("JobId")
                if not identificador:
                    raise EnvioIncerto("Trabalho sem identificação na fila.")
                vistos.add(identificador)
            if len(vistos) > 1:
                raise EnvioIncerto("Vários trabalhos observados. Confira a origem do lote.")
            if not trabalhos and agora - enviado_em >= minimo:
                if not vistos and not notificado:
                    raise EnvioIncerto("Trabalho não observado. Pode ter saído rapidamente da fila.")
                return
            auto.esperar(min(intervalo, prazo - agora))
    finally:
        if observador is not None:
            observador.fechar()


def aguardar_fila(auto: Any, quantidade: int, enviado_em: float) -> None:
    """Aguarda um JobId e o esvaziamento após a janela mínima do lote.

    Args:
        auto: Contexto com configuração, checkpoint e espera cooperativa.
        quantidade: Número de etiquetas autorizadas.
        enviado_em: Instante monotônico imediatamente anterior ao envio.

    Raises:
        EnvioIncerto: Observação inconclusiva, falha ou cancelamento após envio.
        PrazoFila: Prazo de observação excedido.

    O retorno não atesta autoria do trabalho nem saída física.
    """
    try:
        _monitorar(auto, quantidade, enviado_em)
    except EnvioIncerto:
        raise
    except Exception as erro:
        raise EnvioIncerto(f"Espera da fila interrompida. Confira o lote. {erro}") from erro
