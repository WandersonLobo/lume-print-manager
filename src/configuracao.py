"""Configuração editável de interface, planilha e tempos."""
import json
from pathlib import Path
from typing import Any


def carregar(caminho: Path) -> dict[str, Any]:
    with caminho.open(encoding='utf-8') as arquivo:
        cfg = json.load(arquivo)
    # Perfis da v2.1 não podem reutilizar os pontos do fluxo antigo.
    if cfg.get('versao_fluxo') != 3:
        cfg['versao_fluxo'] = 3
        cfg['pontos'] = {}
        cfg['modelo_calibrado'] = ''
        cfg['fluxos']['nome'] = [
            {'acao': 'clique', 'ponto': 'campo_nome_direto', 'espera': 0.5},
            {'acao': 'preencher'},
        ]
    cfg.setdefault('modelo_btw', '')
    cfg.setdefault('modelo_calibrado', '')
    cfg['tempos'].setdefault('abrir_modelo', 40)
    for chave in ('planilha', 'aba', 'colunas', 'impressora', 'titulo_principal', 'tempos', 'pontos', 'fluxos'):
        if chave not in cfg:
            raise ValueError(f'Configuração ausente: {chave}')
    if not cfg['impressora'].strip() or not cfg['titulo_principal'].strip():
        raise ValueError('Informe impressora e título do programa.')
    for nome, valor in cfg['tempos'].items():
        if isinstance(valor, bool) or not isinstance(valor, (float, int)) or valor < 0:
            raise ValueError(f'Tempo inválido: {nome}')
    for nome in ('retorno_ao_programa', 'intervalo_fila', 'limite_fila'):
        if cfg['tempos'][nome] <= 0:
            raise ValueError(f'Tempo deve ser positivo: {nome}')
    if not isinstance(cfg['max_copias_por_produto'], int) or cfg['max_copias_por_produto'] < 1:
        raise ValueError('Limite de cópias inválido.')
    return cfg


def salvar(caminho: Path, cfg: dict) -> None:
    temporario = caminho.with_suffix('.tmp')
    temporario.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporario.replace(caminho)
