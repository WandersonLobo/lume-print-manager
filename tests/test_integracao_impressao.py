"""Controles sintéticos. Nenhuma conexão com a área de trabalho ou o spooler."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.controle import Cancelado
from src.integracao_impressao import (
    ConferenciaNecessaria, EnvioIncerto, executar_impressao,
)
from src.integracao_impressao import contexto, uia
from src.integracao_impressao.dialogo import cancelar_dialogo, confirmar_conferencia


def elemento(tipo, nome, handle=None):
    controle = Mock(handle=handle)
    controle.element_info = SimpleNamespace(
        name=nome, automation_id=nome, control_type=tipo, process_id=9,
    )
    controle.is_visible.return_value = True
    controle.is_enabled.return_value = True
    controle.filhos = []
    controle.descendants.side_effect = lambda **kwargs: controle.filhos
    return controle


@pytest.fixture
def auto(monkeypatch):
    perfil = Path(__file__).resolve().parents[1] / "config.example.json"
    cfg = json.loads(perfil.read_text(encoding="utf-8"))
    cfg.update(modelo_btw="A.btw", impressora="Virtual", pontos={
        "campo_quantidade": {"x": 1, "y": 2},
        "botao_imprimir": {"x": 3, "y": 4},
    })
    seletores = {}
    cfg["integracao"] = dict(
        impressao=dict(modo="uia", seletores=seletores, abertura_validada=True),
        timeout_controle=1,
    )
    a = SimpleNamespace(
        cfg=cfg, pid=9, hwnd=10, gui=Mock(), checkpoint=Mock(), verificar_foco=Mock(),
        spool=Mock(), principal=elemento("Window", "principal", 10), agora=0,
        titulo="BarTender UltraLite - [A.btw *]", ativo=10,
    )
    a.gui.GetWindowText.side_effect = lambda hwnd: a.titulo
    a.gui.GetAncestor.return_value = 10
    a.spool.GetPrinter.return_value = {"Status": 0}
    a.spool.EnumJobs.return_value = []
    a.janela_ativa = lambda: (a.ativo, a.pid, a.titulo if a.ativo == 10 else "modal")

    def esperar(segundos):
        a.agora += segundos

    a.esperar = esperar
    monkeypatch.setattr(contexto, "time", SimpleNamespace(monotonic=lambda: a.agora))

    def adicionar(nome, tipo, pai=None):
        seletores[nome] = dict(control_type=tipo, auto_id=nome)
        alvo = elemento(tipo, nome)
        if pai is not None:
            pai.filhos.append(alvo)
        setattr(a, nome, alvo)
        return alvo

    a.adicionar = adicionar
    modal = adicionar("janela_impressao", "Window")
    modal.handle = 11
    a.janelas = [a.principal]
    monkeypatch.setattr(uia, "_janelas", lambda pid: a.janelas)

    def abrir():
        a.ativo = 11
        a.janelas.append(modal)

    def fechar():
        a.ativo = 10
        a.janelas.remove(modal)

    def legado(fluxo, valor):
        if fluxo == "abrir_impressao":
            abrir()

    a.executar_legado = Mock(side_effect=legado)
    adicionar("abrir_impressao", "Button", a.principal).iface_invoke.Invoke.side_effect = abrir
    adicionar("cancelar", "Button", modal).iface_invoke.Invoke.side_effect = fechar
    adicionar("imprimir", "Button", modal)
    combo = adicionar("impressora", "ComboBox", modal)
    combo.selected_text.return_value = "Outra"
    combo.select.side_effect = lambda valor: setattr(combo.selected_text, "return_value", valor)
    campo = adicionar("quantidade", "Edit", modal)
    campo.set_edit_text.side_effect = lambda valor: setattr(campo.get_value, "return_value", valor)
    return a


def preparar(auto):
    executar_impressao(auto, "abrir_impressao")
    executar_impressao(auto, "quantidade", "3")


def aprovar(auto):
    confirmar_conferencia(auto, documento="A.btw", impressora="Virtual", quantidade=3)


def test_abre_configura_confere_e_envia_so_uma_vez(auto):
    preparar(auto)
    auto.abrir_impressao.iface_invoke.Invoke.assert_called_once_with()
    auto.impressora.select.assert_called_once_with("Virtual")
    auto.quantidade.set_edit_text.assert_called_once_with("3")
    auto.imprimir.iface_invoke.Invoke.assert_not_called()
    executar_impressao(auto, "imprimir")
    with pytest.raises(RuntimeError, match="Sem tentativa"):
        executar_impressao(auto, "imprimir")
    auto.imprimir.iface_invoke.Invoke.assert_called_once_with()
    assert auto.quantidade.get_value.call_count == 2
    auto.executar_legado.assert_not_called()


def test_sem_validacao_nao_aciona_abertura(auto):
    del auto.cfg["integracao"]["impressao"]["abertura_validada"]
    with pytest.raises(RuntimeError, match="validada"):
        preparar(auto)
    auto.abrir_impressao.iface_invoke.Invoke.assert_not_called()


@pytest.mark.parametrize("filtro", [{}, {"handle": 11}, {"control_type": "Button"}])
def test_seletor_inseguro(auto, filtro):
    auto.cfg["integracao"]["impressao"]["seletores"]["imprimir"] = filtro
    with pytest.raises(ValueError):
        preparar(auto)
    auto.abrir_impressao.iface_invoke.Invoke.assert_not_called()


def test_sem_controle(auto):
    auto.principal.filhos.clear()
    with pytest.raises(RuntimeError, match="indisponível"):
        preparar(auto)


def test_ambiguidade(auto):
    auto.principal.filhos.append(elemento("Button", "abrir_impressao"))
    with pytest.raises(RuntimeError, match="ambíguo"):
        preparar(auto)
    auto.abrir_impressao.iface_invoke.Invoke.assert_not_called()


def test_dialogo_errado(auto):
    auto.janela_impressao.handle = 25
    with pytest.raises(EnvioIncerto, match="fora de foco"):
        preparar(auto)
    auto.quantidade.set_edit_text.assert_not_called()


def test_modal_sem_vinculo(auto):
    auto.gui.GetAncestor.return_value = 80
    with pytest.raises(EnvioIncerto, match="não pertence"):
        preparar(auto)


def test_abertura_sem_transicao_nao_repete(auto):
    auto.abrir_impressao.iface_invoke.Invoke.side_effect = None
    with pytest.raises(EnvioIncerto) as erro:
        preparar(auto)
    assert isinstance(erro.value.__cause__, TimeoutError)
    auto.abrir_impressao.iface_invoke.Invoke.assert_called_once_with()
    auto.imprimir.iface_invoke.Invoke.assert_not_called()


@pytest.mark.parametrize("valor", ["0", "-1", "01", "501", "2.5", ""])
def test_quantidade_invalida(auto, valor):
    executar_impressao(auto, "abrir_impressao")
    with pytest.raises(ValueError):
        executar_impressao(auto, "quantidade", valor)
    auto.quantidade.set_edit_text.assert_not_called()


def test_impressora_incorreta(auto):
    auto.impressora.select.side_effect = None
    with pytest.raises(RuntimeError, match="Impressora"):
        preparar(auto)
    auto.imprimir.iface_invoke.Invoke.assert_not_called()


@pytest.mark.parametrize("mudanca", ["documento", "foco", "quantidade", "impressora",
                                      "modo", "fila", "ilegivel", "cancelado"])
def test_bloqueia_mudanca_antes_do_envio(auto, mudanca):
    preparar(auto)
    if mudanca == "documento":
        auto.titulo = "BarTender UltraLite - [B.btw]"
    elif mudanca == "foco":
        auto.ativo = 12
    elif mudanca == "quantidade":
        auto.quantidade.get_value.return_value = "4"
    elif mudanca == "impressora":
        auto.impressora.selected_text.return_value = "Outra"
    elif mudanca == "modo":
        auto.cfg["integracao"]["impressao"]["modo"] = "calibrado"
    elif mudanca == "fila":
        auto.spool.EnumJobs.return_value = [{"JobId": 1, "Status": 16}]
    elif mudanca == "ilegivel":
        auto.quantidade.get_value.return_value = None
    else:
        auto.checkpoint.side_effect = Cancelado()
    with pytest.raises(Cancelado if mudanca == "cancelado" else RuntimeError):
        executar_impressao(auto, "imprimir")
    auto.imprimir.iface_invoke.Invoke.assert_not_called()
    auto.executar_legado.assert_not_called()


def test_falha_depois_de_iniciar_nao_repete_nem_troca_adaptador(auto):
    preparar(auto)
    auto.imprimir.iface_invoke.Invoke.side_effect = OSError("falha de comunicação")
    with pytest.raises(EnvioIncerto) as erro:
        executar_impressao(auto, "imprimir")
    assert isinstance(erro.value.__cause__, OSError)
    with pytest.raises(RuntimeError, match="Sem tentativa"):
        executar_impressao(auto, "imprimir")
    auto.imprimir.iface_invoke.Invoke.assert_called_once_with()
    auto.executar_legado.assert_not_called()


def test_cancelar_sem_imprimir(auto):
    executar_impressao(auto, "abrir_impressao")
    cancelar_dialogo(auto)
    auto.cancelar.iface_invoke.Invoke.assert_called_once_with()
    auto.imprimir.iface_invoke.Invoke.assert_not_called()
    assert auto.ativo == 10


def test_calibrado_exige_conferencia(auto):
    del auto.cfg["integracao"]
    preparar(auto)
    with pytest.raises(ConferenciaNecessaria):
        executar_impressao(auto, "imprimir")
    assert auto.executar_legado.call_count == 2


def test_calibrado_delega_fluxos_originais(auto):
    del auto.cfg["integracao"]
    preparar(auto)
    aprovar(auto)
    executar_impressao(auto, "imprimir")
    assert auto.executar_legado.call_args_list == [
        call("abrir_impressao", ""), call("quantidade", "3"), call("imprimir", ""),
    ]
    with pytest.raises(RuntimeError, match="Sem tentativa"):
        executar_impressao(auto, "imprimir")


def test_calibrado_rejeita_confirmacao_divergente(auto):
    del auto.cfg["integracao"]
    preparar(auto)
    with pytest.raises(ConferenciaNecessaria):
        confirmar_conferencia(auto, documento="A.btw", impressora="Virtual", quantidade=4)
    assert auto.executar_legado.call_count == 2


def test_calibrado_rejeita_duplo_acionamento(auto):
    del auto.cfg["integracao"]
    auto.cfg["fluxos"]["imprimir"] *= 2
    with pytest.raises(ValueError, match="inseguro"):
        preparar(auto)
    auto.executar_legado.assert_not_called()


def test_calibrado_nao_clica_em_imprimir_para_preencher(auto):
    del auto.cfg["integracao"]
    auto.cfg["fluxos"]["quantidade"][0]["ponto"] = "botao_imprimir"
    with pytest.raises(ValueError, match="Ponto"):
        preparar(auto)
    auto.executar_legado.assert_not_called()


def test_alteracao_de_seletor_invalida_tentativa(auto):
    preparar(auto)
    auto.cfg["integracao"]["impressao"]["seletores"]["imprimir"]["auto_id"] = "cancelar"
    with pytest.raises(RuntimeError, match="Perfil"):
        executar_impressao(auto, "imprimir")
    auto.cancelar.iface_invoke.Invoke.assert_not_called()


def test_seletores_diferentes_mesmo_botao(auto):
    auto.cfg["integracao"]["impressao"]["seletores"]["cancelar"] = {
        "title": "imprimir", "control_type": "Button",
    }
    preparar(auto)
    with pytest.raises(RuntimeError, match="mesmo botão"):
        cancelar_dialogo(auto)
    auto.imprimir.iface_invoke.Invoke.assert_not_called()


def test_perda_de_foco_apos_envio_calibrado(auto):
    del auto.cfg["integracao"]
    preparar(auto)
    aprovar(auto)
    auto.executar_legado.side_effect = lambda *_: setattr(auto, "ativo", 77)
    with pytest.raises(EnvioIncerto):
        executar_impressao(auto, "imprimir")
    with pytest.raises(RuntimeError, match="Sem tentativa"):
        executar_impressao(auto, "imprimir")
    assert auto.executar_legado.call_count == 3
