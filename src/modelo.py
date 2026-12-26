"""Seleção e identificação de documentos BarTender, sem editar o layout."""
from pathlib import Path
import os
import hashlib
import tempfile
import shutil
import re


def caminho_modelo(cfg: dict) -> Path:
    valor = cfg.get('modelo_btw', '')
    if not valor:
        raise ValueError('Selecione o arquivo .btw do BarTender.')
    p = Path(valor).expanduser().resolve()
    if p.suffix.lower() != '.btw' or not p.is_file():
        raise ValueError(f'Modelo .btw não encontrado: {p}')
    return p


def titulo_modelo(titulo: str, modelo: Path, titulo_principal: str) -> bool:
    """Confere nome completo do documento na barra de título, não substring."""
    if titulo_principal.casefold() not in titulo.casefold():
        return False
    for trecho in re.findall(r'\[([^\]]+)\]', titulo):
        nome = trecho.strip().rstrip('*').strip().replace('\\', '/').split('/')[-1]
        if nome.casefold() == modelo.name.casefold():
            return True
    return False


def abrir_modelo(cfg: dict) -> None:
    """Abre o documento com a associação .btw registrada pelo BarTender."""
    os.startfile(str(caminho_modelo(cfg)))


def assinatura(modelo: Path) -> str:
    with modelo.open('rb') as origem:
        digest = hashlib.sha256()
        for bloco in iter(lambda: origem.read(1024 * 1024), b''):
            digest.update(bloco)
    return digest.hexdigest()


def copia_operacional(modelo: Path, esperado: str) -> Path:
    """Preserva bytes e diretório de recursos relativos sem abrir o original."""
    try:
        with tempfile.NamedTemporaryFile(dir=modelo.parent, prefix='Lume-', suffix='.btw',
                                         delete=False) as arquivo:
            destino = Path(arquivo.name)
            with modelo.open('rb') as origem:
                shutil.copyfileobj(origem, arquivo)
        if assinatura(destino) != esperado or assinatura(modelo) != esperado:
            raise ValueError('Modelo alterado durante a cópia. Confira e recalibre.')
        return destino
    except OSError as exc:
        raise RuntimeError('Não foi possível copiar o BTW na pasta original para preservar recursos relativos.') from exc


def calibrar_copia(cfg: dict, caminho: Path) -> None:
    """Só publica a calibração após validar a cópia e o original."""
    from .calibracao import calibrar
    from .configuracao import salvar
    modelo = caminho_modelo(cfg)
    digest = assinatura(modelo)
    copia = copia_operacional(modelo, digest)
    perfil = dict(cfg, modelo_btw=str(copia))
    with tempfile.TemporaryDirectory() as pasta:
        calibrar(perfil, Path(pasta) / 'perfil.json')
        if assinatura(modelo) != digest or assinatura(copia) != digest:
            raise ValueError('Modelo alterado. Repita a calibração.')
        for ponto in perfil['pontos'].values():
            ponto['titulo'] = ponto['titulo'].replace(copia.name, modelo.name)
        perfil.update(modelo_btw=str(modelo), modelo_calibrado=str(modelo), modelo_sha256=digest)
        salvar(caminho, perfil)


def vincular_perfil(cfg: dict, caminho: Path) -> None:
    """Registra a primeira identidade de um perfil v3 sem perder os pontos."""
    from .configuracao import carregar, salvar
    if cfg.get('modelo_sha256') or not cfg.get('modelo_calibrado'):
        return
    modelo = caminho_modelo(cfg)
    if str(modelo) != cfg['modelo_calibrado']:
        return
    perfil = carregar(caminho)
    if perfil != cfg:
        raise ValueError('Perfil alterado em disco. Reabra a configuração.')
    perfil['modelo_sha256'] = assinatura(modelo)
    salvar(caminho, perfil)
    cfg.update(perfil)
