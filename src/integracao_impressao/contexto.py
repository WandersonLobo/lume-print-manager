"""Identificação das janelas e espera cooperativa pelas transições."""
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, TypeVar

from ..modelo import titulo_modelo

T = TypeVar("T")


def aguardar(auto: Any, consultar: Callable[[], T | None], descricao: str) -> T:
    """Repete somente consultas, nunca comandos gráficos."""
    limite = auto.cfg.get("integracao", {}).get("timeout_controle", 10)
    if not math.isfinite(limite) or limite <= 0:
        raise ValueError("timeout_controle deve ser positivo e finito.")
    prazo = time.monotonic() + limite
    while True:
        auto.checkpoint()
        resultado = consultar()
        restante = prazo - time.monotonic()
        if restante <= 0:
            raise TimeoutError(f"Não foi possível confirmar {descricao} no prazo.")
        if resultado is not None:
            return resultado
        auto.esperar(min(0.1, restante))


def _titulo(titulo: str) -> str:
    return re.sub(r"\s*\*(?=\])", "", titulo).strip()


def _gui(auto: Any) -> Any:
    gui = getattr(auto, "gui", None)
    if gui is None:
        import win32gui as gui
    return gui


@dataclass(frozen=True)
class Documento:
    """Identidade armada antes de abrir uma janela auxiliar."""

    hwnd: int
    pid: int
    titulo: str
    modelo: str

    @classmethod
    def capturar(cls, auto: Any) -> "Documento":
        """Exige o documento selecionado em primeiro plano."""
        auto.checkpoint()
        auto.verificar_foco()
        hwnd, pid, titulo = auto.janela_ativa()
        modelo = auto.cfg["modelo_btw"]
        if not hwnd or not pid or (hwnd, pid) != (auto.hwnd, auto.pid):
            raise RuntimeError("Documento principal fora de foco.")
        if not modelo or not titulo_modelo(titulo, Path(modelo), auto.cfg["titulo_principal"]):
            raise RuntimeError("Documento ativo não corresponde ao modelo.")
        return cls(hwnd, pid, _titulo(titulo), modelo)

    def ativa(self, auto: Any) -> tuple[int, str]:
        """Confere processo, proprietário e título mesmo com um modal ativo."""
        auto.checkpoint()
        auto.verificar_foco()
        hwnd, pid, titulo = auto.janela_ativa()
        if pid != self.pid or (auto.hwnd, auto.pid) != (self.hwnd, self.pid):
            raise RuntimeError("O processo ou a janela do documento mudou.")
        principal = titulo
        if hwnd != self.hwnd:
            gui = _gui(auto)
            if gui.GetAncestor(hwnd, 3) != self.hwnd:  # GA_ROOTOWNER
                raise RuntimeError("Janela não pertence ao documento.")
            principal = gui.GetWindowText(self.hwnd)
        if self.modelo != auto.cfg["modelo_btw"] or _titulo(principal) != self.titulo:
            raise RuntimeError("O documento ativo mudou.")
        return hwnd, _titulo(titulo)

    def exigir_principal(self, auto: Any) -> None:
        """Recusa janelas auxiliares no lugar do documento."""
        if self.ativa(auto)[0] != self.hwnd:
            raise RuntimeError("Esperava a janela principal do documento.")
