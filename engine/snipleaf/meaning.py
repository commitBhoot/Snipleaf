"""Optional: compare a question with each section by meaning, using a small static embedding model on this machine.

Set SNIPLEAF_MODEL to a folder holding model.safetensors and tokenizer.json of a Model2Vec model, for example
https://huggingface.co/minishlab/potion-base-8M (30 MB, MIT licence), and install snipleaf[meaning].
"""
import json
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer


@lru_cache(maxsize=1)
def _load(folder):
    raw = (Path(folder) / "model.safetensors").read_bytes()
    size = struct.unpack("<Q", raw[:8])[0]
    info = json.loads(raw[8:8 + size])["embeddings"]
    if info["dtype"] != "F32":
        raise ValueError("expected a float32 Model2Vec model")
    a, b = info["data_offsets"]
    table = np.frombuffer(raw[8 + size + a:8 + size + b], dtype="<f4").reshape(info["shape"])
    tok = Tokenizer.from_str((Path(folder) / "tokenizer.json").read_text(encoding="utf-8")).compile()
    return table, tok, tok.token_to_id("[UNK]")


def similarity(folder, question, texts):
    """Cosine similarity of the question to each text."""
    table, tok, unknown = _load(folder)

    def vector(text):
        ids = [i for i in tok.encode(text, add_special_tokens=False, padding=None, truncation=None).ids if i != unknown]
        v = table[ids].mean(0) if ids else np.zeros(table.shape[1], "f4")
        return v / (np.linalg.norm(v) or 1)

    q = vector(question)
    return [float(vector(t) @ q) for t in texts]
