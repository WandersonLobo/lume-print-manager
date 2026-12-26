"""Edição de campos do documento já armado pelo orquestrador."""
from math import isfinite
from pathlib import Path
from time import monotonic
from typing import Any

from ..modelo import titulo_modelo
from .controles import localizar, selecionar

__all__ = ["executar_dados"]


def _conferir(auto: Any, janela: tuple[int, int], prazo: float | None = None) -> None:
    """Interrompe se o documento armado sair do primeiro plano."""
    auto.checkpoint()
    auto.verificar_foco()
    hwnd, pid, titulo = auto.janela_ativa()
    if not hwnd or not pid or (hwnd, pid) != janela or janela != (auto.hwnd, auto.pid):
        raise RuntimeError("Foco ou processo diferente da janela armada.")
    modelo = Path(auto.cfg["modelo_btw"])
    principal = auto.cfg["titulo_principal"]
    if (modelo.suffix.lower() != ".btw" or not principal.strip()
            or not titulo_modelo(titulo, modelo, principal)):
        raise RuntimeError("Documento ativo diferente do modelo esperado.")
    if prazo is not None and monotonic() >= prazo:
        raise TimeoutError("Prazo do controle esgotado. Confira o documento antes de repetir.")


def executar_dados(auto: Any, fluxo: str, valor: str) -> None:
    """Executa uma única edição, sem tentar outro mecanismo em caso de erro.

    Args:
        auto: Contexto de automação com o documento já armado.
        fluxo: Nome do campo, nome ou codigo.
        valor: Texto literal, sem conversão numérica.

    Raises:
        ValueError: Entrada ou configuração inválida.
        RuntimeError: Identidade, acesso ou confirmação insuficiente.
        TimeoutError: Prazo cooperativo excedido.
    """
    if fluxo not in ("nome", "codigo") or not isinstance(valor, str) or "\x00" in valor:
        raise ValueError("Fluxo ou texto inválido para edição.")
    janela = auto.hwnd, auto.pid
    _conferir(auto, janela)
    cfg = auto.cfg.get("integracao", {"modo": "legado"})
    if not isinstance(cfg, dict):
        raise ValueError("Configuração de integração inválida.")
    modo = cfg.get("modo")
    if modo not in ("legado", "hibrido"):
        raise ValueError("Modo de integração inválido.")
    edicao = cfg.get("edicao", {})
    if modo == "hibrido" and not isinstance(edicao, dict):
        raise ValueError("Configuração de edição inválida.")
    if modo == "legado" or edicao.get(fluxo) == "calibrado":
        auto.executar_legado(fluxo, valor)
        _conferir(auto, janela)
        return
    if edicao.get(fluxo) != "uia":
        raise ValueError("Defina calibrado ou uia para o campo.")
    seletor = selecionar(edicao, fluxo)
    limite = cfg.get("timeout_controle", 10)
    if (type(limite) not in (float, int) or not isfinite(limite) or limite <= 0):
        raise ValueError("timeout_controle deve ser finito e positivo.")
    prazo = monotonic() + limite
    while True:
        _conferir(auto, janela, prazo)
        campo = localizar(*janela, seletor)
        _conferir(auto, janela, prazo)
        if campo is not None:
            break
        auto.esperar(max(0, min(0.1, prazo - monotonic())))

    campo.escrever(valor)
    _conferir(auto, janela, prazo)
    atual = localizar(*janela, seletor)
    if atual is None or atual.identidade != campo.identidade:
        raise RuntimeError("Campo mudou após a escrita. Edição não confirmada.")
    if atual.ler() != valor:
        raise RuntimeError("Leitura divergente. Edição não confirmada.")
    _conferir(auto, janela, prazo)
