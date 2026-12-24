"""Execução de passos da interface com validação de foco e fila de impressão."""
import time
import logging
from typing import Any
from .modelo import caminho_modelo, titulo_modelo, abrir_modelo


class Automacao:
    def __init__(self, cfg: dict[str, Any]) -> None:
        import pyautogui as pg
        import pyperclip
        import win32gui
        import win32process
        import win32print
        self.pg, self.clip = pg, pyperclip
        self.gui, self.proc, self.spool = win32gui, win32process, win32print
        self.cfg, self.tempos = cfg, cfg['tempos']
        self.modelo = caminho_modelo(cfg)
        if cfg.get('versao_fluxo') != 3 or cfg.get('modelo_calibrado') != str(self.modelo):
            raise ValueError('Calibre este modelo no novo fluxo antes de imprimir.')
        self.pid = None
        self.hwnd = None
        self.titulo_documento = None
        self.checkpoint = lambda: None
        self.esperar = time.sleep
        pg.FAILSAFE = True
        pg.PAUSE = self.tempos['entre_acoes']
        if cfg.get('resolucao_calibrada') != list(pg.size()):
            raise ValueError('Resolução diferente da calibração. Recalibre antes de imprimir.')
        pontos = {a['ponto'] for fluxo in cfg['fluxos'].values() for a in fluxo if 'ponto' in a}
        faltam = pontos - cfg['pontos'].keys()
        if faltam:
            raise ValueError('Calibre primeiro. Pontos faltando: ' + ', '.join(sorted(faltam)))
        for nome in pontos:
            p = cfg['pontos'][nome]
            if not pg.onScreen(p['x'], p['y']):
                raise ValueError(f'Ponto fora da tela: {nome}. Refaça a calibração.')

    def janela_ativa(self) -> tuple[int, int, str]:
        hwnd = self.gui.GetForegroundWindow()
        return hwnd, self.proc.GetWindowThreadProcessId(hwnd)[1], self.gui.GetWindowText(hwnd)

    def abrir_documento(self) -> None:
        """Abre o BTW uma única vez e espera a janela correta ficar disponível."""
        abrir_modelo(self.cfg)
        prazo = time.monotonic() + self.tempos.get('abrir_modelo', 40)
        while time.monotonic() < prazo:
            self.checkpoint()
            hwnd, pid, titulo = self.janela_ativa()
            if titulo_modelo(titulo, self.modelo, self.cfg['titulo_principal']):
                self.gui.ShowWindow(hwnd, 3)  # SW_MAXIMIZE, conforme calibração
                self.esperar(self.tempos['fechar_propriedades'])
                self.armar()
                return
            self.esperar(.25)
        raise TimeoutError('O modelo selecionado não ficou ativo. Confira a associação .btw, diálogos pendentes e o BarTender; nenhum envio iniciado.')

    def armar(self) -> None:
        """Retorna ao documento após aprovação; nunca clica em janela errada."""
        if self.hwnd is not None and self.gui.GetForegroundWindow() != self.hwnd:
            try:
                self.gui.SetForegroundWindow(self.hwnd)
            except Exception:
                pass  # O Windows pode negar foco; o operador tem tempo para retornar.
        prazo = time.monotonic() + self.tempos['retorno_ao_programa']
        while True:
            self.checkpoint()
            hwnd, pid, titulo = self.janela_ativa()
            if (titulo_modelo(titulo, self.modelo, self.cfg['titulo_principal'])
                    and (self.hwnd is None or hwnd == self.hwnd)):
                titulo_limpo = titulo.replace('*', '').strip()
                if self.titulo_documento is not None and titulo_limpo != self.titulo_documento:
                    raise RuntimeError('O documento ativo mudou. Reinicie após conferir o modelo.')
                self.titulo_documento = titulo_limpo
                self.hwnd, self.pid = hwnd, pid
                return
            if time.monotonic() >= prazo:
                raise RuntimeError(f'Modelo correto não está ativo: {titulo!r}. Nenhum novo clique será feito.')
            self.esperar(.2)

    def verificar_foco(self, ponto: dict | None = None) -> None:
        self.checkpoint()
        hwnd, pid, titulo = self.janela_ativa()
        if hwnd == self.hwnd and titulo.replace("*", "").strip() != self.titulo_documento:
            raise RuntimeError("O documento ativo mudou.")
        if pid != self.pid:
            raise RuntimeError(f'Foco saiu do BarTender: {titulo!r}. Automação interrompida.')
        if ponto:
            if list(self.gui.GetWindowRect(hwnd)) != ponto['retangulo']:
                raise RuntimeError('A posição ou o tamanho da janela mudou. Recalibre.')
            if ponto['principal'] and hwnd != self.hwnd:
                raise RuntimeError('Esperava a tela principal do BarTender.')
            if not ponto['principal'] and titulo.replace('*', '').strip() != ponto['titulo']:
                raise RuntimeError(f'Janela inesperada: {titulo!r}; esperada: {ponto["titulo"]!r}.')

    def executar(self, fluxo: str, valor: str = '') -> None:
        """Executa a sequência configurada; não repete ações em caso de erro."""
        ultimo_ponto = None
        for passo in self.cfg['fluxos'][fluxo]:
            ponto = self.cfg['pontos'].get(passo.get('ponto'))
            self.verificar_foco(ponto)
            acao = passo['acao']
            if acao in ('clique', 'duplo_clique'):
                if ponto is None:
                    raise ValueError('Clique sem ponto configurado.')
                if self.gui.GetAncestor(self.gui.WindowFromPoint((ponto['x'], ponto['y'])), 2) != self.gui.GetForegroundWindow():
                    raise RuntimeError('O ponto de clique está coberto ou fora da janela ativa.')
                ultimo_ponto = ponto
                if acao == 'clique':
                    self.pg.click(ponto['x'], ponto['y'])
                else:
                    self.pg.doubleClick(ponto['x'], ponto['y'], interval=.15)
            elif acao == 'preencher':
                # Clipboard preserva acentos e zeros à esquerda.
                self.verificar_foco(ultimo_ponto)
                self.clip.copy(valor)
                self.pg.hotkey('ctrl', 'a')
                self.verificar_foco(ultimo_ponto)
                self.pg.hotkey('ctrl', 'v')
            elif acao == 'atalho':
                self.pg.hotkey(*passo['teclas'])
            elif acao == 'tecla':
                self.pg.press(passo['tecla'])
            elif acao != 'esperar':
                raise ValueError(f'Ação desconhecida: {acao}')
            espera = passo.get('espera', 0)
            self.esperar(self.tempos[espera] if isinstance(espera, str) else espera)

    def fila(self) -> list:
        h = self.spool.OpenPrinter(self.cfg['impressora'])
        try:
            return self.spool.EnumJobs(h, 0, 1000, 1)
        finally:
            self.spool.ClosePrinter(h)

    def exigir_fila_vazia(self) -> None:
        if self.fila():
            raise RuntimeError('Há trabalhos na fila da impressora. Aguarde ou resolva a fila antes de iniciar.')

    def aguardar_fila(self, quantidade: int, enviado_em: float) -> None:
        """Espera a fila esvaziar e uma janela mínima. Não prova saída física."""
        minimo = self.tempos['apos_enviar'] + quantidade * self.tempos['segundos_por_etiqueta']
        prazo = enviado_em + max(self.tempos['limite_fila'], minimo + 5)
        vistos = False
        while True:
            # Fail-safe mesmo durante a espera, sem mover o ponteiro.
            self.checkpoint()
            self.pg.failSafeCheck()
            trabalhos = self.fila()
            vistos = vistos or bool(trabalhos)
            for job in trabalhos:
                if job.get('Status', 0) & (2 | 4 | 32 | 64 | 512):
                    raise RuntimeError(f'Fila apresenta erro ou pausa: {job.get("pStatus") or job.get("Status")}')
            agora = time.monotonic()
            if not trabalhos and agora - enviado_em >= minimo:
                if not vistos:
                    logging.warning('Trabalho não observado na fila (pode ter sido despachado rapidamente). Conferência física obrigatória.')
                return
            if agora >= prazo:
                raise TimeoutError('A fila não terminou no prazo. Não reenvie automaticamente; confira a impressora.')
            self.esperar(self.tempos['intervalo_fila'])
