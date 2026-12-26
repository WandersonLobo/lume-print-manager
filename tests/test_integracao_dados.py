"""Simulações isoladas, sem acesso ao desktop."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import integracao_dados as dados
from src.integracao_dados import controles


@pytest.fixture
def ambiente(monkeypatch):
    seletores = {
        chave: dict(control_type="Edit", title=chave, auto_id=chave, class_name="Teste")
        for chave in ("nome", "codigo")
    }
    edicao = dict(nome="uia", codigo="uia", seletores=seletores)
    cfg = dict(modelo_btw="teste.btw", titulo_principal="BarTender",
               integracao=dict(modo="hibrido", edicao=edicao, timeout_controle=0.25))
    auto = Mock(hwnd=11, pid=22, cfg=cfg)
    auto.janela_ativa.return_value = (11, 22, "BarTender [teste.btw*]")
    raiz = Mock(handle=11)
    raiz.class_name.return_value = "BartendWindowClass"
    raiz.process_id.return_value = 22
    item = Mock(handle=33)
    item.process_id.return_value = 22
    item.element_info = SimpleNamespace(name="nome", automation_id="nome",
                                        control_type="Edit", class_name="Teste",
                                        runtime_id=(1, 2), control_id=77)
    valor = item.iface_value
    valor.CurrentIsReadOnly = False
    valor.SetValue.side_effect = lambda texto: setattr(valor, "CurrentValue", texto)
    raiz.descendants.return_value = [item]
    fabrica = Mock(return_value=raiz)
    monkeypatch.setattr(controles, "_raiz", fabrica)
    tempo = [0.0]
    monkeypatch.setattr(dados, "monotonic", lambda: tempo[0])

    def esperar(segundos):
        tempo[0] += segundos

    auto.esperar.side_effect = esperar
    return SimpleNamespace(auto=auto, raiz=raiz, item=item, valor=valor, edicao=edicao,
                           fabrica=fabrica, tempo=tempo)


@pytest.mark.parametrize("fluxo,texto", [("nome", "Açúcar São João"), ("codigo", "000078")])
def test_escrita_literal_apos_espera(ambiente, fluxo, texto):
    a = ambiente
    a.item.element_info.name = a.item.element_info.automation_id = fluxo
    a.raiz.descendants.side_effect = [[], [a.item], [a.item]]
    dados.executar_dados(a.auto, fluxo, texto)
    a.auto.esperar.assert_called_once()
    a.valor.SetValue.assert_called_once_with(texto)
    a.fabrica.assert_called_with("uia", 11)
    a.auto.executar_legado.assert_not_called()


def test_win32_explicito(ambiente):
    a = ambiente
    a.edicao.update(codigo="calibrado", seletores={
        "nome": dict(backend="win32", class_name="Teste", control_id=77)})
    a.item.has_style.return_value = False
    a.item.friendly_class_name.return_value = "Edit"
    a.item.text_block.return_value = "Café"
    dados.executar_dados(a.auto, "nome", "Café")
    a.fabrica.assert_called_with("win32", 11)
    a.item.set_edit_text.assert_called_once_with("Café")
    a.item.text_block.assert_called_once()


@pytest.mark.parametrize("modo", ["ausente", "legado", "hibrido"])
def test_delegacao(ambiente, modo):
    a = ambiente
    if modo == "ausente":
        del a.auto.cfg["integracao"]
    else:
        a.auto.cfg["integracao"]["modo"] = modo
        if modo == "hibrido":
            a.edicao["codigo"] = "calibrado"
    dados.executar_dados(a.auto, "codigo", "001")
    a.auto.executar_legado.assert_called_once_with("codigo", "001")
    a.fabrica.assert_not_called()


@pytest.mark.parametrize("caso", ["ausente", "outro_pid", "desabilitado", "outro_id"])
def test_timeout(ambiente, caso):
    a = ambiente
    if caso == "ausente":
        a.raiz.descendants.return_value = []
    elif caso == "outro_pid":
        a.item.process_id.return_value = 99
    elif caso == "desabilitado":
        a.item.is_enabled.return_value = False
    else:
        a.item.element_info.automation_id = "outro"
    with pytest.raises(TimeoutError):
        dados.executar_dados(a.auto, "nome", "X")
    assert a.tempo[0] == 0.25
    a.valor.SetValue.assert_not_called()
    a.auto.executar_legado.assert_not_called()


@pytest.mark.parametrize("caso", ["documento", "foco", "processo", "ambiguo", "protegido",
                                  "inacessivel", "classe"])
def test_bloqueia_antes_da_escrita(ambiente, caso):
    a = ambiente
    if caso == "documento":
        a.auto.janela_ativa.return_value = (11, 22, "BarTender [outroteste.btw]")
    elif caso == "foco":
        ok = a.auto.janela_ativa.return_value
        a.auto.janela_ativa.side_effect = [ok, ok, (99, 22, ok[2])]
    elif caso == "processo":
        a.raiz.process_id.return_value = 99
    elif caso == "ambiguo":
        a.raiz.descendants.return_value = [a.item, a.item]
    elif caso == "protegido":
        a.valor.CurrentIsReadOnly = True
    elif caso == "inacessivel":
        a.raiz.descendants.side_effect = OSError()
    else:
        a.raiz.class_name.return_value = "Outra"
    with pytest.raises(RuntimeError):
        dados.executar_dados(a.auto, "nome", "X")
    a.valor.SetValue.assert_not_called()
    a.auto.executar_legado.assert_not_called()


def test_cancelamento(ambiente):
    a = ambiente
    a.raiz.descendants.return_value = []
    a.auto.checkpoint.side_effect = [None, None, None, InterruptedError()]
    with pytest.raises(InterruptedError):
        dados.executar_dados(a.auto, "nome", "X")
    a.auto.esperar.assert_called_once()
    a.valor.SetValue.assert_not_called()
    a.auto.executar_legado.assert_not_called()


@pytest.mark.parametrize("caso", ["divergencia", "sem_leitura", "parcial", "substituido"])
def test_sem_repeticao_apos_escrita(ambiente, caso):
    a = ambiente

    def escrever(texto):
        a.valor.CurrentValue = {"divergencia": "1", "sem_leitura": None}.get(caso, texto)
        if caso == "parcial":
            raise OSError()
        if caso == "substituido":
            a.item.element_info.runtime_id = (2, 3)

    a.valor.SetValue.side_effect = escrever
    with pytest.raises(RuntimeError):
        dados.executar_dados(a.auto, "nome", "001")
    a.valor.SetValue.assert_called_once_with("001")
    a.auto.executar_legado.assert_not_called()


@pytest.mark.parametrize("seletor", [None, {}, {"control_type": "Edit"},
                                     {"control_type": "Button", "title": "nome"},
                                     {"control_type": "Edit", "title": "codigo"},
                                     {"control_type": "Edit", "auto_id": "x", "index": 1}])
def test_seletor_inseguro(ambiente, seletor):
    a = ambiente
    a.edicao["seletores"]["nome"] = seletor
    with pytest.raises(ValueError):
        dados.executar_dados(a.auto, "nome", "X")
    a.fabrica.assert_not_called()
    a.auto.executar_legado.assert_not_called()


@pytest.mark.parametrize("config", [{}, None, {"modo": "hibrido"}, {"modo": "outro"}])
def test_configuracao_incompleta_nao_aciona_legado(ambiente, config):
    a = ambiente
    a.auto.cfg["integracao"] = config
    with pytest.raises(ValueError):
        dados.executar_dados(a.auto, "nome", "X")
    a.auto.executar_legado.assert_not_called()
    a.fabrica.assert_not_called()
