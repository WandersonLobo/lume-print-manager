# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

# A análise inclui os adaptadores opcionais somente quando presentes.
adaptadores = [f'src.{nome}' for nome in ('integracao_dados', 'integracao_impressao')
               if (Path(SPECPATH) / 'src' / nome).is_dir()
               or (Path(SPECPATH) / 'src' / (nome + '.py')).is_file()]
a = Analysis(['main.py'], pathex=[SPECPATH],
             datas=[('config.example.json', '.')], hiddenimports=adaptadores)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name='LumePrint', console=True, upx=False)
