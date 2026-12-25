"""Run the Python examples in docs/usage.md and compare what they print with the output shown there."""
import re, subprocess, sys
from pathlib import Path

root = Path(__file__).parents[1]
text = (root / "docs/usage.md").read_text(encoding="utf-8")
examples = re.findall(r"```python\n((?:(?!```).)*)```\n\nOutput:\n\n```text\n(.*?)```", text, re.S)
wrong = 0
for code, shown in examples:
    run = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if run.stdout.strip() != shown.strip():
        wrong += 1
        print("--- example\n" + code + "--- shown\n" + shown + "--- got\n" + run.stdout + run.stderr)
print(len(examples), "examples,", wrong, "wrong")
sys.exit(wrong > 0 or not examples)
