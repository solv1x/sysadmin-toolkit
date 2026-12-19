# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
datas = [('app/ui/theme.qss', 'app/ui'), ('templates', 'templates'),
         ('config.yaml.example', '.'), ('.env.example', '.')]
a = Analysis(['main.py'], datas=datas,
    hiddenimports=['paramiko', 'psutil', 'requests', 'loguru', 'pydantic',
                   'yaml', 'dotenv', 'jinja2', 'openpyxl', 'matplotlib'],
    excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='sysadmin-toolkit',
          console=False, upx=False)
