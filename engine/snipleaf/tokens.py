"""Token counting. o200k_base is a stand-in: Claude's own tokenizer is not public, so counts are estimates."""
from functools import lru_cache


@lru_cache(maxsize=1)
def _encoder():
    try:
        import tiktoken
        return tiktoken.get_encoding("o200k_base")
    except Exception:  # not installed, or the vocabulary cannot be downloaded offline
        return None


def count(text: str) -> int:
    enc = _encoder()
    if enc is None:
        return (len(text.encode("utf-8", "replace")) + 3) // 4
    return len(enc.encode(text, disallowed_special=()))
