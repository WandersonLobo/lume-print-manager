"""CLI da automação BarTender UltraLite. Execute no Windows."""
import argparse
import logging
import sys
import time
from pathlib import Path
from src.configuracao import carregar
from src.planilha import ler_produtos

BASE = Path(__file__).resolve().parent


def argumentos() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Impressão em lote Lume Print Manager via BarTender UltraLite')
    p.add_argument('--config', type=Path, default=BASE / 'config.json')
    p.add_argument('--planilha', type=Path, help='Arquivo Excel alternativo')
    p.add_argument('--inicio', type=int, help='Linha Excel inicial (mínimo 2)')
    p.add_argument('--fim', type=int, help='Última linha Excel, inclusive; omita para seguir até a primeira vazia')
    p.add_argument('--calibrar', action='store_true', help='Captura posições sem imprimir')
    p.add_argument('--simular', action='store_true', help='Valida planilha; não abre a interface nem imprime')
    p.add_argument('--listar-impressoras', action='store_true')
    p.add_argument('--revisar-antes', action='store_true', help='Pede conferência visual antes de cada envio')
    return p.parse_args()


def confirmar(pergunta: str, palavra: str = 'SIM') -> bool:
    if sys.platform == 'win32':
        import winsound
        winsound.MessageBeep()
    return input(f'\n{pergunta}\nDigite {palavra} para continuar; qualquer outra resposta encerra: ').strip().upper() == palavra


def main() -> int:
    args = argumentos()
    logging.basicConfig(filename=BASE / 'impressoes.log', encoding='utf-8', level=logging.INFO,
                        format='%(asctime)s | %(levelname)s | %(message)s')
    linha_atual = None
    enviado = False
    try:
        cfg = carregar(args.config)
        if args.listar_impressoras:
            import win32print
            for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS):
                print(p[2])
            return 0
        if args.calibrar:
            from src.calibracao import calibrar
            calibrar(cfg, args.config)
            return 0
        inicio = args.inicio if args.inicio is not None else int(input('Linha inicial (Enter = 2): ').strip() or '2')
        fim_texto = input('Linha final (Enter = até a primeira vazia): ').strip() if args.fim is None and args.inicio is None else ''
        fim = args.fim if args.fim is not None else int(fim_texto) if fim_texto else None
        planilha = args.planilha or args.config.resolve().parent / cfg['planilha']
        produtos, motivo = ler_produtos(planilha, cfg['aba'], cfg['colunas'], inicio, fim, cfg['max_copias_por_produto'])
        for p in produtos:
            print(f'Linha {p.linha}: {p.nome} | {p.codigo} | {p.quantidade} cópia(s)')
        print(f'\nTotal: {len(produtos)} produtos; {sum(p.quantidade for p in produtos)} etiquetas.\n{motivo}')
        if not produtos or args.simular:
            return 0
        if not confirmar(f'Confirme o modelo .btw correto e a impressora {cfg["impressora"]}. A execução enviará impressões reais.', 'INICIAR'):
            return 0
        from src.automacao import Automacao
        auto = Automacao(cfg)
        auto.exigir_fila_vazia()
        auto.abrir_documento()
        for i, p in enumerate(produtos):
            linha_atual, enviado = p.linha, False
            print(f'\n>>> Linha {p.linha}: {p.nome} | {p.codigo} | {p.quantidade}', flush=True)
            auto.exigir_fila_vazia()
            auto.armar()
            auto.executar('nome', p.nome)
            auto.executar('codigo', p.codigo)
            if args.revisar_antes or (i == 0 and cfg.get('revisar_primeiro', True)):
                if not confirmar('Confira o nome e o código na tela do BarTender (volte ao terminal para responder).', 'REVISADO'):
                    logging.info('Linha %s cancelada antes de enviar.', p.linha)
                    return 0
                auto.armar()
            auto.executar('abrir_impressao')
            auto.executar('quantidade', str(p.quantidade))
            auto.exigir_fila_vazia()
            # Registrar antes do clique: qualquer exceção a partir daqui é envio incerto.
            logging.info('ENVIO INICIADO | linha=%s | codigo=%s | quantidade=%s', p.linha, p.codigo, p.quantidade)
            enviado = True
            enviado_em = time.monotonic()
            auto.executar('imprimir')
            auto.aguardar_fila(p.quantidade, enviado_em)
            print('\nFila liberada. Confira fisicamente se todas as etiquetas saíram corretas.', flush=True)
            if not confirmar(f'Linha {p.linha}: foram impressas corretamente {p.quantidade} etiqueta(s)?', 'APROVAR'):
                logging.warning('NÃO APROVADO | linha=%s | codigo=%s', p.linha, p.codigo)
                print(f'Interrompido na linha {p.linha}. Confira o que já saiu antes de retomar.')
                return 0
            logging.info('APROVADO | linha=%s | codigo=%s | quantidade=%s', p.linha, p.codigo, p.quantidade)
            enviado = False
        print('\nTodas as linhas selecionadas foram aprovadas.')
        return 0
    except (Exception, KeyboardInterrupt) as e:
        logging.exception('INTERROMPIDO | linha=%s | envio_possivel=%s', linha_atual, enviado)
        print(f'\nInterrompido: {e}', file=sys.stderr)
        if linha_atual is not None:
            print(f'Confira a linha {linha_atual}. ' + ('Pode ter sido enviada; não reimprima sem verificar.' if enviado else 'Nenhum envio iniciado pelo script nesta linha.'))
        return 1


if __name__ == '__main__':
    sys.exit(main())
