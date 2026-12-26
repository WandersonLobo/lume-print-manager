import json
from pathlib import Path
import sqlite3
import sys
from unittest.mock import Mock

import pytest

from src import controle
from src.automacao import Automacao
from src.configuracao import carregar, calibrados, integracao
from src.modelo import assinatura, copia_operacional
from src.planilha import Produto
from test_editor_controle import AutoFake, perfil_fake


@pytest.fixture
def ambiente(tmp_path):
    cfg = perfil_fake(tmp_path)
    return cfg, tmp_path / 'db', AutoFake(cfg)


def executar(ambiente, cancelar=None, produto=Produto(2, 'Café', '0001', 1)):
    cfg, banco, auto = ambiente
    sinais = controle.Controle()
    etapas = []

    def evento(tipo, valor):
        if tipo == 'aprovacao':
            etapas.append(valor[0])
            if cancelar == valor[0]:
                sinais.cancelar.set()
            else:
                sinais.aprovar.set()

    resultado = controle.imprimir([produto], cfg, sinais, evento, lambda _: auto, banco=banco)
    return resultado, etapas


def estados(banco):
    db = sqlite3.connect(banco)
    try:
        return db.execute('SELECT status, id, anterior FROM tentativas ORDER BY rowid').fetchall()
    finally:
        db.close()


def test_reimpressao_intencional(ambiente):
    cfg, banco, auto = ambiente
    assert executar(ambiente) == (True, ['revisao', 'autorizar', 'fisica'])
    assert executar(ambiente, 'reimpressao') == (False, ['reimpressao'])
    assert auto.enviados == 1
    assert executar(ambiente) == (True, ['reimpressao', 'revisao', 'autorizar', 'fisica'])
    a, b, c = estados(banco)
    assert b[0] == 'cancelled' and c[2] == a[1] != c[1]
    assert auto.enviados == 2


@pytest.mark.parametrize('campo', ['planilha', 'aba', 'nome', 'codigo', 'quantidade', 'linha',
                                   'impressora', 'modelo'])
def test_identidade(ambiente, campo):
    cfg, banco, auto = ambiente
    assert executar(ambiente)[0]
    valores = dict(linha=2, nome='Café', codigo='0001', quantidade=1)
    if campo in valores:
        valores[campo] = dict(linha=3, nome='Outro', codigo='001', quantidade=2)[campo]
    elif campo == 'modelo':
        Path(cfg['modelo_btw']).write_bytes(b'novo')
    else:
        cfg[campo] += '2'
    assert executar(ambiente, produto=Produto(**valores)) == (True, ['revisao', 'autorizar', 'fisica'])


@pytest.mark.parametrize('etapa', ['revisao', 'autorizar', 'fisica'])
def test_cancelamento(ambiente, etapa):
    _, banco, auto = ambiente
    assert not executar(ambiente, etapa)[0]
    assert auto.enviados == int(etapa == 'fisica')
    assert estados(banco)[0][0] == ('uncertain' if etapa == 'fisica' else 'cancelled')


def test_falha_no_clique_sem_repetir(ambiente):
    _, banco, auto = ambiente
    original = auto.executar

    def falhar(fluxo, valor=''):
        original(fluxo, valor)
        if fluxo == 'imprimir':
            assert estados(banco)[0][0] == 'sending'
            raise RuntimeError('erro no clique')

    auto.executar = falhar
    assert executar(ambiente) == (False, ['revisao', 'autorizar'])
    assert estados(banco)[0][0] == 'uncertain'
    assert executar(ambiente, 'reimpressao') == (False, ['reimpressao'])
    assert auto.enviados == 1


def test_falha_real_sqlite(ambiente):
    _, banco, auto = ambiente
    def impedir(_):
        db = sqlite3.connect(banco)
        try:
            db.execute("""CREATE TRIGGER falhar BEFORE UPDATE ON tentativas
                WHEN NEW.status='sending' BEGIN SELECT RAISE(ABORT, 'falha'); END""")
        finally:
            db.close()
    auto.revalidar = impedir
    assert not executar(ambiente)[0]
    assert auto.enviados == 0 and estados(banco)[0][0] == 'failed'


def test_preparacao_alterada(ambiente):
    _, banco, auto = ambiente
    auto.revalidar = Mock(side_effect=RuntimeError('foco mudou'))
    assert not executar(ambiente)[0]
    assert auto.enviados == 0 and estados(banco)[0][0] == 'failed'


def test_copia(ambiente):
    modelo = Path(ambiente[0]['modelo_btw'])
    digest = assinatura(modelo)
    copia = copia_operacional(modelo, digest)
    assert copia.parent == modelo.parent and copia.read_bytes() == modelo.read_bytes()
    copia.write_bytes(b'edicao')
    assert assinatura(modelo) == digest


def test_perfil_legado(tmp_path):
    exemplo = json.loads(Path('config.example.json').read_text(encoding='utf8'))
    exemplo.pop('integracao')
    exemplo['pontos'] = {'ok_codigo': {'x': 12}}
    caminho = tmp_path / 'perfil.json'
    caminho.write_text(json.dumps(exemplo))
    cfg = carregar(caminho)
    assert cfg['pontos'] == exemplo['pontos']
    assert cfg['integracao']['modo'] == 'legado'
    assert len(calibrados(cfg)) == 5
    cfg['integracao'].update(modo='hibrido', impressao={'modo':'uia'}, edicao={'codigo':'uia'})
    assert calibrados(cfg) == ['nome']


def simular_windows(monkeypatch):
    for nome in ('pyautogui', 'pyperclip', 'win32gui', 'win32process', 'win32print'):
        monkeypatch.setitem(sys.modules, nome, Mock())


def test_modulos_ausentes(ambiente, monkeypatch):
    cfg = ambiente[0]
    simular_windows(monkeypatch)
    integracao(cfg)['modo'] = 'hibrido'
    for nome in ('integracao_dados', 'integracao_impressao'):
        monkeypatch.delattr('src.' + nome, raising=False)
        monkeypatch.setitem(sys.modules, 'src.' + nome, None)
    with pytest.raises(RuntimeError, match='híbrido'):
        Automacao(cfg)


def test_encaminhamento(ambiente, monkeypatch):
    cfg = ambiente[0]
    simular_windows(monkeypatch)
    cfg['tempos']['entre_acoes'] = 0
    integracao(cfg).update(modo='hibrido', edicao={'codigo':'uia', 'nome':'uia'},
                           impressao={'modo':'uia'})
    dados, motor = Mock(), Mock()
    monkeypatch.setattr('src.integracao_dados', dados, raising=False)
    monkeypatch.setattr('src.integracao_impressao', motor, raising=False)
    auto = Automacao(cfg)
    auto.executar('codigo', '0001')
    dados.executar_dados.assert_called_once_with(auto, 'codigo', '0001')
    auto.executar('quantidade', '2')
    motor.executar_impressao.assert_called_once_with(auto, 'quantidade', '2')
    auto.exigir_fila_vazia()
    motor.exigir_fila_vazia.assert_called_once_with(auto)
    auto.aguardar_fila(2, 1.5)
    motor.aguardar_fila.assert_called_once_with(auto, 2, 1.5)
    auto.motor = None
    auto.executar_legado = Mock()
    auto.executar('nome', 'Café')
    auto.executar_legado.assert_called_once_with('nome', 'Café')


def test_previa(ambiente):
    cfg, _, auto = ambiente
    integracao(cfg)['modo'] = 'hibrido'
    auto.motor = Mock(EnvioIncerto=RuntimeError)
    auto.janela_ativa = Mock(return_value=(23, 42, 'Prévia'))
    auto.retomar_janela = Mock()
    auto.confirmar_conferencia = Mock()
    assert executar(ambiente)[0]
    auto.retomar_janela.assert_called_once_with(23)
    auto.motor.abrir_previa.assert_called_once_with(auto)
    auto.motor.fechar_previa.assert_called_once_with(auto)


def test_vinculo_antigo_e_alteracao(ambiente, tmp_path, monkeypatch):
    from src.modelo import vincular_perfil
    from src.configuracao import salvar
    cfg = carregar(Path('config.example.json'))
    modelo = Path(ambiente[0]['modelo_btw'])
    cfg.update(modelo_btw=str(modelo), modelo_calibrado=str(modelo), pontos={'valido': {}})
    perfil = tmp_path / 'perfil.json'
    salvar(perfil, cfg)
    vincular_perfil(cfg, perfil)
    assert carregar(perfil)['pontos'] == {'valido': {}}
    assert carregar(perfil)['modelo_sha256'] == assinatura(modelo)
    modelo.write_bytes(b'mudou')
    simular_windows(monkeypatch)
    with pytest.raises(ValueError, match='Calibre'):
        Automacao(carregar(perfil))


def test_inicio_sem_planilha(tmp_path, monkeypatch):
    import tkinter as tk
    from src.configuracao import preparar_perfil
    from src.interface import Aplicativo
    monkeypatch.setitem(sys.modules, 'win32print', Mock(EnumPrinters=Mock(return_value=[])))
    preparar_perfil(tmp_path)
    raiz = tk.Tk()
    raiz.withdraw()
    try:
        app = Aplicativo(raiz, tmp_path)
        assert app.editor is None and app.modo.get() == 'legado'
        app.bloquear(True)
        assert app.lista.instate(['disabled'])
        app.bloquear(False)
        assert app.lista.instate(['readonly'])
    finally:
        raiz.destroy()


def test_dialogo_trocado_na_fila(ambiente):
    _, banco, auto = ambiente
    auto.preparar_validacao = Mock(side_effect=[1, 2])
    assert not executar(ambiente)[0]
    assert estados(banco)[0][0] == 'failed' and auto.enviados == 0


def test_simulacao_cli(tmp_path, monkeypatch, capsys):
    from openpyxl import Workbook
    import main
    cfg = tmp_path / 'perfil.json'
    cfg.write_bytes(Path('config.example.json').read_bytes())
    wb = Workbook()
    wb.active.title = 'Produtos'
    wb.active.append(['Nome', 'Codigo_Barras', 'Quantidade'])
    wb.active.append(['A', '0001', 2])
    wb.save(tmp_path / 'produtos.xlsx')
    monkeypatch.setattr(main, 'BASE', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['main.py', '--config', str(cfg), '--simular', '--inicio', '2'])
    assert main.main() == 0
    assert '0001' in capsys.readouterr().out


def test_calibracao_usa_copia(ambiente, tmp_path, monkeypatch):
    from src.modelo import calibrar_copia
    cfg = carregar(Path('config.example.json'))
    modelo = Path(ambiente[0]['modelo_btw'])
    cfg['modelo_btw'] = str(modelo)
    destino = tmp_path / 'perfil.json'

    def capturar(perfil, caminho):
        copia = Path(perfil['modelo_btw'])
        assert copia != modelo and copia.parent == modelo.parent
        assert caminho != destino
        perfil['pontos'] = {'a': {'titulo': 'Imprimir ' + copia.name}}

    monkeypatch.setattr('src.calibracao.calibrar', capturar)
    calibrar_copia(cfg, destino)
    salvo = carregar(destino)
    assert salvo['modelo_calibrado'] == str(modelo)
    assert salvo['pontos']['a']['titulo'] == 'Imprimir ' + modelo.name
    assert modelo.read_bytes() == b'fake'


def test_sem_envio_se_modelo_mudar(ambiente):
    cfg, banco, auto = ambiente
    auto.revalidar = lambda _: Path(cfg['modelo_btw']).write_bytes(b'outro')
    assert not executar(ambiente)[0]
    assert auto.enviados == 0 and estados(banco)[0][0] == 'failed'


def test_erro_de_fila_apos_envio(ambiente):
    _, banco, auto = ambiente
    auto.aguardar_fila = Mock(side_effect=TimeoutError('fila'))
    assert not executar(ambiente)[0]
    assert auto.enviados == 1 and estados(banco)[0][0] == 'uncertain'


class IncertoSimulado(RuntimeError):
    pass


class PrazoSimulado(IncertoSimulado, TimeoutError):
    pass


@pytest.fixture
def hibrido(ambiente):
    cfg, banco, auto = ambiente
    perfil = integracao(cfg)
    perfil['modo'] = 'hibrido'
    perfil['previa']['habilitada'] = False
    auto.cfg = dict(cfg, modelo_btw=str(banco.parent / 'Lume-copia.btw'))
    auto.modelo = Path(auto.cfg['modelo_btw'])
    auto.motor = Mock(EnvioIncerto=IncertoSimulado)
    auto.confirmar_conferencia = Mock()
    return ambiente


def test_conferencia_por_lote(hibrido):
    cfg, banco, auto = hibrido
    sinais = controle.Controle()
    ordem = []

    def evento(tipo, valor):
        if tipo == 'aprovacao':
            etapa, msg = valor
            if etapa == 'autorizar':
                assert 'Lume-copia.btw' in msg and 'Fake' in msg
            ordem.append(etapa)
            sinais.aprovar.set()

    def conferir(**dados):
        assert estados(banco)[-1][0] == 'awaiting_authorization'
        assert dados == dict(documento=str(auto.modelo), impressora='Fake', quantidade=auto.enviados + 1)
        ordem.append('conferencia')

    auto.confirmar_conferencia.side_effect = conferir
    auto.revalidar = lambda _: ordem.append('foco')
    original = auto.executar

    def acionar(fluxo, valor=''):
        if fluxo == 'imprimir':
            assert estados(banco)[-1][0] == 'sending'
            ordem.append('envio')
        original(fluxo, valor)

    auto.executar = acionar
    lotes = [Produto(2, 'A', '001', 1), Produto(3, 'B', '002', 2)]
    assert controle.imprimir(lotes, cfg, sinais, evento, lambda _: auto, banco=banco)
    assert ordem == ['revisao', 'autorizar', 'foco', 'conferencia', 'envio', 'fisica'] * 2


def test_cancelar_nao_confirma(hibrido):
    _, _, auto = hibrido
    assert not executar(hibrido, 'autorizar')[0]
    auto.confirmar_conferencia.assert_not_called()
    assert auto.enviados == 0


def test_conferencia_recusada(hibrido):
    _, banco, auto = hibrido
    auto.confirmar_conferencia.side_effect = RuntimeError('documento divergente')
    assert not executar(hibrido)[0]
    assert estados(banco)[0][0] == 'failed' and auto.enviados == 0


@pytest.mark.parametrize('erro', [IncertoSimulado, PrazoSimulado])
def test_abertura_incerta(hibrido, erro):
    cfg, banco, auto = hibrido
    eventos = []
    sinais = controle.Controle()

    def emitir(tipo, valor):
        eventos.append((tipo, valor))
        if tipo == 'aprovacao':
            sinais.aprovar.set()

    def abrir(fluxo, valor=''):
        if fluxo == 'abrir_impressao':
            assert estados(banco)[0][0] == 'opening_dialog'
            raise erro('abertura sem transição')
        assert fluxo in ('nome', 'codigo')

    auto.executar = abrir
    lotes = [Produto(2, 'Café', '0001', 1), Produto(3, 'A', '002', 2)]
    assert not controle.imprimir(lotes, cfg, sinais, emitir, lambda _: auto, banco=banco)
    assert ('linha', (2, 'Conferir envio')) in eventos
    assert 'pode ter sido enviado' in eventos[-1][1]
    assert [r[0] for r in estados(banco)] == ['uncertain']
    assert executar(hibrido, 'reimpressao') == (False, ['reimpressao'])
    auto.confirmar_conferencia.assert_not_called()


def test_uia_exige_abertura_validada(hibrido):
    cfg, _, auto = hibrido
    perfil = cfg['integracao']['impressao']
    assert perfil['abertura_validada'] is False
    perfil['modo'] = 'uia'
    assert executar(hibrido) == (False, [])
    assert auto.enviados == 0
    perfil['abertura_validada'] = True
    assert executar(hibrido)[0]
    auto.confirmar_conferencia.assert_not_called()


@pytest.mark.parametrize('valor', [1, 'false', None])
def test_abertura_exige_booleano(valor):
    with pytest.raises(ValueError, match='abertura_validada'):
        integracao({'integracao': {'impressao': {'abertura_validada': valor}}})


def test_auxiliar_do_motor(monkeypatch):
    auto = Automacao.__new__(Automacao)
    dialogo = Mock()
    monkeypatch.setitem(sys.modules, 'src.integracao_impressao.dialogo', dialogo)
    auto.confirmar_conferencia('copia.btw', 'Teste', 2)
    dialogo.confirmar_conferencia.assert_called_once_with(
        auto, documento='copia.btw', impressora='Teste', quantidade=2)


def test_edicao_interrompe_antes_da_impressao(hibrido):
    _, banco, auto = hibrido
    auto.executar = Mock(side_effect=RuntimeError('edição divergente'))
    assert executar(hibrido) == (False, [])
    auto.executar.assert_called_once_with('nome', 'Café')
    auto.confirmar_conferencia.assert_not_called()
    assert estados(banco)[0][0] == 'failed'


def test_legado_sem_trabalho_observado():
    auto = Automacao.__new__(Automacao)
    auto.motor = None
    auto.checkpoint = Mock()
    auto.pg = Mock()
    auto.fila = Mock(return_value=[])
    auto.tempos = dict(apos_enviar=0, segundos_por_etiqueta=0, limite_fila=10)
    with pytest.raises(RuntimeError, match='não observado'):
        auto.aguardar_fila(1, 0)


def test_abertura_legada_interrompida(ambiente):
    _, banco, auto = ambiente

    def falha(fluxo, valor=''):
        if fluxo == 'abrir_impressao':
            raise RuntimeError('janela inesperada')
    auto.executar = falha
    assert not executar(ambiente)[0]
    assert estados(banco)[0][0] == 'uncertain'
    assert auto.enviados == 0
