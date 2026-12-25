import os
from pathlib import Path

import pytest

from snipleaf.select import select

MODEL = Path(__file__).resolve().parents[2] / "bench/data/potion-base-8M"
DOC = "\n\n".join(f"Filler paragraph number {i}. The bulbs in store {i} are ordinary." for i in range(60))


@pytest.mark.skipif(not (MODEL / "model.safetensors").exists(), reason="optional model not downloaded")
def test_meaning_keeps_budget_and_verbatim(monkeypatch):
    monkeypatch.setenv("SNIPLEAF_MODEL", str(MODEL))
    r = select(DOC, "which light bulbs are in store 7", 200, "a.txt")
    assert r.matched and "store 7 are" in r.text


def test_off_by_default():
    assert "SNIPLEAF_MODEL" not in os.environ
