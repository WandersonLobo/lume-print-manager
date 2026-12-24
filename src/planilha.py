"""Leitura e validação dos dados antes de qualquer impressão."""
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
from openpyxl import load_workbook


@dataclass(frozen=True)
class Produto:
    linha: int
    nome: str
    codigo: str
    quantidade: int


def vazio(valor: object) -> bool:
    return valor is None or isinstance(valor, str) and not valor.strip()


def ler_produtos(caminho: Path, aba: str, colunas: dict[str, str], inicio: int,
                 fim: int | None, max_copias: int) -> tuple[list[Produto], str]:
    """Lê linhas inclusivas; para no primeiro campo vazio, sem pular registros."""
    if inicio < 2 or (fim is not None and fim < inicio):
        raise ValueError('Intervalo inválido: dados começam na linha 2.')
    wb = load_workbook(caminho, read_only=True, data_only=True)
    produtos = []
    motivo = 'Fim da planilha ou do intervalo.'
    try:
        if aba not in wb.sheetnames:
            raise ValueError(f'Aba não encontrada: {aba}')
        ws = wb[aba]
        cabecalho = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
        indices = {}
        for chave, titulo in colunas.items():
            ocorrencias = [i for i, valor in enumerate(cabecalho) if valor == titulo]
            if len(ocorrencias) != 1:
                raise ValueError(f'Cabeçalho ausente ou duplicado: {titulo}')
            indices[chave] = ocorrencias[0]
        for numero, celulas in enumerate(ws.iter_rows(min_row=inicio, max_row=fim,
                                                      max_col=max(indices.values()) + 1), inicio):
            nome, codigo, qtd = (celulas[indices[k]].value for k in ('nome', 'codigo', 'quantidade'))
            faltam = [colunas[k] for k, v in zip(('nome', 'codigo', 'quantidade'), (nome, codigo, qtd)) if vazio(v)]
            if faltam:
                motivo = f'Parada na linha {numero}: campo(s) vazio(s): {", ".join(faltam)}.'
                break
            if not isinstance(nome, str) or any(c in nome for c in '\r\n\t'):
                raise ValueError(f'Linha {numero}: nome deve ser texto em uma única linha.')
            # Não adivinhar zeros que o Excel já descartou. Código deve ser texto.
            if not isinstance(codigo, str) or not codigo.strip().isascii() or not codigo.strip().isdigit():
                raise ValueError(f'Linha {numero}: código deve conter apenas dígitos e estar armazenado como TEXTO (ex.: 0000250).')
            if isinstance(qtd, bool) or not (isinstance(qtd, int) or isinstance(qtd, float) and qtd.is_integer() or isinstance(qtd, str) and qtd.strip().isdigit()):
                raise ValueError(f'Linha {numero}: quantidade deve ser um inteiro positivo.')
            qtd = int(qtd)
            if not 1 <= qtd <= max_copias:
                raise ValueError(f'Linha {numero}: quantidade fora do limite 1–{max_copias}.')
            produtos.append(Produto(numero, nome.strip(), codigo.strip(), qtd))
    finally:
        wb.close()
    return produtos, motivo
