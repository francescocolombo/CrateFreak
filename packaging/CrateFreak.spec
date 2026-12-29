# PyInstaller spec for CrateFreak.app. Build from the repo root:
#   pyinstaller packaging/CrateFreak.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_submodules

version = os.environ.get("CRATEFREAK_VERSION", "0.0.0")
root = os.path.abspath(os.path.join(SPECPATH, ".."))

fpcalc = os.path.join(SPECPATH, "bin", "fpcalc")      # Chromaprint, downloaded by the release workflow
freaky = os.path.join(SPECPATH, "bin", "freaky")      # Apple's on-device model for Freaky, built by the workflow

a = Analysis(
    [os.path.join(SPECPATH, "launch.py")],
    pathex=[root],
    binaries=[(b, ".") for b in (fpcalc, freaky) if os.path.exists(b)],
    datas=[(os.path.join(root, "cratefreak", "ui"), "cratefreak/ui"),
           (os.path.join(root, "cratefreak", "locales"), "cratefreak/locales"),
           # made by tools/licenses.py: the licenses ask to ship their text with the app
           *[(f, "cratefreak") for f in [os.path.join(root, "cratefreak", "licenses.txt")] if os.path.exists(f)]],
    hiddenimports=collect_submodules("webview") + collect_submodules("mutagen"),
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CrateFreak",
          console=False, codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, name="CrateFreak")
app = BUNDLE(
    coll,
    name="CrateFreak.app",
    bundle_identifier="com.francescocolombo.cratefreak",
    # the release passes the .icns compiled from CrateFreak.icon; a local build keeps the old one
    icon=os.environ.get("CRATEFREAK_ICNS") or os.path.join(SPECPATH, "CrateFreak.icns"),
    version=version,
    info_plist={
        "CFBundleName": "cratefreak",
        "CFBundleDisplayName": "cratefreak",
        "CFBundleIconName": "CrateFreak",          # layered icon in Assets.car (light, dark, tinted)
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
        "NSAppleEventsUsageDescription": "cratefreak usa il Finder per farti scegliere la cartella dei brani.",
    },
)
