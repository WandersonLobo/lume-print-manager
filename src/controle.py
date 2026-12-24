"""Orquestração cooperativa, independente da interface gráfica."""
import logging
import threading
import time


class Cancelado(Exception):
    pass


class Controle:
    def __init__(self):
        self.cancelar = threading.Event()
        self.pausar = threading.Event()
        self.aprovar = threading.Event()

    def checar(self):
        if self.cancelar.is_set():
            raise Cancelado('Cancelamento solicitado.')

    def esperar(self, segundos):
        if self.cancelar.wait(segundos):
            self.checar()

    def limite_lote(self, emitir):
        if self.pausar.is_set():
            emitir('estado', 'Pausado — nenhum novo lote será enviado.')
        while self.pausar.is_set():
            self.esperar(.1)
        self.checar()

    def aguardar_aprovacao(self, emitir, etapa, mensagem):
        self.aprovar.clear()
        emitir('aprovacao', (etapa, mensagem))
        while not self.aprovar.wait(.1):
            self.checar()
        self.checar()


def imprimir(produtos, cfg, controle, emitir, criar_auto=None):
    """Executa lote a lote; emitir é callback thread-safe (não acessa Tk)."""
    linha = None
    enviado = False
    try:
        if criar_auto is None:
            from .automacao import Automacao
            criar_auto = Automacao
        auto = criar_auto(cfg)
        auto.checkpoint = controle.checar
        auto.esperar = controle.esperar
        controle.limite_lote(emitir)
        emitir('estado', 'Abrindo o modelo BTW selecionado. Aguarde o BarTender.')
        auto.exigir_fila_vazia()
        auto.abrir_documento()
        for i, p in enumerate(produtos):
            controle.limite_lote(emitir)
            linha, enviado = p.linha, False
            emitir('linha', (p.linha, 'Preparando'))
            emitir('estado', f'Linha {linha}: volte ao BarTender em {cfg["tempos"]["retorno_ao_programa"]} s.')
            auto.exigir_fila_vazia()
            auto.armar()
            auto.executar('nome', p.nome)
            auto.executar('codigo', p.codigo)
            if i == 0 and cfg.get('revisar_primeiro', True):
                controle.aguardar_aprovacao(emitir, 'revisao', f'Confira nome e código da linha {linha} no BarTender. Aprovar libera o envio.')
                emitir('estado', f'Volte ao BarTender em {cfg["tempos"]["retorno_ao_programa"]} s.')
                auto.armar()
            controle.checar()
            auto.executar('abrir_impressao')
            auto.executar('quantidade', str(p.quantidade))
            auto.exigir_fila_vazia()
            controle.checar()
            enviado = True
            logging.info('ENVIO INICIADO | linha=%s | codigo=%s | quantidade=%s', linha, p.codigo, p.quantidade)
            emitir('linha', (linha, 'Enviando / aguardando fila'))
            enviado_em = time.monotonic()
            auto.executar('imprimir')
            auto.aguardar_fila(p.quantidade, enviado_em)
            emitir('linha', (linha, 'Aguardando aprovação'))
            controle.aguardar_aprovacao(emitir, 'fisica', f'Linha {linha}: confira fisicamente as {p.quantidade} etiqueta(s).')
            logging.info('APROVADO | linha=%s | codigo=%s | quantidade=%s', linha, p.codigo, p.quantidade)
            enviado = False
            emitir('linha', (linha, 'Aprovado'))
        emitir('fim', 'Todas as linhas selecionadas foram aprovadas.')
    except Exception as e:
        logging.warning('INTERROMPIDO | linha=%s | envio_possivel=%s | %s', linha, enviado, e)
        if linha is not None:
            emitir('linha', (linha, 'Conferir envio' if enviado else 'Interrompido'))
        msg = str(e)
        if enviado:
            msg += ' Confira a impressora e a fila antes de reimprimir: o lote pode ter sido enviado.'
        emitir('fim', msg)
