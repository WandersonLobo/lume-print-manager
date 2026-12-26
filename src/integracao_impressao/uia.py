"""Consultas UIA exatas. Nenhum seletor de produção vem embutido."""
from typing import Any


def _janelas(pid: int) -> list[Any]:
    from pywinauto import Desktop

    return Desktop(backend="uia").windows(process=pid, visible_only=True)


def _unico(candidatos: list[Any], nome: str) -> Any | None:
    if len(candidatos) > 1:
        raise RuntimeError(f"Seletor ambíguo para {nome}.")
    return candidatos[0] if candidatos else None


def visivel(pid: int, hwnd: int) -> bool:
    """Consulta a presença da janela auxiliar entre as janelas visíveis."""
    return any(j.handle == hwnd for j in _janelas(pid))


def janela(pid: int, hwnd: int) -> Any:
    """Obtém a janela já identificada pelo contexto, sem busca por aproximação."""
    alvo = _unico([j for j in _janelas(pid) if j.handle == hwnd], "janela ativa")
    if alvo is None:
        raise RuntimeError("Janela ativa indisponível via UIA.")
    return alvo


def seletor(auto: Any, nome: str, tipo: str = "") -> dict[str, str]:
    """Aceita apenas tipo e identificadores estáveis explicitamente configurados."""
    dados = auto.cfg["integracao"]["impressao"].get("seletores", {}).get(nome)
    if (not isinstance(dados, dict) or not dados.get("control_type")
            or not ("title" in dados or "auto_id" in dados)
            or dados.keys() - {"control_type", "title", "auto_id"}
            or not all(isinstance(v, str) and v.strip() for v in dados.values())
            or (tipo and dados["control_type"] != tipo)):
        raise ValueError(f"Seletor ausente ou inválido para {nome}.")
    return dados


def _corresponde(alvo: Any, filtro: dict[str, str]) -> bool:
    info = alvo.element_info
    return (info.control_type == filtro["control_type"]
            and ("title" not in filtro or info.name == filtro["title"])
            and ("auto_id" not in filtro or info.automation_id == filtro["auto_id"])
            and alvo.is_visible())


def dialogo(auto: Any) -> Any | None:
    """Exige uma única janela visível correspondente no processo armado."""
    filtro = seletor(auto, "janela_impressao", "Window")
    return _unico([j for j in _janelas(auto.pid) if _corresponde(j, filtro)], "janela_impressao")


def buscar(auto: Any, raiz: Any, nome: str, tipo: str = "") -> Any | None:
    """Pesquisa somente descendentes visíveis da janela especificada."""
    filtro = seletor(auto, nome, tipo)
    candidatos = [
        c for c in raiz.descendants(control_type=filtro["control_type"])
        if c.element_info.process_id == auto.pid and _corresponde(c, filtro)
    ]
    return _unico(candidatos, nome)


def controle(auto: Any, raiz: Any, nome: str, tipo: str) -> Any:
    """Falha antes de agir sobre um controle ausente ou desabilitado."""
    alvo = buscar(auto, raiz, nome, tipo)
    if alvo is None or not alvo.is_enabled():
        raise RuntimeError(f"Controle indisponível para {nome}.")
    if tipo == "Button":
        seletores = auto.cfg["integracao"]["impressao"]["seletores"]
        for outro in ("abrir_impressao", "imprimir", "cancelar", "abrir_previa", "fechar_previa"):
            if outro != nome and outro in seletores and _corresponde(alvo, seletor(auto, outro, tipo)):
                raise RuntimeError(f"Comandos ambíguos no mesmo botão: {nome} e {outro}.")
    return alvo
