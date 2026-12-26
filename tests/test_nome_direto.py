"""O preenchimento direto do nome só pode substituir o texto existente."""
import ctypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import automacao


def test_nome_direto_nao_seleciona_o_canvas(monkeypatch):
    auto = automacao.Automacao.__new__(automacao.Automacao)
    ponto = {'x': 30, 'y': 40}
    auto.cfg = {'fluxos': {'nome': [{'acao': 'clique', 'ponto': 'campo_nome_direto'},
                                     {'acao': 'preencher'}]},
                'pontos': {'campo_nome_direto': ponto}}
    auto.gui = Mock()
    auto.gui.GetAncestor.return_value = 10
    auto.gui.GetForegroundWindow.return_value = 10
    auto.proc = Mock()
    auto.hwnd = 10
    auto.pg = Mock()
    auto.clip = Mock()
    auto.verificar_foco = Mock()
    auto.esperar = Mock()
    validar = Mock()
    monkeypatch.setattr(automacao, '_exigir_editor_nome_selecionado', validar)

    auto.executar_legado('nome', 'Teste Lume')

    validar.assert_called_once_with(auto.gui, auto.proc, 10, ponto)
    auto.pg.hotkey.assert_called_once_with('ctrl', 'v')
    auto.clip.copy.assert_called_once_with('Teste Lume')

    auto.pg.reset_mock()
    validar.side_effect = RuntimeError('Editor do nome sem foco.')
    with pytest.raises(RuntimeError, match='sem foco'):
        auto.executar_legado('nome', 'Teste Lume')
    auto.pg.hotkey.assert_not_called()


@pytest.mark.parametrize('classe,selecao,esperado', [
    ('RichEdit20W', (0, 23), None),
    ('Canvas', (0, 23), 'sem foco'),
    ('RichEdit20W', (2, 23), 'não está selecionado'),
])
def test_editor_direto_exige_foco_e_selecao(monkeypatch, classe, selecao, esperado):
    def get_info(_thread, ponteiro):
        ctypes.cast(ponteiro, ctypes.POINTER(automacao._GuiThreadInfo)).contents.hwndFocus = 42
        return 1

    monkeypatch.setattr(automacao.ctypes, 'windll',
                        SimpleNamespace(user32=SimpleNamespace(GetGUIThreadInfo=get_info)))
    gui = Mock()
    gui.GetClassName.return_value = classe
    gui.GetWindowRect.return_value = (20, 30, 100, 80)
    gui.SendMessage.side_effect = lambda _hwnd, mensagem, *_: (
        selecao[0] | (selecao[1] << 16) if mensagem == 0x00B0 else 22)
    proc = Mock()
    proc.GetWindowThreadProcessId.return_value = (7, 8)
    chamada = lambda: automacao._exigir_editor_nome_selecionado(
        gui, proc, 10, {'x': 30, 'y': 40})

    if esperado:
        with pytest.raises(RuntimeError, match=esperado):
            chamada()
    else:
        chamada()
