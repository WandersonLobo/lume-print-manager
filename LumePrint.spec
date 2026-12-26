# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

# A análise inclui os adaptadores opcionais somente quando presentes.
adaptadores = [f'src.{nome}' for nome in ('integracao_dados', 'integracao_impressao')
               if (Path(SPECPATH) / 'src' / nome).is_dir()
               or (Path(SPECPATH) / 'src' / (nome + '.py')).is_file()]
# win32print.EnumJobs importa win32timezone dinamicamente via pywintypes ao ler campos de data.
hiddenimports = [*adaptadores, 'win32timezone']
a = Analysis(['main.py'], pathex=[SPECPATH],
             datas=[('config.example.json', '.')], hiddenimports=hiddenimports)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name='LumePrint', console=True, upx=False)
