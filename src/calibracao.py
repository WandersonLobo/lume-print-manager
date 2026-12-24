"""Captura de coordenadas e títulos reais da interface Windows."""
import time
from pathlib import Path
from .configuracao import salvar
from .modelo import caminho_modelo, titulo_modelo, abrir_modelo

INSTRUCOES = {
    'campo_nome_direto': 'Na tela principal do modelo, aponte para o texto editável do nome (clique direto, sem abrir propriedades).',
    'objeto_nome': 'Na tela principal, aponte para o centro do texto do nome do produto.',
    'campo_nome': 'Abra as propriedades do nome manualmente. Na aba Fontes de dados (se necessário), aponte para o campo que contém o texto atual.',
    'ok_nome': 'Ainda nas propriedades do nome, aponte para o botão OK.',
    'objeto_codigo': 'Na tela principal, aponte para o centro das barras do código.',
    'campo_codigo': 'Abra as propriedades do código manualmente. Aponte para o campo com o valor atual do código de barras.',
    'ok_codigo': 'Ainda nas propriedades do código, aponte para o botão OK.',
    'campo_quantidade': 'Feche as propriedades do código. Abra Ctrl+P manualmente, confirme a impressora e aponte para o campo de número de cópias.',
    'botao_imprimir': 'Na janela de impressão, aponte para o botão Imprimir. NÃO clique nele.',
}


def calibrar(cfg: dict, caminho: Path) -> None:
    import pyautogui as pg
    import win32api
    import win32gui
    import win32process
    print('\nAbra o seu arquivo .btw, maximize o BarTender e mantenha o zoom fixo.\n'
          'A calibração não clica nem imprime. F8 captura o ponteiro; F9 cancela.\n'
          'Leia cada instrução no terminal e volte ao BarTender com Alt+Tab.\n'
          'Não arraste nem redimensione as janelas depois da calibração.\n')
    modelo = caminho_modelo(cfg)
    abrir_modelo(cfg)
    pontos = {}
    pid_principal = None
    hwnd_principal = None
    nomes = list(dict.fromkeys(p['ponto'] for fluxo in cfg['fluxos'].values() for p in fluxo if 'ponto' in p))
    for nome in nomes:
        print(f'\n[{nome}] {INSTRUCOES.get(nome, "Aponte para o controle correspondente.")}\nPressione F8 com o mouse sobre ele.', flush=True)
        while True:
            if win32api.GetAsyncKeyState(0x78) & 0x8000:  # F9
                raise KeyboardInterrupt('Calibração cancelada; configuração anterior preservada.')
            if win32api.GetAsyncKeyState(0x77) & 0x8000:  # F8
                hwnd = win32gui.GetForegroundWindow()
                titulo = win32gui.GetWindowText(hwnd)
                pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                x, y = pg.position()
                if pid_principal is None:
                    if not titulo_modelo(titulo, modelo, cfg['titulo_principal']):
                        print('Abra a tela principal do BarTender antes de capturar.', flush=True)
                    else:
                        pid_principal = pid
                        hwnd_principal = hwnd
                principal_esperado = nome in ('campo_nome_direto', 'objeto_nome', 'objeto_codigo')
                tela_correta = (hwnd == hwnd_principal and titulo_modelo(titulo, modelo, cfg['titulo_principal'])) if principal_esperado else hwnd != hwnd_principal
                if pid_principal is not None and pid == pid_principal and titulo and tela_correta:
                    pontos[nome] = {'x': x, 'y': y, 'titulo': titulo.replace('*', '').strip(),
                                    'principal': hwnd == hwnd_principal,
                                    'retangulo': list(win32gui.GetWindowRect(hwnd))}
                    print(f'Capturado: {nome} ({x}, {y}) — {titulo}', flush=True)
                    while win32api.GetAsyncKeyState(0x77) & 0x8000:
                        time.sleep(.1)
                    break
                print('Janela fora do processo do BarTender. Tente novamente.', flush=True)
                while win32api.GetAsyncKeyState(0x77) & 0x8000:
                    time.sleep(.1)
            time.sleep(.1)
    cfg['modelo_calibrado'] = str(modelo)
    cfg['pontos'] = pontos
    cfg['resolucao_calibrada'] = list(pg.size())
    salvar(caminho, cfg)
    print('\nCalibração salva. Feche a janela de impressão SEM imprimir.\nRetorne ao terminal.')
