"""Seleção e identificação de documentos BarTender, sem editar o layout."""
from pathlib import Path
import os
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
