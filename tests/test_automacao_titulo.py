"""A edição do documento marca a barra de título antes de alterar os dados."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.automacao import Automacao


MODELO = Path('Lume-teste.btw')
TITULO = f'ELGIN Special Edition BarTender UltraLite - [{MODELO.name}]'


def automacao_com_titulo(titulo: str) -> Automacao:
    auto = Automacao.__new__(Automacao)
    auto.modelo = MODELO
    auto.cfg = {'titulo_principal': 'BarTender UltraLite'}
    auto.tempos = {'retorno_ao_programa': 0.01}
    auto.hwnd, auto.pid, auto.titulo_documento = 10, 9, TITULO
    auto.gui = SimpleNamespace(GetForegroundWindow=lambda: 10)
    auto.janela_ativa = lambda: (10, 9, titulo)
    auto.checkpoint = Mock()
    auto.esperar = Mock()
    return auto


@pytest.mark.parametrize('titulo', [TITULO, TITULO.replace('.btw]', '.btw *]')])
def test_marcador_de_edicao_preserva_identidade(titulo):
    auto = automacao_com_titulo(titulo)
    auto.verificar_foco()  # O segundo cheque após clicar no nome não pode falhar.
    auto.armar()
    assert auto.titulo_documento == TITULO


def test_documento_diferente_continua_bloqueado():
    auto = automacao_com_titulo(TITULO.replace(MODELO.name, 'Outro.btw *'))
    with pytest.raises(RuntimeError, match='O documento ativo mudou'):
        auto.verificar_foco()
