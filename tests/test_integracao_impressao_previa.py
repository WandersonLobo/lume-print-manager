"""Transições sintéticas da prévia nativa."""
from unittest.mock import Mock

import pytest

from src.integracao_impressao import abrir_previa, executar_impressao, fechar_previa
from test_integracao_impressao import auto, elemento


@pytest.fixture
def previa(auto):
    auto.cfg["integracao"]["previa"] = {"habilitada": True}
    auto.armar = Mock()
    abrir = auto.adicionar("abrir_previa", "Button", auto.principal)
    fechar = auto.adicionar("fechar_previa", "Button")
    indicador = auto.adicionar("estado_previa", "Pane")

    def mostrar():
        auto.principal.filhos.extend([indicador, fechar])

    def ocultar():
        auto.principal.filhos.remove(indicador)
        auto.principal.filhos.remove(fechar)

    abrir.iface_invoke.Invoke.side_effect = mostrar
    fechar.iface_invoke.Invoke.side_effect = ocultar
    return auto


def test_transicao_na_janela_principal(previa):
    abrir_previa(previa)
    previa.abrir_previa.iface_invoke.Invoke.assert_called_once_with()
    with pytest.raises(RuntimeError, match="prévia"):
        executar_impressao(previa, "abrir_impressao")
    fechar_previa(previa)
    previa.fechar_previa.iface_invoke.Invoke.assert_called_once_with()
    previa.armar.assert_called_once_with()
    previa.imprimir.iface_invoke.Invoke.assert_not_called()


def test_previa_em_janela_auxiliar(previa):
    janela = elemento("Window", "auxiliar", 12)
    janela.filhos = [previa.estado_previa, previa.fechar_previa]

    def exibir():
        previa.janelas.append(janela)
        previa.ativo = 12

    def sair():
        previa.janelas.remove(janela)
        previa.ativo = 10

    previa.abrir_previa.iface_invoke.Invoke.side_effect = exibir
    previa.fechar_previa.iface_invoke.Invoke.side_effect = sair
    abrir_previa(previa)
    fechar_previa(previa)
    previa.armar.assert_called_once_with()


def test_previa_indisponivel(previa):
    previa.principal.filhos.remove(previa.abrir_previa)
    with pytest.raises(RuntimeError, match="indisponível"):
        abrir_previa(previa)
    previa.executar_legado.assert_not_called()


def test_previa_desabilitada(previa):
    previa.cfg["integracao"]["previa"]["habilitada"] = False
    with pytest.raises(RuntimeError, match="desabilitada"):
        abrir_previa(previa)
    previa.abrir_previa.iface_invoke.Invoke.assert_not_called()


def test_previa_sem_mudanca_de_estado(previa):
    previa.abrir_previa.iface_invoke.Invoke.side_effect = None
    with pytest.raises(TimeoutError):
        abrir_previa(previa)
    previa.abrir_previa.iface_invoke.Invoke.assert_called_once_with()
    with pytest.raises(RuntimeError, match="prévia"):
        executar_impressao(previa, "abrir_impressao")


def test_previa_nao_fecha(previa):
    abrir_previa(previa)
    previa.fechar_previa.iface_invoke.Invoke.side_effect = None
    with pytest.raises(TimeoutError):
        fechar_previa(previa)
    previa.armar.assert_not_called()


def test_previa_volta_para_outro_documento(previa):
    abrir_previa(previa)
    previa.fechar_previa.iface_invoke.Invoke.side_effect = lambda: setattr(
        previa, "titulo", "BarTender UltraLite - [B.btw]",
    )
    with pytest.raises(RuntimeError, match="documento ativo mudou"):
        fechar_previa(previa)
    previa.armar.assert_not_called()
