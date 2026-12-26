"""Check Chaquopy's application archive against this checkout."""
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

root = Path(__file__).resolve().parents[2]
sources = {f"bookgate/{p.name}": p for p in (root / "bookgate").glob("*.py")}
sources["mobile_core.py"] = root / "mobile/app/src/main/python/mobile_core.py"

with ZipFile(sys.argv[1]) as apk:
    archive = apk.read("assets/chaquopy/app.imy")
with ZipFile(BytesIO(archive)) as app:
    for name, path in sources.items():
        if app.read(name) != path.read_bytes():
            raise SystemExit(f"APK source differs from checkout: {name}")
print(f"Verified {len(sources)} Python sources in app.imy")
