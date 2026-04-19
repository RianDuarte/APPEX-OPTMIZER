# -*- mode: python ; coding: utf-8 -*-

import os

asset_datas = []
if os.path.isfile('assets/apex_optimize_logo_transparent.png'):
    asset_datas.append(('assets/apex_optimize_logo_transparent.png', 'assets'))
elif os.path.isfile('apex_optimize_logo_transparent.png'):
    asset_datas.append(('apex_optimize_logo_transparent.png', '.'))
if os.path.isfile('assets/apex_optimize_logo.png'):
    asset_datas.append(('assets/apex_optimize_logo.png', 'assets'))
elif os.path.isfile('apex_optimize_logo.png'):
    asset_datas.append(('apex_optimize_logo.png', '.'))
elif os.path.isfile('assets/appex_logo.png'):
    asset_datas.append(('assets/appex_logo.png', 'assets'))
elif os.path.isfile('appex_logo.png'):
    asset_datas.append(('appex_logo.png', '.'))

if os.path.isfile('assets/icones.png'):
    asset_datas.append(('assets/icones.png', 'assets'))
elif os.path.isfile('icones.png'):
    asset_datas.append(('icones.png', '.'))


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=asset_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='AppexOptimizer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=True,
    icon=(
        'assets/apex_optimize_logo.ico'
        if os.path.isfile('assets/apex_optimize_logo.ico')
        else (
            'apex_optimize_logo.ico'
            if os.path.isfile('apex_optimize_logo.ico')
            else (
                'assets/appex_logo.ico'
                if os.path.isfile('assets/appex_logo.ico')
                else ('appex_logo.ico' if os.path.isfile('appex_logo.ico') else None)
            )
        )
    ),
)
