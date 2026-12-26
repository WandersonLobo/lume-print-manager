"""CLI da automação BarTender UltraLite. Execute no Windows."""
import argparse
import logging
import sys
from pathlib import Path
from src.configuracao import carregar, base_aplicativo, preparar_perfil
from src.planilha import ler_produtos

BASE = base_aplicativo()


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
    if getattr(sys, 'frozen', False) and len(sys.argv) == 1:
        from src.interface import main as interface
        interface()
        return 0
    args = argumentos()
    if args.config == BASE / 'config.json':
        preparar_perfil(BASE)
    BASE.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=BASE / 'impressoes.log', encoding='utf-8', level=logging.INFO,
                        format='%(asctime)s | %(levelname)s | %(message)s')
    try:
        cfg = carregar(args.config)
        if args.listar_impressoras:
            import win32print
            for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS):
                print(p[2])
            return 0
        if args.calibrar:
            from src.modelo import calibrar_copia
            from src.historico import exclusividade
            with exclusividade():
                calibrar_copia(cfg, args.config)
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
        from src.controle import Controle, imprimir
        controle = Controle()
        from src.modelo import vincular_perfil
        vincular_perfil(cfg, args.config)
        cfg['planilha'] = str(planilha.resolve())
        palavras = {'reimpressao': 'REIMPRIMIR', 'revisao': 'REVISADO',
                    'autorizar': 'ENVIAR', 'fisica': 'APROVAR'}

        def emitir(tipo: str, valor) -> None:
            if tipo == 'aprovacao':
                etapa, mensagem = valor
                if confirmar(mensagem, palavras[etapa]):
                    controle.aprovar.set()
                else:
                    controle.cancelar.set()
            else:
                print(valor, flush=True)

        return 0 if imprimir(produtos, cfg, controle, emitir) else 1
    except (Exception, KeyboardInterrupt) as exc:
        logging.exception('INTERROMPIDO')
        print(f'Interrompido: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
