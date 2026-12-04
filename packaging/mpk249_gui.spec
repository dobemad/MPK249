# PyInstaller spec for the MPK249 Visual Editor, Windows and macOS.
#   Windows: pyinstaller --noconfirm --clean packaging/mpk249_gui.spec
#            -> dist/MPK249_Visual_Editor.exe (single file)
#   macOS:   macos/build_mac.sh  (calls this spec, then makes the dmg)
#
# On macOS the target architecture comes from MPK_TARGET_ARCH (arm64 or x86_64).
# Build each architecture on a runner of that architecture with the python.org
# Python 3.12 (not Homebrew), so the bundle also runs on macOS 12 Monterey.
import os
import re
import sys

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))

def _app_version():
    # Single source of truth: APP_VERSION in mpk249_gui.py (MPK_APP_VERSION overrides it).
    with open(os.path.join(ROOT, 'mpk249_gui.py'), encoding='utf-8') as f:
        m = re.search(r'^APP_VERSION = "([^"]+)"', f.read(), re.M)
    return os.environ.get('MPK_APP_VERSION') or (m.group(1) if m else '0.0.0')


APP_VERSION = _app_version()

a = Analysis(
    [os.path.join(ROOT, 'mpk249_gui.py')],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, 'layout.json'), '.')] + collect_data_files('customtkinter'),
    hiddenimports=['rtmidi', 'PIL.ImageTk', 'PIL._tkinter_finder'],
)
pyz = PYZ(a.pure)

if sys.platform == 'darwin':
    TARGET_ARCH = os.environ.get('MPK_TARGET_ARCH') or None
    # Apple Silicon needs at least macOS 11; Intel builds from python.org run on 10.13+.
    MIN_MACOS = '11.0' if TARGET_ARCH == 'arm64' else '10.13'
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='mpk249_gui',
              console=False, target_arch=TARGET_ARCH, icon=os.path.join(SPECPATH, 'icon.icns'))
    coll = COLLECT(exe, a.binaries, a.datas, name='mpk249_gui')
    app = BUNDLE(
        coll,
        name='mpk249_gui.app',
        bundle_identifier='com.dobemad.mpk249editor',
        icon=os.path.join(SPECPATH, 'icon.icns'),
        version=APP_VERSION,
        info_plist={
            'CFBundleDisplayName': 'MPK249 Visual Editor',
            'CFBundleShortVersionString': APP_VERSION,
            'LSMinimumSystemVersion': MIN_MACOS,
            'NSHighResolutionCapable': True,
        },
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='MPK249_Visual_Editor',
              console=False, upx=False, icon=os.path.join(SPECPATH, 'icon.ico'))
