# PyInstaller spec for the macOS app bundle (MPK249 Visual Editor).
# Build with:  macos/build_mac.sh   (see that file for details)
#
# The target architecture comes from the MPK_TARGET_ARCH environment variable
# (arm64 or x86_64). Build each architecture on a machine/runner of that
# architecture, using the python.org installer (not Homebrew), so that the
# bundled Python, Tcl/Tk and OpenSSL run on older macOS releases (Monterey).
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
TARGET_ARCH = os.environ.get('MPK_TARGET_ARCH') or None
APP_VERSION = os.environ.get('MPK_APP_VERSION', '1.1.1')
# Apple Silicon needs at least macOS 11; Intel builds from python.org run on 10.13+.
MIN_MACOS = '11.0' if TARGET_ARCH == 'arm64' else '10.13'

a = Analysis(
    [os.path.join(ROOT, 'mpk249_gui_mac.py')],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, 'keyboard.jpg'), '.')],
    hiddenimports=['rtmidi'],
)
# customtkinter ships themes/fonts as data files
from PyInstaller.utils.hooks import collect_data_files
a.datas += collect_data_files('customtkinter')

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='mpk249_gui',
    console=False,
    target_arch=TARGET_ARCH,
)

coll = COLLECT(exe, a.binaries, a.datas, name='mpk249_gui')

app = BUNDLE(
    coll,
    name='mpk249_gui.app',
    bundle_identifier='com.dobemad.mpk249editor',
    version=APP_VERSION,
    info_plist={
        'CFBundleDisplayName': 'MPK249 Visual Editor',
        'CFBundleShortVersionString': APP_VERSION,
        'LSMinimumSystemVersion': MIN_MACOS,
        'NSHighResolutionCapable': True,
    },
)
