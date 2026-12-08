# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Dotnet Scanner (Windows).
# Build with:  pyinstaller DotnetScanner.spec
# uac_admin=True makes the built .exe ask for Administrator rights at
# startup, which is what deleting version folders under
# C:\Program Files\dotnet requires. Set it to False if you would rather
# only elevate manually when deleting.

import os as _os

a = Analysis(
    [_os.path.join(SPECPATH, "run_app.py")],
    pathto=[SPECPATH],
    binaries=[],
    datas=[(_os.path.join(SPECPATH, "assets"), "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DotnetScanner",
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
    icon=_os.path.join(SPECPATH, "assets", "dotnet-scanner.ico"),
)
