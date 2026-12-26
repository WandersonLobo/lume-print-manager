"""Orquestração cooperativa, independente da interface gráfica."""
import logging
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Callable, Iterable
from uuid import uuid4

from .configuracao import integracao
from .historico import exclusividade, historico, iniciar, registrar
from .modelo import assinatura, caminho_modelo
from .planilha import Produto


class Cancelado(Exception):
    pass


class Controle:
    def __init__(self):
        self.cancelar = threading.Event()
        self.pausar = threading.Event()
        self.aprovar = threading.Event()

    def checar(self) -> None:
        if self.cancelar.is_set():
            raise Cancelado('Cancelamento solicitado.')

    def esperar(self, segundos: float) -> None:
        if self.cancelar.wait(segundos):
            self.checar()

    def limite_lote(self, emitir: Callable) -> None:
        if self.pausar.is_set():
            emitir('estado', 'Pausado — nenhum novo lote será enviado.')
        while self.pausar.is_set():
            self.esperar(.1)
        self.checar()

    def aguardar_aprovacao(self, emitir: Callable, etapa: str, mensagem: str) -> None:
        self.checar()
        self.aprovar.clear()
        emitir('aprovacao', (etapa, mensagem))
        while not self.aprovar.wait(.1):
            self.checar()
        self.checar()


def snapshot(produtos: Iterable[Produto], limite: int) -> tuple[Produto, ...]:
    lotes = tuple(produtos)
    if not lotes:
        raise ValueError('Nenhuma linha selecionada.')
    for p in lotes:
        if (not isinstance(p, Produto) or type(p.linha) is not int or p.linha < 2
                or not p.nome.strip() or any(c in p.nome for c in '\r\n\t')
                or not p.codigo.isascii() or not p.codigo.isdigit()
                or type(p.quantidade) is not int or not 1 <= p.quantidade <= limite):
            raise ValueError(f'Lote inválido na linha {p.linha}.')
    return lotes


def revisar(auto, perfil: dict, controle: Controle, emitir: Callable, resumo: str) -> None:
    motor = auto.motor if perfil['modo'] == 'hibrido' else None
    nativa = motor is not None and perfil['previa']['habilitada']
    if nativa and motor.abrir_previa(auto) is False:
        raise RuntimeError('Prévia indisponível. Configure conferência manual antes de reiniciar.')
    if nativa:
        janela = auto.janela_ativa()[0]
    controle.aguardar_aprovacao(emitir, 'revisao',
        ('Prévia nativa' if nativa else 'Conferência manual') +
        f' — confira layout, recursos, nome e código. {resumo}')
    if nativa:
        auto.retomar_janela(janela)
    if nativa and motor.fechar_previa(auto) is False:
        raise RuntimeError('Não foi possível fechar a prévia.')
    auto.armar()


def imprimir(produtos: Iterable[Produto], cfg: dict, controle: Controle, emitir: Callable,
             criar_auto: Callable | None = None, *, banco: Path | None = None) -> bool:
    """Processa o snapshot uma vez, sem repetir ações após falha.

    Args:
        produtos: Linhas imutáveis já lidas do Excel.
        cfg: Perfil com caminho da planilha efetivamente aberta.
        controle: Sinais cooperativos da execução.
        emitir: Destino thread-safe para mensagens e aprovações.
        criar_auto: Fábrica opcional para simulações.
        banco: Caminho isolado para testes.
    """
    linha = None
    enviado = False
    try:
        cfg = deepcopy(cfg)
        lotes = snapshot(produtos, cfg['max_copias_por_produto'])
        perfil = integracao(cfg)
        hibrido = perfil['modo'] == 'hibrido'
        impressao = perfil['impressao']
        if hibrido and impressao['modo'] == 'uia' and not impressao['abertura_validada']:
            raise ValueError('Impressão UIA bloqueada. Valide a abertura sem envio antes de habilitá-la.')
        planilha = str(Path(cfg['planilha']).resolve()).casefold() + '|' + cfg['aba']
        impressora = cfg['impressora'] = cfg['impressora'].strip()
        if not impressora:
            raise ValueError('Selecione uma impressora.')
        if criar_auto is None:
            from .automacao import Automacao
            criar_auto = Automacao
        execucao = uuid4().hex
        with exclusividade(), historico(banco) as db:
            controle.limite_lote(emitir)
            modelo = caminho_modelo(cfg)
            digest = assinatura(modelo)
            identidade = str(modelo).casefold() + '|' + digest
            auto = criar_auto(deepcopy(cfg))
            if assinatura(modelo) != digest:
                raise RuntimeError('Modelo alterado durante a preparação.')
            incertos = (auto.motor.EnvioIncerto,) if hibrido else ()
            auto.checkpoint = controle.checar
            auto.esperar = controle.esperar
            for i, p in enumerate(lotes):
                linha = None
                controle.limite_lote(emitir)
                linha = p.linha
                resumo = f'Linha {linha} • {p.nome} • {p.codigo} • {p.quantidade} cópia(s) • {impressora}'
                tentativa, anterior = iniciar(db, execucao, planilha, p, identidade, impressora, perfil['modo'])
                try:
                    emitir('linha', (linha, 'Preparando'))
                    auto.exigir_fila_vazia()
                    if anterior:
                        aviso = 'ENVIO INCERTO' if anterior['status'] == 'uncertain' else 'já aprovado'
                        controle.aguardar_aprovacao(emitir, 'reimpressao',
                            f'Lote {aviso} em {anterior["atualizado"]} UTC. Confira fila e saída. '
                            f'Autorizar nova tentativa? {resumo}')
                    registrar(db, tentativa, 'preparing')
                    if i == 0:
                        emitir('estado', 'Abrindo cópia do modelo no BarTender.')
                        auto.abrir_documento()
                    auto.armar()
                    auto.executar('nome', p.nome)
                    auto.executar('codigo', p.codigo)
                    revisar(auto, perfil, controle, emitir, resumo)
                    controle.checar()
                    # Uma interrupção durante Ctrl+P pode ocultar um envio direto.
                    registrar(db, tentativa, 'opening_dialog')
                    try:
                        auto.executar('abrir_impressao')
                    except (Exception, KeyboardInterrupt) as erro:
                        # No legado a abertura não tem exceção tipada. Ctrl+C
                        # também pode interromper o motor no meio da transição.
                        enviado = not hibrido or isinstance(erro, KeyboardInterrupt)
                        raise
                    registrar(db, tentativa, 'preparing')
                    auto.executar('quantidade', str(p.quantidade))
                    estado = auto.preparar_validacao()
                    documento = str(auto.modelo)
                    if hibrido and documento != auto.cfg['modelo_btw']:
                        raise RuntimeError('A cópia operacional diverge do documento do motor.')
                    registrar(db, tentativa, 'awaiting_authorization')
                    controle.aguardar_aprovacao(emitir, 'autorizar',
                        f'Confira o documento {Path(documento).name} (modelo {modelo.name}), '
                        f'a impressora e a quantidade no diálogo. Autorizar envio? {resumo}')
                    auto.revalidar(estado)
                    controle.checar()
                    if hibrido and impressao['modo'] == 'calibrado':
                        auto.confirmar_conferencia(documento=documento, impressora=impressora,
                                                   quantidade=p.quantidade)
                    auto.exigir_fila_vazia()
                    if assinatura(modelo) != digest or auto.preparar_validacao() != estado:
                        raise RuntimeError('Diálogo alterado durante a consulta à fila.')
                    controle.checar()
                    registrar(db, tentativa, 'sending')
                    enviado = True
                    controle.checar()
                    enviado_em = time.monotonic()
                    auto.executar('imprimir')
                    emitir('linha', (linha, 'Aguardando fila'))
                    auto.aguardar_fila(p.quantidade, enviado_em)
                    registrar(db, tentativa, 'awaiting_physical_confirmation')
                    emitir('linha', (linha, 'Conferir saída'))
                    controle.aguardar_aprovacao(emitir, 'fisica',
                        f'Confira fisicamente todas as etiquetas antes de aprovar. {resumo}')
                    registrar(db, tentativa, 'approved')
                    enviado = False
                except incertos as exc:
                    # Inclui timeout do spooler e falha de transição na abertura.
                    enviado = True
                    registrar(db, tentativa, 'uncertain', str(exc))
                    raise
                except (Exception, KeyboardInterrupt) as exc:
                    status = 'cancelled' if isinstance(exc, (Cancelado, KeyboardInterrupt)) else 'failed'
                    registrar(db, tentativa, 'uncertain' if enviado else status, str(exc))
                    raise
                emitir('linha', (linha, 'Aprovado'))
                linha = None
        emitir('fim', 'Todas as linhas selecionadas foram aprovadas.')
        return True
    except (Exception, KeyboardInterrupt) as exc:
        logging.warning('INTERROMPIDO | linha=%s | envio_possivel=%s | %s', linha, enviado, exc)
        if linha is not None:
            emitir('linha', (linha, 'Conferir envio' if enviado else 'Interrompido'))
        msg = str(exc) or 'Operação interrompida.'
        if enviado:
            msg += ' Confira a impressora e a fila antes de reimprimir: o lote pode ter sido enviado.'
        emitir('fim', msg)
        return False
