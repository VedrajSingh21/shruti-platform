"""Assemble an isolated static demonstration using an explicit public asset allowlist."""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
import shutil
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "public-preview"
VIDEO = "Shruti-Narrated-Submission-Demo.mp4"
DIGEST = "e6a206e8f5c51b158727ac0f0395c990efb9a327381ec40efbc546d77860f261"
URL = f"https://github.com/VedrajSingh21/shruti-platform/releases/download/v0.1.0-hackathon-demo/{VIDEO}"
SCREENS = ("homepage.png", "newsroom-fictional-correction.png", "anatomy-generated-fictional.png", "comparison-generated-fictional.png", "studio.png", "beta-lab.png")


def build(output: Path, video: Path | None) -> None:
    """Never deploy the checkout, .env, database, or the private evidence directory."""
    if output.exists():
        raise SystemExit("Choose a new, empty output directory; existing files are not overwritten.")
    data = video.read_bytes() if video else urlopen(URL, timeout=30).read(20_000_001)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise SystemExit("Narrated demo checksum mismatch; no files written.")
    output.mkdir(parents=True)
    assets = output / "assets"
    assets.mkdir()
    for name in ("index.html", "styles.css", "app.js", "vercel.json"):
        shutil.copyfile(SOURCE / name, output / name)
    shutil.copyfile(ROOT / "frontend/src/app/favicon.ico", output / "favicon.ico")
    shutil.copyfile(ROOT / "frontend/public/brand/myna-perched.png", assets / "myna-perched.png")
    for name in SCREENS:
        shutil.copyfile(ROOT / "docs/screenshots" / name, assets / name)
    shutil.copyfile(ROOT / "setup_shruti.py", assets / "setup-shruti.py")
    (assets / VIDEO).write_bytes(data)
    print(f"Public preview assembled: {len(list(output.rglob('*.*')))} allowlisted files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--video", type=Path, help="Checksum-matched local copy of the public demo")
    args = parser.parse_args()
    build(args.output.resolve(), args.video)
