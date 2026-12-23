"""Give Vercel's CDN the compiled, public assets. All HTML and APIs stay dynamic."""
from pathlib import Path
from shutil import copy2


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    target = root / "public" / "first-read"
    target.mkdir(parents=True, exist_ok=True)
    for asset in (root / "web" / "static").iterdir():
        if asset.is_file() and asset.suffix in {".js", ".css", ".webp", ".svg", ".woff2", ".txt"}:
            copy2(asset, target / asset.name)
