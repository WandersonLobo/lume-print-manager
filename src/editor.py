"""Editor XLSX: preserva as linhas físicas e a estrutura do arquivo."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from openpyxl import load_workbook
from .planilha import vazio

CHAVES = ('nome', 'codigo', 'quantidade')


class EditorPlanilha:
    def __init__(self, caminho: Path, cfg: dict):
        self.caminho = caminho
        self.wb = load_workbook(caminho)
        try:
            self.ws = self.wb[cfg['aba']]
            self.indices = []
            for chave in CHAVES:
                achados = [c.column for c in self.ws[1] if c.value == cfg['colunas'][chave]]
                if len(achados) != 1:
                    raise ValueError(f'Cabeçalho ausente ou duplicado: {cfg["colunas"][chave]}')
                self.indices.append(achados[0])
            self.linhas = [tuple(self.ws.cell(r,c).value for c in self.indices)
                           for r in range(2, self.ws.max_row + 1)]
            while self.linhas and all(vazio(v) for v in self.linhas[-1]):
                self.linhas.pop()
            self.original = list(self.linhas)
        except Exception:
            self.wb.close()
            raise

    @property
    def alterado(self):
        return self.linhas != self.original

    def editar(self, linha: int, coluna: int, texto: str):
        if linha < 2 or linha > len(self.linhas)+1 or coluna not in range(3):
            raise ValueError('Célula inválida.')
        valor = texto.strip() or None
        if coluna == 2 and valor is not None and valor.isascii() and valor.isdigit():
            valor = int(valor)
        atual = list(self.linhas[linha-2])
        atual[coluna] = valor
        self.linhas[linha-2] = tuple(atual)

    def adicionar(self):
        self.linhas.append((None, None, None))
        return len(self.linhas)+1

    def limpar(self, linha: int):
        self.linhas[linha-2] = (None, None, None)

    def salvar(self):
        # Não converte códigos numéricos importados silenciosamente: ler_produtos rejeita-os.
        for r, valores in enumerate(self.linhas, 2):
            anterior = self.original[r-2] if r-2 < len(self.original) else (None,)*3
            for i, (c, valor) in enumerate(zip(self.indices, valores)):
                if valor == anterior[i] and type(valor) is type(anterior[i]):
                    continue
                cel = self.ws.cell(r,c)
                cel.value = valor
                if isinstance(valor, str):
                    cel.data_type = 's'  # texto literal, inclusive nomes iniciados por =
                if i == 1:
                    cel.number_format = '@'
        with NamedTemporaryFile(dir=self.caminho.parent, suffix='.xlsx', delete=False) as tmp:
            destino = Path(tmp.name)
        try:
            self.wb.save(destino)
            destino.replace(self.caminho)
        finally:
            destino.unlink(missing_ok=True)
        self.original = list(self.linhas)

    def fechar(self):
        self.wb.close()
