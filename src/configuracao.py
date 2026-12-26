"""Configuração editável de interface, planilha e tempos."""
import json
import math
import os
import sys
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
        if isinstance(valor, bool) or not isinstance(valor, (float, int)) or not math.isfinite(valor) or valor < 0:
            raise ValueError(f'Tempo inválido: {nome}')
    for nome in ('retorno_ao_programa', 'intervalo_fila', 'limite_fila'):
        if cfg['tempos'][nome] <= 0:
            raise ValueError(f'Tempo deve ser positivo: {nome}')
    if type(cfg['max_copias_por_produto']) is not int or cfg['max_copias_por_produto'] < 1:
        raise ValueError('Limite de cópias inválido.')
    integracao(cfg)
    if cfg['modelo_btw']:
        cfg['modelo_btw'] = str((caminho.resolve().parent / Path(cfg['modelo_btw']).expanduser()).resolve())
    return cfg


def salvar(caminho: Path, cfg: dict) -> None:
    temporario = caminho.with_suffix('.tmp')
    temporario.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporario.replace(caminho)


def integracao(cfg: dict) -> dict:
    """Completa perfis anteriores preservando pontos e seletores existentes."""
    perfil = cfg.setdefault('integracao', {})
    padrao = {
        'modo': 'legado',
        'edicao': {'nome': 'calibrado', 'codigo': 'calibrado', 'seletores': {}},
        'impressao': {'modo': 'calibrado', 'abertura_validada': False, 'seletores': {}},
        'previa': {'habilitada': True},
        'timeout_controle': 10,
    }
    if not isinstance(perfil, dict):
        raise ValueError('Perfil de integração inválido.')
    for chave, valor in padrao.items():
        atual = perfil.setdefault(chave, valor)
        if isinstance(valor, dict):
            if not isinstance(atual, dict):
                raise ValueError(f'Configuração inválida em {chave}.')
            for k, v in valor.items():
                atual.setdefault(k, v)
    if perfil['modo'] not in ('legado', 'hibrido'):
        raise ValueError('Modo de integração inválido.')
    for grupo, campos in [('edicao', ('nome', 'codigo')), ('impressao', ('modo',))]:
        if not isinstance(perfil[grupo]['seletores'], dict) or any(
                perfil[grupo][k] not in ('calibrado', 'uia') for k in campos):
            raise ValueError(f'Estratégia ou seletores inválidos em {grupo}.')
    if type(perfil['impressao']['abertura_validada']) is not bool:
        raise ValueError('abertura_validada deve ser um booleano.')
    t = perfil['timeout_controle']
    if type(t) not in (int, float) or not math.isfinite(t) or t <= 0:
        raise ValueError('Tempo de controle inválido.')
    if type(perfil['previa']['habilitada']) is not bool:
        raise ValueError('Opção de prévia inválida.')
    return perfil


def calibrados(cfg: dict) -> list[str]:
    """Lista somente as operações que dependem de coordenadas."""
    perfil = integracao(cfg)
    return [f for f in ('nome', 'codigo', 'abrir_impressao', 'quantidade', 'imprimir')
            if perfil['modo'] == 'legado' or
            (perfil['edicao'][f] if f in ('nome', 'codigo') else perfil['impressao']['modo']) == 'calibrado']


def dados_locais() -> Path:
    """Compartilha histórico entre perfis, CLI e executável do mesmo usuário."""
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'LumePrint'


def base_aplicativo() -> Path:
    if getattr(sys, 'frozen', False):
        return dados_locais()
    return Path(__file__).resolve().parents[1]


def preparar_perfil(base: Path) -> None:
    base.mkdir(parents=True, exist_ok=True)
    destino = base / 'config.json'
    if not destino.exists():
        exemplo = Path(__file__).resolve().parents[1] / 'config.example.json'
        dados = exemplo.read_bytes()
        try:
            with destino.open('xb') as arq:
                arq.write(dados)
        except FileExistsError:
            pass
