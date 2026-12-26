import subprocess
import sys

import pytest

from src.historico import exclusividade, historico, iniciar, registrar
from src.planilha import Produto


@pytest.mark.parametrize('status, esperado', [
    ('pending', 'cancelled'), ('preparing', 'cancelled'),
    ('awaiting_authorization', 'cancelled'), ('opening_dialog', 'uncertain'), ('sending', 'uncertain'),
    ('awaiting_physical_confirmation', 'uncertain'), ('approved', 'approved')])
def test_recuperar(tmp_path, status, esperado):
    banco = tmp_path / 'db'
    p = Produto(2, 'Maçã', '001', 2)
    with historico(banco) as db:
        tentativa, _ = iniciar(db, 'a', 'plan', p, 'modelo', 'Printer', 'legado')
        registrar(db, tentativa, status)
    with historico(banco) as db:
        assert db.execute('SELECT status FROM tentativas').fetchone()[0] == esperado
        _, anterior = iniciar(db, 'b', 'plan', p, 'modelo', 'printer', 'hibrido')
        assert bool(anterior) == (esperado != 'cancelled')


def test_exclusao_entre_processos():
    programa = """from src.historico import exclusividade
with exclusividade():
    print('entrou')
"""
    with exclusividade():
        outro = subprocess.run([sys.executable, '-X', 'utf8', '-c', programa],
                               capture_output=True, timeout=15)
        assert outro.returncode != 0 and b'Outra opera' in outro.stderr
    with exclusividade():
        pass
