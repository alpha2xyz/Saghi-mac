"""
A light update only touches the app bundle it is installed into.

Regression (2026-12-05): running the dev tests with the installed app's own
Python made `apply_light(target=<scratch dir>)` rewrite the REAL Saghi.app's
Info.plist (version "0.2.1") and re-sign it ad-hoc, because the bundle was
found from sys.executable instead of from the target. macOS then refused to
launch the app (OS_REASON_CODESIGNING) and its permissions were gone.

Run: SAGHI_DATA_DIR=$(mktemp -d) PYTHONPATH=. python3 dev/test_update_bundle_scope.py
"""

import os
import plistlib
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp())

from saghi import bundle_sign, paths, updater  # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


root = Path(tempfile.mkdtemp())

# A fake "installed" bundle that sys.executable seems to live in.
real = root / "Real.app" / "Contents"
(real / "Resources").mkdir(parents=True)
with open(real / "Info.plist", "wb") as f:
    plistlib.dump({"CFBundleVersion": "9.9.9", "CFBundleShortVersionString": "9.9.9"}, f)
sys.executable = str(real / "Resources" / "venv" / "bin" / "python3.12")  # as when run with the app's Python
assert paths.app_resources_dir() == real / "Resources"

signed = []
bundle_sign.resign = lambda app: signed.append(Path(app)) or True


def prepared(version):
    stage = Path(tempfile.mkdtemp()) / "saghi"
    stage.mkdir()
    (stage / "__init__.py").write_text("MARKER = 'new'\n")
    return updater.PreparedUpdate(kind="light", version=version, workdir=stage.parent, package_dir=stage)


# 1. target outside any bundle: the real bundle must not change
scratch = root / "scratch" / "saghi"
scratch.mkdir(parents=True)
(scratch / "__init__.py").write_text("MARKER = 'current'\n")
p = prepared("0.2.1")
updater.apply_light(p, target=scratch)
with open(real / "Info.plist", "rb") as f:
    ver = plistlib.load(f)["CFBundleVersion"]
check("scratch update leaves the running bundle's Info.plist alone", ver == "9.9.9")
check("scratch update does not re-sign the running bundle", real.parent not in signed)

# 2. target inside a bundle: that bundle gets the version and the signature
inner = root / "Other.app" / "Contents"
(inner / "Resources" / "app" / "saghi").mkdir(parents=True)
(inner / "Resources" / "app" / "saghi" / "__init__.py").write_text("x = 1\n")
with open(inner / "Info.plist", "wb") as f:
    plistlib.dump({"CFBundleVersion": "1.0", "CFBundleShortVersionString": "1.0"}, f)
updater.apply_light(prepared("0.3.0"), target=inner / "Resources" / "app" / "saghi")
with open(inner / "Info.plist", "rb") as f:
    ver2 = plistlib.load(f)["CFBundleVersion"]
check("update inside a bundle sets that bundle's version", ver2 == "0.3.0")
check("update inside a bundle re-signs that bundle", inner.parent in signed)

print("\nFAILED: " + ", ".join(failures) if failures else "\nALL PASSED")
sys.exit(1 if failures else 0)
