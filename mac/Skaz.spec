# PyInstaller recipe for Skaz.app. Run it with mac/build.sh.
import re
from importlib.metadata import distributions, version

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

LICENSE = re.compile("licen[sc]e|copying|notice", re.IGNORECASE)
licenses = [
    (str(file.locate()), f"licenses/{dist.name}")
    for dist in distributions()
    for file in dist.files or []
    if LICENSE.search(file.name) and file.suffix != ".py"
]

analysis = Analysis(
    ["../src/skaz/__main__.py"],
    # PyInstaller does not see what MLX loads from its compiled code.
    hiddenimports=collect_submodules("mlx"),
    binaries=collect_dynamic_libs("mlx"),
    datas=[
        *collect_data_files("mlx", excludes=["include", "share"]),
        *collect_data_files("mlx_whisper"),
        *copy_metadata("skaz"),
        *licenses,
        ("licenses/*.txt", "licenses/PySide6 and Qt"),
    ],
    excludes=["PySide6.QtNetwork", "setuptools", "tkinter"],
)
# It holds the path of this folder, with the name of the user.
analysis.datas = [d for d in analysis.datas if "direct_url" not in d[0]]
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    name="Skaz",
    exclude_binaries=True,
    console=False,
    strip=True,
    target_arch="arm64",
)
BUNDLE(
    COLLECT(exe, analysis.binaries, analysis.datas, name="Skaz", strip=True),
    name="Skaz.app",
    icon="../build/Skaz.icns",
    bundle_identifier="io.github.kolya-cap.skaz",
    version=version("skaz"),
    info_plist={
        "LSMinimumSystemVersion": "15.0",
        "LSUIElement": True,  # menu bar only, no Dock icon
        "NSMicrophoneUsageDescription": (
            "Skaz listens only while you dictate. "
            "Your voice never leaves this Mac."
        ),
    },
)
