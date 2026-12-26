"""Integra o orquestrador e os dois adaptadores; somente Windows/BarTender são simulados."""
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from src import integracao_dados, integracao_impressao
from src.automacao import Automacao
from src.controle import Controle, imprimir
from src.modelo import assinatura
from src.planilha import Produto


class Janelas:
    def __init__(self, modelo):
        self.ativa = 10
        self.titulo = f'BarTender UltraLite - [{modelo.name}]'

    def GetForegroundWindow(self):
        return self.ativa

    def GetWindowText(self, hwnd):
        return self.titulo if hwnd == 10 else 'Imprimir'

    def GetAncestor(self, hwnd, tipo):
        return 10

    def GetWindowRect(self, hwnd):
        return (0, 0, 800, 600)

    def EnumChildWindows(self, hwnd, callback, extra):
        return None

    def SetForegroundWindow(self, hwnd):
        self.ativa = hwnd


def test_fluxo_real_dados_motor_e_historico(tmp_path):
    modelo = tmp_path / 'sintetico.btw'
    modelo.write_bytes(b'BTW sintetico; nenhum BarTender e aberto')
    cfg = json.loads(Path('config.example.json').read_text(encoding='utf-8'))
    cfg.update(modelo_btw=str(modelo), planilha=str(tmp_path / 'sintetico.xlsx'),
               impressora='Virtual', modelo_calibrado=str(modelo),
               modelo_sha256=assinatura(modelo), resolucao_calibrada=[800, 600])
    cfg['integracao']['modo'] = 'hibrido'
    cfg['integracao']['previa']['habilitada'] = False
    cfg['tempos'].update(apos_enviar=0, segundos_por_etiqueta=0,
                         intervalo_fila=0.01, limite_fila=1)
    cfg['pontos'] = {
        'campo_nome_direto': {}, 'objeto_codigo': {}, 'campo_codigo': {}, 'ok_codigo': {},
        'campo_quantidade': {'x': 1, 'y': 2, 'retangulo': [0, 0, 800, 600],
                             'principal': False, 'titulo': 'Imprimir'},
        'botao_imprimir': {'x': 3, 'y': 4, 'retangulo': [0, 0, 800, 600],
                           'principal': False, 'titulo': 'Imprimir'},
    }
    banco = tmp_path / 'historico.sqlite3'
    enviados, edicoes, aberturas, eventos, jobs = [], [], [], [], []

    def enum_jobs(*args):
        return jobs.pop(0) if jobs else []

    def criar_auto(perfil):
        auto = Automacao.__new__(Automacao)
        auto.cfg = perfil
        auto.tempos = perfil['tempos']
        auto.modelo = auto.original = modelo
        auto.digest = assinatura(modelo)
        auto.hwnd, auto.pid, auto.titulo_documento = 10, 9, Janelas(modelo).titulo
        auto.gui = Janelas(modelo)
        auto.proc = SimpleNamespace(GetWindowThreadProcessId=lambda hwnd: (1, 9))
        auto.spool = SimpleNamespace(OpenPrinter=lambda nome: nome, ClosePrinter=lambda h: None,
                                     GetPrinter=lambda h, nivel: {'Status': 0, 'cJobs': 0},
                                     EnumJobs=enum_jobs)
        auto.dados, auto.motor = integracao_dados, integracao_impressao
        auto.checkpoint = lambda: None
        auto.esperar = lambda segundos: None
        auto.abrir_documento = lambda: None
        auto.armar = lambda: None

        def legado(fluxo, valor=''):
            if fluxo in ('nome', 'codigo'):
                edicoes.append((fluxo, valor))
            elif fluxo == 'abrir_impressao':
                aberturas.append(fluxo)
                auto.gui.ativa = 11
            elif fluxo == 'imprimir':
                with sqlite3.connect(banco) as db:
                    assert db.execute('SELECT status FROM tentativas ORDER BY rowid DESC LIMIT 1').fetchone()[0] == 'sending'
                enviados.append(fluxo)
                jobs.append([{'Status': 0, 'JobId': len(enviados),
                              'pDocument': modelo.name}])
                auto.gui.ativa = 10

        auto.executar_legado = legado
        return auto

    sinais = Controle()

    def emitir(tipo, valor):
        eventos.append((tipo, valor))
        if tipo == 'aprovacao':
            sinais.aprovar.set()

    lotes = [Produto(2, 'Café', '00001', 1), Produto(3, 'Chá', '00002', 2)]
    assert imprimir(lotes, cfg, sinais, emitir, criar_auto, banco=banco)
    assert edicoes == [('nome', 'Café'), ('codigo', '00001'),
                       ('nome', 'Chá'), ('codigo', '00002')]
    assert len(aberturas) == len(enviados) == 2
    assert [v[0] for t, v in eventos if t == 'aprovacao'] == [
        'revisao', 'autorizar', 'fisica', 'revisao', 'autorizar', 'fisica']
    with sqlite3.connect(banco) as db:
        assert db.execute('SELECT status FROM tentativas ORDER BY rowid').fetchall() == [
            ('approved',), ('approved',)]
    assert modelo.read_bytes() == b'BTW sintetico; nenhum BarTender e aberto'
