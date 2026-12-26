"""Simulações de fila sem acessar o serviço de impressão."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.controle import Cancelado
from src.integracao_impressao import fila


@pytest.fixture
def auto(monkeypatch):
    relogio = SimpleNamespace(agora=10.0)

    def esperar(segundos):
        relogio.agora += segundos

    monkeypatch.setattr(fila, "time", SimpleNamespace(monotonic=lambda: relogio.agora))
    spool = Mock()
    spool.GetPrinter.return_value = {"Status": 0}
    spool.EnumJobs.return_value = []
    tempos = dict(apos_enviar=1, segundos_por_etiqueta=0.5, intervalo_fila=1, limite_fila=8)
    return SimpleNamespace(
        cfg=dict(impressora="Simulada", tempos=tempos), spool=spool,
        checkpoint=Mock(), esperar=Mock(side_effect=esperar), pg=Mock(),
    )


def trabalho(numero=17, status=16):
    return {"JobId": numero, "Status": status}


def test_fila_ocupada_nao_remove_trabalhos(auto):
    auto.spool.EnumJobs.return_value = [trabalho()]
    with pytest.raises(RuntimeError, match="Há trabalhos"):
        fila.exigir_fila_vazia(auto)
    auto.spool.OpenPrinter.assert_called_once_with("Simulada")
    auto.spool.ClosePrinter.assert_called_once_with(auto.spool.OpenPrinter.return_value)
    auto.spool.SetJob.assert_not_called()
    auto.spool.SetPrinter.assert_not_called()


@pytest.mark.parametrize("estado", [1, 2, 8, 16, 128, 0x100000])
def test_impressora_pausada_ou_em_erro_mesmo_sem_trabalhos(auto, estado):
    auto.spool.GetPrinter.return_value = {"Status": estado}
    with pytest.raises(RuntimeError, match="Impressora pausada"):
        fila.exigir_fila_vazia(auto)
    auto.spool.ClosePrinter.assert_called_once()


def test_trabalho_rapido_respeita_janela_minima(auto):
    auto.spool.EnumJobs.side_effect = [[], [trabalho()], [], []]
    fila.exigir_fila_vazia(auto)
    fila.aguardar_fila(auto, 2, 10)
    assert auto.esperar.call_count == 2
    assert auto.spool.ClosePrinter.call_count == 4
    assert auto.pg.failSafeCheck.call_count == 3


@pytest.mark.parametrize("trabalhos", [
    [[], [], []],
    [[trabalho()], [trabalho(18)]],
    [[{"Status": 16}]],
])
def test_nao_observado_ou_ambiguo(auto, trabalhos):
    auto.spool.EnumJobs.side_effect = trabalhos
    with pytest.raises(fila.EnvioIncerto) as erro:
        fila.aguardar_fila(auto, 2, 10)
    assert erro.value.__cause__ is None


@pytest.mark.parametrize("estado", [1, 2, 4, 32, 64, 256, 512, 1024])
def test_erro_trabalho(auto, estado):
    auto.spool.EnumJobs.return_value = [trabalho(status=estado)]
    with pytest.raises(fila.EnvioIncerto, match="Trabalho com erro"):
        fila.aguardar_fila(auto, 2, 10)
    auto.spool.ClosePrinter.assert_called_once()


def test_timeout(auto):
    auto.spool.EnumJobs.return_value = [trabalho()]
    with pytest.raises(fila.PrazoFila):
        fila.aguardar_fila(auto, 2, 10)
    assert auto.esperar.call_count == 8


@pytest.mark.parametrize("metodo", ["GetPrinter", "EnumJobs"])
def test_falha_fecha_handle(auto, metodo):
    getattr(auto.spool, metodo).side_effect = OSError("sem comunicação")
    with pytest.raises(fila.EnvioIncerto, match="sem comunicação"):
        fila.aguardar_fila(auto, 2, 10)
    auto.spool.ClosePrinter.assert_called_once()


def test_cancelamento_antes_e_depois_do_envio(auto):
    auto.checkpoint.side_effect = Cancelado()
    with pytest.raises(Cancelado):
        fila.exigir_fila_vazia(auto)
    auto.spool.OpenPrinter.assert_not_called()
    auto.checkpoint.side_effect = None
    auto.esperar.side_effect = Cancelado()
    with pytest.raises(fila.EnvioIncerto) as erro:
        fila.aguardar_fila(auto, 2, 10)
    assert isinstance(erro.value.__cause__, Cancelado)
    auto.spool.ClosePrinter.assert_called_once()


def test_outro_documento_nao_e_atribuido_ao_lote(auto):
    auto.cfg["modelo_btw"] = "Exemplo.btw"
    auto.spool.EnumJobs.side_effect = [[dict(trabalho(), pDocument="Outro.btw")], [], []]
    with pytest.raises(fila.EnvioIncerto, match="outro documento"):
        fila.aguardar_fila(auto, 2, 10)


def test_trabalho_some_entre_consultas(auto):
    auto.spool.GetPrinter.return_value = {"Status": 0, "cJobs": 1}
    with pytest.raises(fila.EnvioIncerto, match="entre consultas"):
        fila.aguardar_fila(auto, 2, 10)
    auto.spool.ClosePrinter.assert_called_once()
