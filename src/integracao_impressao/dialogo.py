"""Ciclo de uma tentativa de impressão no BarTender."""
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from . import uia
from .contexto import Documento, aguardar
from .fila import EnvioIncerto, exigir_fila_vazia


class ConferenciaNecessaria(RuntimeError):
    """Não há evidência suficiente para autorizar o lote."""


def _modo(auto: Any) -> str:
    modo = auto.cfg.get("integracao", {}).get("impressao", {}).get("modo", "calibrado")
    if modo not in ("calibrado", "uia"):
        raise ValueError("Modo de impressão inválido.")
    return modo


def _perfil(auto: Any, modo: str) -> tuple:
    if modo == "uia":
        return (auto.cfg["integracao"]["impressao"],)
    return auto.cfg["fluxos"], auto.cfg["pontos"]


def _validar_perfil(auto: Any, modo: str) -> None:
    if modo == "calibrado":
        # O executor legado percorre TODOS os passos, inclusive cliques duplicados.
        fluxos = auto.cfg["fluxos"]
        for nome, acoes in (("abrir_impressao", ["atalho"]),
                            ("quantidade", ["clique", "preencher"]),
                            ("imprimir", ["clique"])):
            passos = [p for p in fluxos[nome] if p["acao"] != "esperar"]
            if [p["acao"] for p in passos] != acoes:
                raise ValueError(f"Fluxo calibrado inseguro para {nome}.")
            if nome == "abrir_impressao" and passos[0]["teclas"] != ["ctrl", "p"]:
                raise ValueError("Atalho de abertura diferente da calibração prevista.")
            if nome != "abrir_impressao":
                ponto = "campo_quantidade" if nome == "quantidade" else "botao_imprimir"
                if passos[0].get("ponto") != ponto:
                    raise ValueError(f"Ponto de calibração incorreto para {nome}.")
        campo = auto.cfg["pontos"]["campo_quantidade"]
        botao = auto.cfg["pontos"]["botao_imprimir"]
        if (campo["x"], campo["y"]) == (botao["x"], botao["y"]):
            raise ValueError("Quantidade e impressão usam o mesmo ponto.")
        return
    perfil = auto.cfg["integracao"]["impressao"]
    if perfil.get("abertura_validada") is not True:
        raise RuntimeError("A abertura do diálogo ainda não foi validada sem envio.")
    uia.seletor(auto, "janela_impressao", "Window")
    uia.seletor(auto, "impressora", "ComboBox")
    uia.seletor(auto, "quantidade", "Edit")
    botoes = [uia.seletor(auto, nome, "Button") for nome in
              ("abrir_impressao", "imprimir", "cancelar")]
    if len({tuple(sorted(b.items())) for b in botoes}) != len(botoes):
        raise ValueError("Abertura, impressão e cancelamento exigem seletores distintos.")


@dataclass
class Tentativa:
    documento: Documento
    modo: str
    impressora: str
    janela: tuple[int, str]
    perfil: tuple
    quantidade: str = ""
    conferida: bool = False

    def verificar(self, auto: Any) -> None:
        """Revalida o destino e o foco antes de cada alteração."""
        if self.modo != _modo(auto) or self.impressora != auto.cfg["impressora"]:
            raise RuntimeError("Modo ou impressora mudou durante a tentativa.")
        if self.perfil != _perfil(auto, self.modo):
            raise RuntimeError("Perfil de impressão alterado durante a tentativa.")
        if self.documento.ativa(auto) != self.janela:
            raise RuntimeError("O diálogo de impressão perdeu o foco ou mudou.")

    def raiz(self, auto: Any) -> Any:
        self.verificar(auto)
        alvo = uia.dialogo(auto)
        if alvo is None or alvo.handle != self.janela[0]:
            raise RuntimeError("Diálogo de impressão incorreto.")
        return alvo

    def conferir_valores(self, auto: Any) -> None:
        raiz = self.raiz(auto)
        selecionada = uia.controle(auto, raiz, "impressora", "ComboBox").selected_text()
        copias = uia.controle(auto, raiz, "quantidade", "Edit").get_value()
        if not selecionada or not copias:
            raise ConferenciaNecessaria("Leitura UIA indisponível. Confira manualmente e interrompa.")
        if selecionada != self.impressora:
            raise RuntimeError("Impressora selecionada incorreta.")
        if copias != self.quantidade:
            raise RuntimeError("Quantidade diferente da solicitada.")


def _abrir(auto: Any) -> Tentativa:
    modo = _modo(auto)
    _validar_perfil(auto, modo)
    perfil = deepcopy(_perfil(auto, modo))
    documento = Documento.capturar(auto)
    nome = auto.cfg["impressora"]
    if not nome.strip():
        raise ValueError("Impressora não configurada.")
    if modo == "uia":
        if uia.dialogo(auto) is not None:
            raise RuntimeError("Já existe um diálogo de impressão.")
        principal = uia.janela(documento.pid, documento.hwnd)
        abrir = uia.controle(auto, principal, "abrir_impressao", "Button").iface_invoke.Invoke
    else:
        executar = auto.executar_legado

        def abrir() -> None:
            executar("abrir_impressao", "")

    def identificar() -> tuple[int, str] | None:
        atual = documento.ativa(auto)
        if atual[0] == documento.hwnd:
            return None
        if modo == "uia":
            raiz = uia.dialogo(auto)
            if raiz is None:
                return None
            if raiz.handle != atual[0]:
                raise RuntimeError("Diálogo de impressão fora de foco.")
        else:
            auto.verificar_foco(auto.cfg["pontos"]["campo_quantidade"])
        return atual

    documento.exigir_principal(auto)
    try:
        abrir()
        janela = aguardar(auto, identificar, "o diálogo de impressão")
    except Exception as erro:
        raise EnvioIncerto(f"Abertura não confirmada. Verifique se houve envio. {erro}") from erro
    return Tentativa(documento, modo, nome, janela, perfil)


def _preencher(auto: Any, tentativa: Tentativa, valor: str) -> None:
    if (not valor.isascii() or not valor.isdecimal() or valor.startswith("0")
            or int(valor) > auto.cfg["max_copias_por_produto"]):
        raise ValueError("Quantidade inválida ou acima do limite.")
    tentativa.verificar(auto)
    tentativa.quantidade = valor
    if tentativa.modo == "calibrado":
        auto.executar_legado("quantidade", valor)
    else:
        combo = uia.controle(auto, tentativa.raiz(auto), "impressora", "ComboBox")
        if combo.selected_text() != tentativa.impressora:
            tentativa.verificar(auto)
            combo.select(tentativa.impressora)
        campo = uia.controle(auto, tentativa.raiz(auto), "quantidade", "Edit")
        tentativa.verificar(auto)
        campo.set_edit_text(valor)
        tentativa.conferir_valores(auto)
    tentativa.verificar(auto)


def _retirar(auto: Any) -> Tentativa:
    # Retirar antes de qualquer chamada externa impede reutilização após exceção.
    tentativa = vars(auto).pop("_tentativa_impressao", None)
    if tentativa is None:
        raise RuntimeError("Sem tentativa aberta. Não repita o envio.")
    return tentativa


def confirmar_conferencia(auto: Any, *, documento: str, impressora: str, quantidade: int) -> None:
    """Registra uma aprovação humana explícita para o diálogo calibrado corrente.

    Args:
        auto: Contexto da tentativa, com o diálogo novamente em foco.
        documento: Modelo BTW conferido pelo operador.
        impressora: Nome confirmado pelo operador.
        quantidade: Número de cópias confirmado pelo operador.
    """
    tentativa = _retirar(auto)
    tentativa.verificar(auto)
    if (tentativa.modo != "calibrado" or documento != tentativa.documento.modelo
            or impressora != tentativa.impressora or str(quantidade) != tentativa.quantidade):
        raise ConferenciaNecessaria("Conferência não corresponde à tentativa calibrada.")
    tentativa.conferida = True
    auto._tentativa_impressao = tentativa


def _botao(auto: Any, tentativa: Tentativa, nome: str) -> Any:
    raiz = tentativa.raiz(auto)
    enviar = uia.controle(auto, raiz, "imprimir", "Button")
    cancelar = uia.controle(auto, raiz, "cancelar", "Button")
    if enviar == cancelar:
        raise RuntimeError("Confirmação e cancelamento apontam para o mesmo controle.")
    return enviar if nome == "imprimir" else cancelar


def cancelar_dialogo(auto: Any) -> None:
    """Cancela explicitamente um diálogo UIA ainda não enviado."""
    tentativa = _retirar(auto)
    if tentativa.modo != "uia":
        raise RuntimeError("Cancele o diálogo calibrado manualmente.")
    cancelar = _botao(auto, tentativa, "cancelar").iface_invoke.Invoke
    tentativa.verificar(auto)
    cancelar()

    def fechado() -> bool | None:
        if tentativa.documento.ativa(auto)[0] == tentativa.documento.hwnd and uia.dialogo(auto) is None:
            return True
        return None

    aguardar(auto, fechado, "o cancelamento")


def _enviar(auto: Any, tentativa: Tentativa) -> None:
    tentativa.verificar(auto)
    _validar_perfil(auto, tentativa.modo)
    if not tentativa.quantidade:
        raise RuntimeError("Quantidade ainda não configurada.")
    if tentativa.modo == "calibrado" and not tentativa.conferida:
        raise ConferenciaNecessaria(
            "Modo calibrado sem leitura automática. Exija aprovação humana do documento, "
            "impressora e quantidade antes de imprimir."
        )
    exigir_fila_vazia(auto)
    if tentativa.modo == "uia":
        enviar = _botao(auto, tentativa, "imprimir").iface_invoke.Invoke
        tentativa.conferir_valores(auto)
    else:
        executar = auto.executar_legado

        def enviar() -> None:
            executar("imprimir", "")

    tentativa.verificar(auto)
    try:
        enviar()
        ativa = tentativa.documento.ativa(auto)
        if ativa[0] != tentativa.documento.hwnd and ativa != tentativa.janela:
            raise RuntimeError("Janela inesperada após o comando de impressão.")
    except Exception as erro:
        raise EnvioIncerto("Falha após iniciar o envio. Não reenvie automaticamente.") from erro


def executar_impressao(auto: Any, fluxo: str, valor: str = "") -> None:
    """Executa um passo de uma única tentativa, sem repetir ou trocar de adaptador.

    Args:
        auto: Contexto armado pelo orquestrador, exclusivo deste lote.
        fluxo: abrir_impressao, quantidade ou imprimir, nesta ordem.
        valor: Cópias em decimal apenas no passo quantidade.
    """
    if "_previa_nativa" in vars(auto):
        raise RuntimeError("Existe uma prévia aberta ou sem fechamento confirmado.")
    if fluxo == "abrir_impressao":
        if vars(auto).pop("_tentativa_impressao", None) is not None:
            raise RuntimeError("Já havia uma tentativa aberta. Confira o diálogo.")
        auto._tentativa_impressao = _abrir(auto)
    elif fluxo == "quantidade":
        tentativa = _retirar(auto)
        if tentativa.quantidade:
            raise RuntimeError("Quantidade já configurada.")
        _preencher(auto, tentativa, valor)
        auto._tentativa_impressao = tentativa
    elif fluxo == "imprimir":
        _enviar(auto, _retirar(auto))
    else:
        raise ValueError("Fluxo de impressão desconhecido.")
