"""Upload the built demo page to a free static Hugging Face Space.

  hf auth login                                        (once; the token stays on your machine)
  cd web && npm run build && cd ..
  python scripts/publish_space.py yourname/snipleaf     (add --public to make it visible to everyone)
"""
import argparse
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("space", help="owner/name")
    p.add_argument("--public", action="store_true", help="create it public (an existing Space keeps its visibility)")
    a = p.parse_args()
    dist = ROOT / "web/dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build the page first: cd web && npm run build")
    api = HfApi()
    api.create_repo(a.space, repo_type="space", space_sdk="static", private=not a.public, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "space"
        shutil.copytree(dist, out)
        shutil.copy(ROOT / "huggingface/README.md", out / "README.md")
        api.upload_folder(repo_id=a.space, repo_type="space", folder_path=out, delete_patterns=["assets/*"],
                          commit_message="Update demo")
    print(f"https://huggingface.co/spaces/{a.space}")
