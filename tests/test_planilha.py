from pathlib import Path
import pytest
from openpyxl import Workbook
from lume.planilha import ler_produtos

COLUNAS = {'nome':'Nome', 'codigo':'Codigo_Barras', 'quantidade':'Quantidade'}


def montar(tmp_path: Path, linhas: list) -> Path:
    w = Workbook()
    s = w.active
    s.title = 'Produtos'
    s.append(list(COLUNAS.values()))
    for linha in linhas:
        s.append(linha)
    caminho = tmp_path / 'produtos.xlsx'
    w.save(caminho)
    return caminho


def ler(caminho, inicio=2, fim=None):
    return ler_produtos(caminho, 'Produtos', COLUNAS, inicio, fim, 500)


def test_zeros_e_acentos(tmp_path):
    caminho = montar(tmp_path, [('Aço', '0000250', 3)])
    p, _ = ler(caminho)
    assert (p[0].nome, p[0].codigo, p[0].quantidade) == ('Aço', '0000250', 3)


def test_intervalo_inclusivo(tmp_path):
    caminho = montar(tmp_path, [('A','01',1),('B','02',2),('C','03',3)])
    p, _ = ler(caminho, 3, 4)
    assert [x.linha for x in p] == [3,4]


def test_para_em_campo_vazio(tmp_path):
    caminho = montar(tmp_path, [('A','01',1),('B',None,2),('C','03',3)])
    p, motivo = ler(caminho)
    assert [x.linha for x in p] == [2]
    assert 'linha 3' in motivo


@pytest.mark.parametrize('linha', [('A',250,1), ('A','0250',0), ('A','0250',1.5), ('A','0250',501), ('A','abc',1)])
def test_valores_invalidos(tmp_path, linha):
    caminho = montar(tmp_path, [('Valido','01',1),linha])
    with pytest.raises(ValueError):
        ler(caminho)


def test_intervalo_invalido(tmp_path):
    caminho = montar(tmp_path, [('A','01',1)])
    with pytest.raises(ValueError):
        ler(caminho, 3, 2)
