"""Ask a small language model about a file that is too big for it, by sending only the parts that matter.

  pip install -e engine transformers torch
  python examples/small_model.py server/samples/incident.log "Why did checkout start failing?"

The model is downloaded from Hugging Face on first use (about 1.5 GB for the default) and runs on your machine.
"""
import argparse
from pathlib import Path

from transformers import AutoModelForCausalLM, AutoTokenizer

from snipleaf.router import compress

p = argparse.ArgumentParser()
p.add_argument("file")
p.add_argument("question")
p.add_argument("--model", default="Qwen/Qwen3-0.6B")
p.add_argument("--budget", type=int, default=1000)
a = p.parse_args()

text = Path(a.file).read_text(encoding="utf-8")
small = compress(text, a.question, a.budget, a.file)

tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, device_map=None)
size = lambda t: len(tok.encode(t, add_special_tokens=False))
print(f"{size(text):,} tokens in the file, {size(small.text):,} sent ({small.method})\n")

prompt = f"Answer from this document only. If the answer is not in it, say so.\n\n{small.text}\n\nQuestion: {a.question}"
ids = tok.apply_chat_template([{"role": "user", "content": prompt}], add_generation_prompt=True, return_tensors="pt",
                              return_dict=True)
out = model.generate(**ids, max_new_tokens=600)
print(tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True))
