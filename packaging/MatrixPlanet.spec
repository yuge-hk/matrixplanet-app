# -*- mode: python ; coding: utf-8 -*-
import glob
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
ASSETS = os.path.join(ROOT, "matrixplanet", "assets")

datas = []
for name in sorted(os.listdir(ASSETS)):
    path = os.path.join(ASSETS, name)
    if os.path.isfile(path):
        datas.append((path, "matrixplanet/assets"))

binaries = []
try:
    import libusb_package
    binaries.append((str(libusb_package.get_library_path()), "."))
except Exception:
    pass

if not binaries and sys.platform == "darwin":
    for p in ("/opt/homebrew/lib/libusb-1.0.dylib", "/usr/local/lib/libusb-1.0.dylib"):
        if os.path.exists(p):
            binaries.append((p, "."))
            break
elif not binaries and sys.platform.startswith("linux"):
    for p in sorted(glob.glob("/usr/lib/*/libusb-1.0.so*")) + glob.glob("/usr/lib/libusb-1.0.so*"):
        if os.path.isfile(p):
            binaries.append((p, "."))
            break
elif not binaries and sys.platform == "win32":
    p = shutil.which("libusb-1.0.dll")
    if p:
        binaries.append((p, "."))

hidden = ["matrixplanet", "matrixplanet.app"]

a = Analysis(
    ["launcher.py"],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MatrixPlanet",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(ASSETS, "icon.ico") if sys.platform == "win32" else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MatrixPlanet")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="MatrixPlanet.app",
        icon=os.path.join(ASSETS, "icon.icns"),
        bundle_identifier="com.matrixplanet.app",
        info_plist={
            "CFBundleName": "MatrixPlanet",
            "CFBundleDisplayName": "MatrixPlanet",
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "MIT License",
        },
    )
