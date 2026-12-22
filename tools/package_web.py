"""Packs the browser build of Mobix's client for a release (mobix-client-web.zip).

    cd mobix/client && flutter build web --release --no-tree-shake-icons --no-web-resources-cdn --base-href /_mobix/
    python tools/package_web.py OUT.zip [FLUTTER_FOLDER]

Leaves out the engines Mobix doesn't use (skwasm and others: 25 MB) and adds Roboto Medium and Bold,
so headings and buttons are not a thickened Regular.
"""
import json
import shutil
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "mobix" / "client" / "build" / "web"
out = Path(sys.argv[1])
flutter = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(shutil.which("flutter") or "").resolve().parents[1]

manifest = root / "assets" / "FontManifest.json"
fonts = json.loads(manifest.read_text(encoding="utf-8"))
roboto = next(f for f in fonts if f["family"] == "Roboto")
for name, weight in (("Medium", 500), ("Bold", 700)):
    asset = f"fonts/fallback/Roboto-{name}.ttf"
    shutil.copyfile(flutter / "bin" / "cache" / "artifacts" / "material_fonts" / f"Roboto-{name}.ttf", root / "assets" / asset)
    if not any(f["asset"] == asset for f in roboto["fonts"]):
        roboto["fonts"].append({"asset": asset, "weight": weight})
manifest.write_text(json.dumps(fonts), encoding="utf-8")


def wanted(p: Path) -> bool:
    rel = p.relative_to(root).as_posix()
    if rel.endswith((".symbols", ".map", ".last_build_id")) or rel == "flutter_service_worker.js":
        return False
    return not rel.startswith(("canvaskit/skwasm", "canvaskit/wimp", "canvaskit/webparagraph/", "canvaskit/experimental"))


out.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in sorted(p for p in root.rglob("*") if p.is_file() and wanted(p)):
        z.write(f, f.relative_to(root).as_posix())
names = zipfile.ZipFile(out).namelist()
for must in ("index.html", "main.dart.js", "canvaskit/canvaskit.wasm", "canvaskit/chromium/canvaskit.wasm", "mobix.js"):
    assert must in names, f"{must} is missing"
print(f"{out}: {out.stat().st_size / 1e6:.1f} MB, {len(names)} files")
