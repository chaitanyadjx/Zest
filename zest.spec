# zest.spec — PyInstaller build spec for the Zest language compiler
# Run: pyinstaller zest.spec

import os, sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

# Gather llvmlite's bundled LLVM DLL
llvmlite_datas = collect_data_files('llvmlite', includes=['*.dll', '*.so', '*.dylib', 'binding/*.py'])
llvmlite_binaries = collect_dynamic_libs('llvmlite')

block_cipher = None

a = Analysis(
    ['zest.py'],
    pathex=['.'],
    binaries=llvmlite_binaries,
    datas=[
        # Bundle the compiler package
        ('compiler', 'compiler'),
        # Bundle llvmlite data files (includes its native LLVM shared lib)
        *llvmlite_datas,
    ],
    hiddenimports=[
        'compiler.lexer',
        'compiler.parser',
        'compiler.ast_nodes',
        'compiler.codegen',
        'llvmlite',
        'llvmlite.ir',
        'llvmlite.binding',
        'llvmlite.ir._utils',
        'ctypes',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    name='zest',
    debug=False,
    strip=False,
    upx=True,
    runtime_tmpdir=None,
    console=True,        # keep console window (CLI tool)
    onefile=True,        # --onefile: single zest.exe
)
