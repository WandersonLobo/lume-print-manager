"""Prévia nativa do BarTender, sem renderização local."""
from typing import Any

from . import uia
from .contexto import Documento, aguardar


def abrir_previa(auto: Any) -> None:
    """Abre a prévia uma vez e exige um indicador exclusivo do novo estado.

    Args:
        auto: Contexto armado no documento a revisar.

    Raises:
        RuntimeError: Prévia desabilitada, ambígua ou em contexto indevido.
        TimeoutError: O indicador de prévia não apareceu.
    """
    perfil = auto.cfg.get("integracao", {})
    if perfil.get("previa", {}).get("habilitada") is not True:
        raise RuntimeError("Prévia nativa desabilitada.")
    if "_previa_nativa" in vars(auto) or "_tentativa_impressao" in vars(auto):
        raise RuntimeError("Já existe uma prévia ou tentativa de impressão.")
    abrir = uia.seletor(auto, "abrir_previa", "Button")
    fechar = uia.seletor(auto, "fechar_previa", "Button")
    uia.seletor(auto, "estado_previa")
    seletores = perfil["impressao"]["seletores"]
    if abrir == fechar or any(seletores.get(k) in (abrir, fechar)
                              for k in ("abrir_impressao", "imprimir")):
        raise ValueError("A prévia exige comandos exclusivos de abertura e fechamento.")

    documento = Documento.capturar(auto)
    principal = uia.janela(documento.pid, documento.hwnd)
    if uia.buscar(auto, principal, "estado_previa") is not None:
        raise RuntimeError("O indicador da prévia já está visível.")
    botao = uia.controle(auto, principal, "abrir_previa", "Button")

    def aberta() -> int | None:
        hwnd, _ = documento.ativa(auto)
        raiz = uia.janela(documento.pid, hwnd)
        if uia.buscar(auto, raiz, "estado_previa") is None:
            return None
        uia.controle(auto, raiz, "fechar_previa", "Button")
        return hwnd

    documento.exigir_principal(auto)
    # Enquanto a transição for incerta, bloqueia impressão no mesmo contexto.
    auto._previa_nativa = None
    botao.iface_invoke.Invoke()
    hwnd = aguardar(auto, aberta, "a abertura da prévia nativa")
    auto._previa_nativa = documento, hwnd


def fechar_previa(auto: Any) -> None:
    """Exige o fim da prévia e o retorno ao documento original antes de rearmar."""
    sessao = vars(auto).get("_previa_nativa")
    if sessao is None:
        raise RuntimeError("Não há prévia confirmada neste contexto.")
    documento, hwnd = sessao
    if documento.ativa(auto)[0] != hwnd:
        raise RuntimeError("Foco fora da prévia.")
    raiz = uia.janela(documento.pid, hwnd)
    if uia.buscar(auto, raiz, "estado_previa") is None:
        raise RuntimeError("A prévia não está mais confirmada.")
    fechar = uia.controle(auto, raiz, "fechar_previa", "Button").iface_invoke.Invoke

    def retornou() -> bool | None:
        if documento.ativa(auto)[0] != documento.hwnd:
            return None
        if hwnd != documento.hwnd and uia.visivel(documento.pid, hwnd):
            return None
        principal = uia.janela(documento.pid, documento.hwnd)
        if uia.buscar(auto, principal, "estado_previa") is not None:
            return None
        uia.controle(auto, principal, "abrir_previa", "Button")
        return True

    if documento.ativa(auto)[0] != hwnd:
        raise RuntimeError("Foco fora da prévia.")
    auto._previa_nativa = None
    fechar()
    aguardar(auto, retornou, "o retorno da prévia ao documento")
    auto.armar()
    documento.exigir_principal(auto)
    del auto._previa_nativa
