# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller recipe for PlexPulse (Linux).
# Produces a single binary under dist/PlexPulse.
#
#   pip install -r requirements-dev.txt
#   pyinstaller --clean --noconfirm PlexPulse.spec
#
# The .spec lists what to bundle: entry script, assets/, hidden imports
# (dynamically loaded modules), console options, etc.

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets')],
    hiddenimports=[
        'paths',
        'setup_wizard',
        'plexapi',
        'plexapi.myplex',
        'pypresence',
        'PIL',
        'PIL.Image',
        'pystray',
        'pystray._appindicator',
    ],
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
    name='PlexPulse',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
