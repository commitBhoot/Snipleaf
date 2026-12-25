"""Download the sample files that are not in this repository because they belong to other people.

  python bench/get_data.py     (skips files you already have)

The GitHub list changes over time, so JSON results can differ a little from the published ones.
"""
import json
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
LOGHUB = "https://raw.githubusercontent.com/logpai/loghub/master/{0}/{0}_2k.log"
FILES = {
    **{f"{n}.log": LOGHUB.format(n) for n in ("Apache", "HDFS", "OpenSSH")},
    "kr.json": "https://api.github.com/users/karpathy/repos?per_page=100",
    "headroom.md": "https://raw.githubusercontent.com/headroomlabs-ai/headroom/v0.46.0/README.md",
}


def ensure(*names):
    DATA.mkdir(exist_ok=True)
    for name in names or FILES:
        f = DATA / name
        if not f.exists():
            req = urllib.request.Request(FILES[name], headers={"User-Agent": "snipleaf-benchmarks"})
            body = urllib.request.urlopen(req, timeout=60).read()
            if name.endswith(".json"):
                json.loads(body)
            f.write_bytes(body)
            print("downloaded", name)


if __name__ == "__main__":
    ensure()
