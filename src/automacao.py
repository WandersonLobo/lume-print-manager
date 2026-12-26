"""Execução de passos da interface com validação de foco e fila de impressão."""
import logging
import os
import re
import time
import ctypes
from ctypes import wintypes
from typing import Any
from .configuracao import calibrados, integracao
from .modelo import assinatura, copia_operacional, caminho_modelo, titulo_modelo, abrir_modelo


_PRINTER_CHANGE_ADD_JOB = 0x00000100


class _ObservadorFila:
    """Registra eventos de criação de trabalho no spooler Win32 durante o envio."""

    def __init__(self, spool: Any, impressora: str) -> None:
        self._spool = spool
        self._handle = None
        self._notificacao = None
        self._winspool = None
        self._detectado = False
        if os.name != 'nt' or getattr(spool, '__name__', '') != 'win32print':
            return
        try:
            winspool = ctypes.WinDLL('winspool.drv', use_last_error=True)
            winspool.FindFirstPrinterChangeNotification.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
            winspool.FindFirstPrinterChangeNotification.restype = wintypes.HANDLE
            winspool.FindNextPrinterChangeNotification.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            winspool.FindNextPrinterChangeNotification.restype = wintypes.BOOL
            winspool.FindClosePrinterChangeNotification.argtypes = [wintypes.HANDLE]
            winspool.FindClosePrinterChangeNotification.restype = wintypes.BOOL
            handle = spool.OpenPrinter(impressora)
            try:
                notif = winspool.FindFirstPrinterChangeNotification(
                    int(handle), _PRINTER_CHANGE_ADD_JOB, 0, None)
                if not notif or notif == wintypes.HANDLE(-1).value:
                    raise OSError(ctypes.get_last_error(), 'FindFirstPrinterChangeNotification falhou.')
            except Exception:
                spool.ClosePrinter(handle)
                raise
            self._winspool = winspool
            self._handle = handle
            self._notificacao = notif
        except Exception as exc:
            logging.warning('Observação por notificação do spooler indisponível: %s', exc)

    def detectado(self) -> bool:
        if self._detectado:
            return True
        if not self._notificacao:
            return False
        if ctypes.windll.kernel32.WaitForSingleObject(self._notificacao, 0) == 0:
            mudanca = wintypes.DWORD(0)
            if self._winspool.FindNextPrinterChangeNotification(
                    self._notificacao, ctypes.byref(mudanca), None, None):
                if mudanca.value & _PRINTER_CHANGE_ADD_JOB:
                    self._detectado = True
        return self._detectado

    def fechar(self) -> None:
        notif, self._notificacao = self._notificacao, None
        handle, self._handle = self._handle, None
        try:
            if notif and self._winspool is not None:
                self._winspool.FindClosePrinterChangeNotification(notif)
        finally:
            if handle is not None:
                self._spool.ClosePrinter(handle)


def _titulo_sem_edicao(titulo: str) -> str:
    """Remove apenas o marcador de alteração do documento no título do BarTender."""
    return re.sub(r'\s*\*(?=\])', '', titulo).strip()


class _Rect(ctypes.Structure):
    _fields_ = [('left', wintypes.LONG), ('top', wintypes.LONG),
                ('right', wintypes.LONG), ('bottom', wintypes.LONG)]


class _GuiThreadInfo(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('flags', wintypes.DWORD),
                ('hwndActive', wintypes.HWND), ('hwndFocus', wintypes.HWND),
                ('hwndCapture', wintypes.HWND), ('hwndMenuOwner', wintypes.HWND),
                ('hwndMoveSize', wintypes.HWND), ('hwndCaret', wintypes.HWND),
                ('rcCaret', _Rect)]


def _exigir_editor_nome_selecionado(gui: Any, proc: Any, janela: int, ponto: dict) -> None:
    """Impede colar no canvas quando o editor direto do nome perdeu o foco."""
    thread, _ = proc.GetWindowThreadProcessId(janela)
    info = _GuiThreadInfo()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetGUIThreadInfo(thread, ctypes.byref(info)) or not info.hwndFocus:
        raise RuntimeError('Editor do nome sem foco. Nenhuma colagem realizada.')
    editor = info.hwndFocus
    if gui.GetClassName(editor) != 'RichEdit20W':
        raise RuntimeError('Editor do nome sem foco. Nenhuma colagem realizada.')
    esquerda, topo, direita, base = gui.GetWindowRect(editor)
    if not (esquerda <= ponto['x'] < direita and topo <= ponto['y'] < base):
        raise RuntimeError('Foco fora do campo do nome. Nenhuma colagem realizada.')
    # EM_GETSEL: início e fim nos words inferior e superior do resultado.
    selecao = gui.SendMessage(editor, 0x00B0, 0, 0)
    inicio, fim = selecao & 0xffff, (selecao >> 16) & 0xffff
    comprimento = gui.SendMessage(editor, 0x000E, 0, 0)  # WM_GETTEXTLENGTH
    if comprimento < 1 or inicio != 0 or fim < comprimento:
        raise RuntimeError('Texto original do nome não está selecionado. Nenhuma colagem realizada.')


class Automacao:
    def __init__(self, cfg: dict[str, Any]) -> None:
        import pyautogui as pg
        import pyperclip
        import win32gui
        import win32process
        import win32print
        if os.name == 'nt' and getattr(win32print, '__name__', '') == 'win32print':
            import win32timezone  # noqa: F401
        self.pg, self.clip = pg, pyperclip
        self.gui, self.proc, self.spool = win32gui, win32process, win32print
        self.cfg, self.tempos = cfg, cfg['tempos']
        self.modelo = caminho_modelo(cfg)
        self.original = self.modelo
        self.digest = assinatura(self.original)
        self.dados = self.motor = None
        if integracao(cfg)['modo'] == 'hibrido':
            try:
                from . import integracao_dados, integracao_impressao
            except ImportError as exc:
                raise RuntimeError(f'Modo híbrido indisponível. Confira os módulos de integração. {exc}') from exc
            self.dados, self.motor = integracao_dados, integracao_impressao
        fluxos = calibrados(cfg)
        if fluxos and (cfg.get('modelo_sha256', self.digest) != self.digest or cfg.get('versao_fluxo') != 3 or cfg.get('modelo_calibrado') != str(self.modelo)):
            raise ValueError('Calibre este modelo no novo fluxo antes de imprimir.')
        self.pid = None
        self.hwnd = None
        self.titulo_documento = None
        self.checkpoint = lambda: None
        self.esperar = time.sleep
        pg.FAILSAFE = True
        pg.PAUSE = self.tempos['entre_acoes']
        if not fluxos:
            return
        for fluxo in fluxos:
            if fluxo == 'imprimir':
                continue
            if not cfg['fluxos'][fluxo]:
                raise ValueError(f'Fluxo vazio: {fluxo}.')
            for passo in cfg['fluxos'][fluxo]:
                if (passo.get('ponto') == 'botao_imprimir'
                        or passo.get('acao') == 'tecla' and passo.get('tecla') in ('enter', 'return')
                        and fluxo == 'quantidade'):
                    raise ValueError('Ação de envio antes da autorização. Confira o perfil.')
        if 'imprimir' in fluxos:
            final = [p for p in cfg['fluxos']['imprimir'] if p['acao'] != 'esperar']
            if len(final) != 1 or final[0]['acao'] != 'clique' or final[0].get('ponto') != 'botao_imprimir':
                raise ValueError('Configure um único clique final em Imprimir.')
        if cfg.get('resolucao_calibrada') != list(pg.size()):
            raise ValueError('Resolução diferente da calibração. Recalibre antes de imprimir.')
        pontos = {a['ponto'] for f in fluxos for a in cfg['fluxos'][f] if 'ponto' in a}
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
        self.modelo = copia_operacional(self.original, self.digest)
        # Diálogos calibrados podem incluir o nome da cópia usada na captura.
        self.cfg = dict(self.cfg, modelo_btw=str(self.modelo))
        for ponto in self.cfg.get('pontos', {}).values():
            if 'titulo' in ponto:
                ponto['titulo'] = ponto['titulo'].replace(self.original.name, self.modelo.name)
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
                    and (self.hwnd is None or (hwnd == self.hwnd and pid == self.pid))):
                titulo_limpo = _titulo_sem_edicao(titulo)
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
        if hwnd == self.hwnd and _titulo_sem_edicao(titulo) != self.titulo_documento:
            raise RuntimeError("O documento ativo mudou.")
        if pid != self.pid:
            raise RuntimeError(f'Foco saiu do BarTender: {titulo!r}. Automação interrompida.')
        if ponto:
            if list(self.gui.GetWindowRect(hwnd)) != ponto['retangulo']:
                raise RuntimeError('A posição ou o tamanho da janela mudou. Recalibre.')
            if ponto['principal'] and hwnd != self.hwnd:
                raise RuntimeError('Esperava a tela principal do BarTender.')
            if not ponto['principal'] and _titulo_sem_edicao(titulo) != ponto['titulo']:
                raise RuntimeError(f'Janela inesperada: {titulo!r}; esperada: {ponto["titulo"]!r}.')

    def preparar_validacao(self) -> tuple:
        self.verificar_foco()
        hwnd, pid, titulo = self.janela_ativa()
        if hwnd == self.hwnd or pid != self.pid or self.gui.GetAncestor(hwnd, 3) != self.hwnd:
            raise RuntimeError('Diálogo de impressão sem vínculo com o documento.')
        # Compare também os valores expostos por controles Win32. Alguns
        # controles proprietários só permitem a conferência pelo operador.
        campos = []
        def observar(filho: int, _) -> bool:
            if self.gui.IsWindowVisible(filho):
                campos.append((filho, self.gui.GetWindowText(filho)))
            return True
        self.gui.EnumChildWindows(hwnd, observar, None)
        return hwnd, pid, titulo, tuple(self.gui.GetWindowRect(hwnd)), tuple(sorted(campos))

    def retomar_janela(self, hwnd: int) -> None:
        """Retoma somente a janela apresentada para revisão humana."""
        self.checkpoint()
        if not hwnd or self.proc.GetWindowThreadProcessId(hwnd)[1] != self.pid:
            raise RuntimeError('Janela conferida indisponível ou de outro processo.')
        if self.gui.GetForegroundWindow() != hwnd:
            try:
                self.gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
        prazo = time.monotonic() + self.tempos['retorno_ao_programa']
        while self.gui.GetForegroundWindow() != hwnd and time.monotonic() < prazo:
            self.esperar(.1)
        if self.gui.GetForegroundWindow() != hwnd:
            raise RuntimeError('Não foi possível retomar a janela conferida.')
        self.verificar_foco()

    def confirmar_conferencia(self, documento: str, impressora: str, quantidade: int) -> None:
        """Entrega ao motor os dados exibidos na autorização desta tentativa."""
        from .integracao_impressao.dialogo import confirmar_conferencia
        confirmar_conferencia(self, documento=documento, impressora=impressora, quantidade=quantidade)

    def revalidar(self, estado: tuple) -> None:
        """Exige o mesmo diálogo após a intervenção humana."""
        self.retomar_janela(estado[0])
        titulo = _titulo_sem_edicao(self.gui.GetWindowText(self.hwnd))
        if (self.preparar_validacao() != estado or titulo != self.titulo_documento
                or assinatura(self.original) != self.digest or assinatura(self.modelo) != self.digest):
            raise RuntimeError('Documento ou preparação alterada. Envio bloqueado.')
        if 'imprimir' in calibrados(self.cfg):
            self.verificar_foco(self.cfg['pontos']['botao_imprimir'])
        self._dialogo = estado

    def _iniciar_observador_fila(self) -> None:
        anterior = vars(self).pop('_observador_fila', None)
        if anterior is not None:
            anterior.fechar()
        spool = getattr(self, 'spool', None)
        impressora = self.cfg.get('impressora', '')
        if spool is not None and impressora:
            self._observador_fila = _ObservadorFila(spool, impressora)

    def _fechar_observador_fila(self) -> None:
        observador = vars(self).pop('_observador_fila', None)
        if observador is not None:
            observador.fechar()

    def executar(self, fluxo: str, valor: str = '') -> None:
        if fluxo == 'imprimir' and getattr(self, '_dialogo', None) is not None:
            if self.preparar_validacao() != self._dialogo:
                raise RuntimeError('Preparação alterada antes do clique final.')
            self._dialogo = None
        if fluxo == 'imprimir':
            self._iniciar_observador_fila()
        try:
            if self.motor is None:
                self.executar_legado(fluxo, valor)
                if fluxo == 'abrir_impressao':
                    self.verificar_foco(self.cfg['pontos']['campo_quantidade'])
                    self.preparar_validacao()
                return
            if fluxo in ('nome', 'codigo'):
                return self.dados.executar_dados(self, fluxo, valor)
            if fluxo not in ('abrir_impressao', 'quantidade', 'imprimir'):
                raise ValueError(f'Fluxo desconhecido: {fluxo}')
            return self.motor.executar_impressao(self, fluxo, valor)
        except BaseException:
            if fluxo == 'imprimir':
                self._fechar_observador_fila()
            raise

    def executar_legado(self, fluxo: str, valor: str = '') -> None:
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
                if fluxo == 'nome' and ultimo_ponto == self.cfg['pontos'].get('campo_nome_direto'):
                    _exigir_editor_nome_selecionado(self.gui, self.proc, self.hwnd, ultimo_ponto)
                else:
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
            # A espera após envio ocorre dentro de aguardar_fila com monitoramento ativo.
            if fluxo == 'imprimir' and espera == 'apos_enviar':
                espera = 0
            self.esperar(self.tempos[espera] if isinstance(espera, str) else espera)

    def fila(self) -> list:
        h = self.spool.OpenPrinter(self.cfg['impressora'])
        try:
            return self.spool.EnumJobs(h, 0, 1000, 1)
        finally:
            self.spool.ClosePrinter(h)

    def exigir_fila_vazia(self) -> None:
        if self.motor:
            return self.motor.exigir_fila_vazia(self)
        if self.fila():
            raise RuntimeError('Há trabalhos na fila da impressora. Aguarde ou resolva a fila antes de iniciar.')

    def aguardar_fila(self, quantidade: int, enviado_em: float) -> None:
        """Espera a fila esvaziar e uma janela mínima. Não prova saída física."""
        if self.motor:
            return self.motor.aguardar_fila(self, quantidade, enviado_em)
        observador = vars(self).pop('_observador_fila', None)
        try:
            minimo = self.tempos['apos_enviar'] + quantidade * self.tempos['segundos_por_etiqueta']
            prazo = enviado_em + max(self.tempos['limite_fila'], minimo + 5)
            vistos = False
            while True:
                # Fail-safe mesmo durante a espera, sem mover o ponteiro.
                self.checkpoint()
                self.pg.failSafeCheck()
                trabalhos = self.fila()
                vistos = vistos or bool(trabalhos) or (observador is not None and observador.detectado())
                for job in trabalhos:
                    if job.get('Status', 0) & (2 | 4 | 32 | 64 | 512):
                        raise RuntimeError(f'Fila apresenta erro ou pausa: {job.get("pStatus") or job.get("Status")}')
                agora = time.monotonic()
                if not trabalhos and agora - enviado_em >= minimo:
                    if not vistos:
                        raise RuntimeError('Trabalho não observado na fila. Interrompa e confira a saída física.')
                    return
                if agora >= prazo:
                    raise TimeoutError('A fila não terminou no prazo. Não reenvie automaticamente; confira a impressora.')
                intervalo = self.tempos['intervalo_fila']
                if not vistos:
                    intervalo = min(0.1, intervalo)
                self.esperar(min(intervalo, max(0.0, prazo - agora)))
        finally:
            if observador is not None:
                observador.fechar()
