"""Seleção exata e acesso direto a campos de texto do BarTender."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Seletor:
    backend: str
    filtros: dict[str, Any]


def _validar(dados: Any) -> Seletor:
    if not isinstance(dados, dict):
        raise ValueError("Seletor ausente ou inválido.")
    filtros = dados.copy()
    backend = filtros.pop("backend", "uia")
    if backend == "uia":
        if not ("title" in filtros or "auto_id" in filtros):
            raise ValueError("Informe title ou auto_id do campo UIA.")
        if filtros.keys() - {"class_name", "title", "auto_id", "control_type"}:
            raise ValueError("Critério UIA desconhecido.")
        if filtros.get("control_type") != "Edit":
            raise ValueError("Somente campos UIA Edit são permitidos.")
    elif backend == "win32":
        if (set(filtros) != {"class_name", "control_id"}
                or type(filtros["control_id"]) is not int or filtros["control_id"] <= 0):
            raise ValueError("Informe classe e control_id nativo positivo.")
    else:
        raise ValueError("Backend de edição inválido.")
    if any(not isinstance(v, str) or not v.strip()
           for k, v in filtros.items() if k != "control_id"):
        raise ValueError("Critério textual vazio ou inválido.")
    return Seletor(backend, filtros)


def selecionar(edicao: dict, fluxo: str) -> Seletor:
    """Exige critérios que distingam os dois campos no mesmo backend."""
    mapa = edicao.get("seletores")
    if not isinstance(mapa, dict):
        raise ValueError("Mapa de seletores ausente.")
    alvo = _validar(mapa.get(fluxo))
    outro = "codigo" if fluxo == "nome" else "nome"
    if edicao.get(outro) == "uia" or outro in mapa:
        segundo = _validar(mapa.get(outro))
        if alvo.backend != segundo.backend:
            raise ValueError("Use o mesmo backend para distinguir os dois campos.")
        if not any(alvo.filtros[k] != segundo.filtros[k]
                   for k in alvo.filtros.keys() & segundo.filtros.keys()):
            raise ValueError("Seletores potencialmente sobrepostos.")
    return alvo


@dataclass
class Campo:
    identidade: int | tuple[int, ...]
    controle: Any
    nativo: bool

    def escrever(self, valor: str) -> None:
        """Envia uma única alteração pelo mecanismo do próprio controle."""
        try:
            if self.nativo:
                self.controle.set_edit_text(valor)
            else:
                self.controle.SetValue(valor)
        except Exception as erro:
            raise RuntimeError("Resultado da escrita incerto. Confira o campo.") from erro

    def ler(self) -> str:
        """Lê o valor real, sem recorrer ao rótulo acessível."""
        try:
            texto = self.controle.text_block() if self.nativo else self.controle.CurrentValue
        except Exception as erro:
            raise RuntimeError("Leitura indisponível. Edição não confirmada.") from erro
        if not isinstance(texto, str):
            raise RuntimeError("Leitura indisponível. Edição não confirmada.")
        return texto


def _raiz(backend: str, hwnd: int) -> Any:
    from pywinauto import Desktop

    api = Desktop(backend=backend).backend
    return api.generic_wrapper_class(api.element_info_class(hwnd))


def _corresponde(item: Any, seletor: Seletor) -> bool:
    info = item.element_info
    atributos = {"title": "name", "auto_id": "automation_id"}
    return all(getattr(info, atributos.get(k, k)) == v for k, v in seletor.filtros.items())


def _abrir(item: Any, backend: str) -> Campo:
    if backend == "win32":
        # ES_READONLY em controles Edit nativos.
        if (item.friendly_class_name() != "Edit" or item.has_style(0x0800)
                or not item.handle or not callable(getattr(item, "set_edit_text", None))
                or not callable(getattr(item, "text_block", None))):
            raise RuntimeError("Campo Win32 incompatível ou protegido.")
        return Campo(item.handle, item, True)
    identidade = item.element_info.runtime_id
    valor = item.iface_value
    if not identidade or valor.CurrentIsReadOnly:
        raise RuntimeError("Campo UIA sem identidade ou protegido.")
    return Campo(tuple(identidade), valor, False)


def localizar(hwnd: int, pid: int, seletor: Seletor) -> Campo | None:
    """Espera apenas por ausência ou indisponibilidade temporária do campo."""
    try:
        raiz = _raiz(seletor.backend, hwnd)
        if (raiz.handle != hwnd or raiz.process_id() != pid
                or raiz.class_name() != "BartendWindowClass"):
            raise RuntimeError("Janela principal inesperada.")
        candidatos = [item for item in raiz.descendants()
                      if item.process_id() == pid and _corresponde(item, seletor)]
        if len(candidatos) > 1:
            raise RuntimeError("Seletor ambíguo.")
        if not candidatos:
            return None
        item = candidatos[0]
        if not item.is_visible() or not item.is_enabled():
            return None
        return _abrir(item, seletor.backend)
    except RuntimeError:
        raise
    except Exception as erro:
        raise RuntimeError("Controle inacessível ou Pywinauto indisponível.") from erro
