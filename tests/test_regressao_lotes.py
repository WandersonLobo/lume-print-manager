"""Testes de regressão para múltiplos lotes, visibilidade de confirmação e fila."""
import json
import sqlite3
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from openpyxl import Workbook

from src import automacao, controle
from src.configuracao import carregar, preparar_perfil, salvar
from src.integracao_impressao import fila as fila_hibrida
from src.interface import Aplicativo
from src.modelo import assinatura
from src.planilha import Produto, ler_produtos


def _criar_planilha(caminho: Path, linhas: list[tuple[str, str, int]]) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Produtos'
    ws.append(['Nome', 'Codigo_Barras', 'Quantidade'])
    for linha in linhas:
        ws.append(list(linha))
    wb.save(caminho)
    wb.close()
    return caminho


def _preparar_perfil_legado(pasta: Path, linhas: list[tuple[str, str, int]]) -> tuple[Path, dict]:
    preparar_perfil(pasta)
    planilha = _criar_planilha(pasta / 'produtos.xlsx', linhas)
    modelo = pasta / 'modelo.btw'
    modelo.write_bytes(b'btw-sintetico')
    cfg = carregar(pasta / 'config.json')
    cfg.update(
        planilha=str(planilha),
        impressora='Elgin Teste',
        modelo_btw=str(modelo),
        modelo_calibrado=str(modelo),
        modelo_sha256=assinatura(modelo),
        resolucao_calibrada=[1920, 1080],
    )
    cfg['tempos'].update(apos_enviar=0.02, segundos_por_etiqueta=0.01,
                         intervalo_fila=0.01, limite_fila=1, retorno_ao_programa=1)
    salvar(pasta / 'config.json', cfg)
    return pasta / 'config.json', cfg


class _AutoSimulado:
    def __init__(self, cfg: dict, *, falhar_no_lote: int | None = None,
                 indeterminado_no_lote: int | None = None):
        self.cfg = cfg
        self.modelo = cfg['modelo_btw']
        self.checkpoint = lambda: None
        self.esperar = time.sleep
        self.acoes = []
        self.envios = []
        self.falhar_no_lote = falhar_no_lote
        self.indeterminado_no_lote = indeterminado_no_lote
        self._lote = 0

    def exigir_fila_vazia(self):
        self.checkpoint()

    def abrir_documento(self):
        self.acoes.append(('abrir_documento',))

    def armar(self):
        self.checkpoint()

    def executar(self, fluxo, valor=''):
        self.checkpoint()
        self.acoes.append((fluxo, valor))
        if fluxo == 'nome':
            self._lote += 1
        if fluxo == 'imprimir':
            if self.falhar_no_lote == self._lote:
                raise RuntimeError('Falha simulada durante envio.')
            self.envios.append(self._lote)

    def preparar_validacao(self):
        return (1, self._lote)

    def revalidar(self, estado):
        assert estado == (1, self._lote)

    def aguardar_fila(self, quantidade, enviado_em):
        if self.indeterminado_no_lote == self._lote:
            raise RuntimeError('Trabalho não observado na fila. Interrompa e confira a saída física.')


def _executar_gui(tmp_path: Path, monkeypatch, linhas: list[tuple[str, str, int]], *,
                  geometria: str = '1050x750', cancelar_em: tuple[int, str] | None = None,
                  auto_kwargs: dict | None = None, pausar_apos_primeiro: bool = False):
    monkeypatch.setitem(
        sys.modules,
        'win32print',
        Mock(PRINTER_ENUM_LOCAL=2, PRINTER_ENUM_CONNECTIONS=4, EnumPrinters=Mock(return_value=[])),
    )
    banco = tmp_path / 'historico.sqlite3'
    _, cfg = _preparar_perfil_legado(tmp_path, linhas)
    auto = _AutoSimulado(cfg, **(auto_kwargs or {}))
    produtos, _ = ler_produtos(Path(cfg['planilha']), cfg['aba'], cfg['colunas'], 2, None, 500)

    root = tk.Tk()
    root.geometry(geometria)
    app = Aplicativo(root, tmp_path)
    aprovacoes = []
    lote_atual = 0
    try:
        prazo_carga = time.monotonic() + 5
        while time.monotonic() < prazo_carga:
            root.update()
            if not app.ocupacao and app.editor is not None:
                break
            time.sleep(0.02)
        assert app.editor is not None
        assert app.btn_imprimir.winfo_ismapped() == 1

        app.controle = controle.Controle()
        app.bloquear(True)
        app.worker = threading.Thread(
            target=controle.imprimir,
            args=(produtos, cfg, app.controle, lambda t, v: app.eventos.put((t, v)), lambda _: auto),
            kwargs={'banco': banco},
            daemon=True,
        )
        app.root.iconify()
        app.worker.start()

        prazo = time.monotonic() + 10
        pausado_uma_vez = False
        while time.monotonic() < prazo:
            root.update()
            if pausar_apos_primeiro and not pausado_uma_vez and getattr(app, 'etapa', None) == 'fisica' and str(app.btn_aprovar['state']) == 'normal':
                assert app.btn_pausar.winfo_ismapped() == 1
                app.pausar()
                assert app.btn_pausar['text'] == 'Retomar'
                pausado_uma_vez = True
            if str(app.btn_aprovar['state']) == 'normal':
                if app.etapa == 'revisao':
                    lote_atual += 1
                assert app.btn_aprovar.winfo_ismapped() == 1
                assert app.btn_aprovar.winfo_y() >= 0
                aprovacoes.append((lote_atual, app.etapa, app.btn_aprovar['text'], app.status.get()))
                if cancelar_em == (lote_atual, app.etapa):
                    app.cancelar()
                else:
                    app.aprovar()
            if app.controle is not None and app.controle.pausar.is_set() and app.btn_pausar['text'] == 'Retomar' and 'Pausado' in app.status.get():
                app.pausar()
            if app.controle is None:
                break
            time.sleep(0.02)
        assert app.controle is None, 'Execução não encerrou dentro do prazo.'
        app.worker.join(2)
        assert app.btn_imprimir.winfo_ismapped() == 1
        assert str(app.btn_aprovar['state']) == 'disabled'
        return {
            'aprovacoes': aprovacoes,
            'auto': auto,
            'estados': dict(app.estados),
            'status': app.status.get(),
            'banco': banco,
        }
    finally:
        if app.controle is not None:
            app.controle.cancelar.set()
        if app.worker is not None and app.worker.is_alive():
            app.worker.join(2)
        if app.editor is not None:
            app.editor.fechar()
        root.destroy()


@pytest.mark.parametrize('linhas,geometria', [
    ([('Item Único', '0000101', 1)], '1050x750'),
    ([('Item Um', '0000123', 1), ('Item Dois', '0000456', 3)], '1050x750'),
    ([('Item Um', '0000123', 1), ('Item Dois', '0000456', 3), ('Item Três', '0009007', 2)], '900x650'),
])
def test_gui_multiplos_lotes_exibe_confirmacao_e_preserva_dados(tmp_path, monkeypatch, linhas, geometria):
    res = _executar_gui(tmp_path, monkeypatch, linhas, geometria=geometria)
    total = len(linhas)
    esperado_etapas = ['revisao', 'autorizar', 'fisica'] * total
    assert [x[1] for x in res['aprovacoes']] == esperado_etapas
    assert [x[2] for x in res['aprovacoes']] == ['Conferi os dados', 'Autorizar envio', 'Aprovar saída física'] * total
    assert res['auto'].envios == list(range(1, total + 1))
    assert res['status'] == 'Todas as linhas selecionadas foram aprovadas.'
    assert res['estados'] == {idx: 'Aprovado' for idx in range(2, 2 + total)}

    for idx, (nome, codigo, qtd) in enumerate(linhas):
        base = 1 + idx * 5
        assert res['auto'].acoes[base:base + 5] == [
            ('nome', nome),
            ('codigo', codigo),
            ('abrir_impressao', ''),
            ('quantidade', str(qtd)),
            ('imprimir', ''),
        ]
        assert f'{nome} • {codigo} • {qtd} cópia(s)' in res['aprovacoes'][idx * 3][3]


def test_gui_pausa_entre_lotes_e_retomada(tmp_path, monkeypatch):
    linhas = [('Lote 1', '0001', 1), ('Lote 2', '0002', 4)]
    res = _executar_gui(tmp_path, monkeypatch, linhas, pausar_apos_primeiro=True)
    assert [x[1] for x in res['aprovacoes']] == ['revisao', 'autorizar', 'fisica'] * 2
    assert res['auto'].envios == [1, 2]
    assert res['estados'] == {2: 'Aprovado', 3: 'Aprovado'}


def test_gui_cancelamento_no_segundo_lote_impede_envio(tmp_path, monkeypatch):
    linhas = [('Lote 1', '0001', 2), ('Lote 2', '0002', 5), ('Lote 3', '0003', 1)]
    res = _executar_gui(tmp_path, monkeypatch, linhas, cancelar_em=(2, 'autorizar'))
    assert res['auto'].envios == [1]
    assert res['estados'] == {2: 'Aprovado', 3: 'Interrompido'}
    with sqlite3.connect(res['banco']) as db:
        assert db.execute('SELECT linha, status FROM tentativas ORDER BY rowid').fetchall() == [
            (2, 'approved'),
            (3, 'cancelled'),
        ]


def test_gui_erro_durante_impressao_bloqueia_proximo_lote(tmp_path, monkeypatch):
    linhas = [('Lote 1', '0001', 1), ('Lote 2', '0002', 2)]
    res = _executar_gui(tmp_path, monkeypatch, linhas, auto_kwargs={'falhar_no_lote': 1})
    assert res['auto'].envios == []
    assert res['estados'] == {2: 'Conferir envio'}
    assert 'pode ter sido enviado' in res['status']
    with sqlite3.connect(res['banco']) as db:
        assert db.execute('SELECT linha, status FROM tentativas ORDER BY rowid').fetchall() == [
            (2, 'uncertain'),
        ]


def test_gui_resultado_indeterminado_exige_reimpressao_e_previne_duplicidade(tmp_path, monkeypatch):
    linhas = [('Lote 1', '0001', 1), ('Lote 2', '0002', 2)]
    res = _executar_gui(tmp_path, monkeypatch, linhas, auto_kwargs={'indeterminado_no_lote': 1})
    assert res['auto'].envios == [1]
    assert res['estados'] == {2: 'Conferir envio'}
    assert 'pode ter sido enviado' in res['status']

    # Nova execução com o mesmo lote deve exigir etapa de reimpressão antes de preparar.
    _, cfg = _preparar_perfil_legado(tmp_path, linhas)
    produtos, _ = ler_produtos(Path(cfg['planilha']), cfg['aba'], cfg['colunas'], 2, None, 500)
    sinais = controle.Controle()
    etapas = []

    def emitir(tipo, valor):
        if tipo == 'aprovacao':
            etapas.append((valor[0], valor[1]))
            if valor[0] == 'reimpressao':
                sinais.cancelar.set()
            else:
                sinais.aprovar.set()

    auto2 = _AutoSimulado(cfg)
    assert not controle.imprimir(produtos, cfg, sinais, emitir, lambda _: auto2, banco=res['banco'])
    assert len(etapas) == 1 and etapas[0][0] == 'reimpressao'
    assert 'ENVIO INCERTO' in etapas[0][1]
    assert auto2.envios == []


def test_legado_imprimir_nao_dorme_apos_enviar_antes_da_fila(tmp_path):
    cfg = json.loads(Path('config.example.json').read_text(encoding='utf-8'))
    assert 'espera' not in cfg['fluxos']['imprimir'][0]

    auto = automacao.Automacao.__new__(automacao.Automacao)
    ponto = {'x': 50, 'y': 60, 'principal': False, 'titulo': 'Imprimir', 'retangulo': [0, 0, 800, 600]}
    auto.cfg = {
        'impressora': 'Fake',
        'tempos': {'apos_enviar': 3, 'segundos_por_etiqueta': 0.5, 'intervalo_fila': 0.2, 'limite_fila': 10},
        'pontos': {'botao_imprimir': ponto},
        'fluxos': {'imprimir': [{'acao': 'clique', 'ponto': 'botao_imprimir', 'espera': 'apos_enviar'}]},
    }
    auto.tempos = auto.cfg['tempos']
    auto.motor = None
    auto.gui = Mock()
    auto.gui.GetForegroundWindow.return_value = 20
    auto.gui.GetAncestor.return_value = 20
    auto.pg = Mock()
    auto.checkpoint = Mock()
    auto.verificar_foco = Mock()
    auto.esperar = Mock()

    auto.executar('imprimir')
    auto.esperar.assert_called_once_with(0)


def test_observador_win32_detecta_envio_rapido_e_bloqueia_ausencia(monkeypatch):
    relogio = SimpleNamespace(agora=0.0)

    def avancar(segundos):
        relogio.agora += segundos

    monkeypatch.setattr(automacao, 'time', SimpleNamespace(monotonic=lambda: relogio.agora))
    auto = automacao.Automacao.__new__(automacao.Automacao)
    auto.cfg = {'impressora': 'Fake', 'modelo_btw': 'A.btw'}
    auto.tempos = {'apos_enviar': 0.2, 'segundos_por_etiqueta': 0.1, 'intervalo_fila': 0.5, 'limite_fila': 2}
    auto.motor = None
    auto.checkpoint = Mock()
    auto.pg = Mock()
    auto.esperar = Mock(side_effect=avancar)
    auto.fila = Mock(return_value=[])
    obs = SimpleNamespace(detectado=Mock(return_value=True), fechar=Mock())
    auto._observador_fila = obs

    auto.aguardar_fila(1, 0.0)
    assert relogio.agora >= 0.3
    obs.fechar.assert_called_once()
    assert '_observador_fila' not in vars(auto)

    # Sem detecção por notificação nem EnumJobs, continua interrompendo como incerto.
    relogio.agora = 0.0
    obs_vazio = SimpleNamespace(detectado=Mock(return_value=False), fechar=Mock())
    auto._observador_fila = obs_vazio
    with pytest.raises(RuntimeError, match='não observado'):
        auto.aguardar_fila(1, 0.0)
    obs_vazio.fechar.assert_called_once()


def test_hibrido_fila_aceita_observador_rapido_sem_quebrar_ausencia(monkeypatch):
    relogio = SimpleNamespace(agora=10.0)
    monkeypatch.setattr(fila_hibrida, 'time', SimpleNamespace(monotonic=lambda: relogio.agora))
    spool = Mock()
    spool.GetPrinter.return_value = {'Status': 0, 'cJobs': 0}
    spool.EnumJobs.return_value = []
    obs = SimpleNamespace(detectado=Mock(return_value=True), fechar=Mock())
    auto = SimpleNamespace(
        cfg={'impressora': 'Simulada', 'tempos': {'apos_enviar': 1, 'segundos_por_etiqueta': 0.5,
                                                   'intervalo_fila': 1, 'limite_fila': 8}},
        spool=spool, checkpoint=Mock(),
        esperar=Mock(side_effect=lambda s: setattr(relogio, 'agora', relogio.agora + s)),
        pg=Mock(), _observador_fila=obs,
    )
    fila_hibrida.aguardar_fila(auto, 2, 10.0)
    obs.fechar.assert_called_once()
    assert relogio.agora >= 12.0


def test_observador_fecha_em_erro_antes_da_fila(monkeypatch):
    obs = SimpleNamespace(detectado=Mock(return_value=False), fechar=Mock())
    monkeypatch.setattr(automacao, '_ObservadorFila', Mock(return_value=obs))
    auto = automacao.Automacao.__new__(automacao.Automacao)
    auto.cfg = {'impressora': 'Elgin', 'fluxos': {'imprimir': [{'acao': 'clique', 'ponto': 'botao_imprimir'}]}, 'pontos': {}}
    auto.tempos = {}
    auto.spool = Mock()
    auto.motor = None
    auto.executar_legado = Mock(side_effect=RuntimeError('falha no clique'))

    with pytest.raises(RuntimeError, match='falha no clique'):
        auto.executar('imprimir')
    obs.fechar.assert_called_once()
    assert '_observador_fila' not in vars(auto)


def test_spec_inclui_win32timezone_para_enumjobs():
    spec = Path('LumePrint.spec').read_text(encoding='utf-8')
    assert 'win32timezone' in spec
