# PyInstaller spec. Build on Windows:  pyinstaller waifu-jarvis.spec --noconfirm
# Output: dist/WaifuJarvis/WaifuJarvis.exe (a folder; zip it to share)
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
# Packages that ship data files or native libraries PyInstaller can't discover on its own.
for pkg in (
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "kokoro_onnx",
    "espeakng_loader",
    "phonemizer",
    "language_tags",
    "sounddevice",
    "_sounddevice_data",
    "webrtcvad",
    "ddgs",
):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas + [(".env.example", ".")],
    hiddenimports=hiddenimports,
    excludes=["pytest", "matplotlib", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WaifuJarvis",
    console=False,  # no black console window; the UI is the window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="WaifuJarvis", upx=False)
