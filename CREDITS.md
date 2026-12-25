# Credits

- **Data.** Questions from [SQuAD 1.1](https://rajpurkar.github.io/SQuAD-explorer/), which is built on Wikipedia articles. Logs from [LogHub](https://github.com/logpai/loghub). Paper abstracts from arXiv, and a public list of repositories from GitHub's API.
- **Methods.** Selection ranks text with BM25. The error ranges are Wilson intervals. The optional matching by meaning uses [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M), a Model2Vec model.
- **Software.** tiktoken and the MCP Python SDK in the engine. FastAPI, LangGraph, Redis and the Anthropic and OpenAI libraries in the server. React, Vite, Pyodide, gpt-tokenizer, llama3-tokenizer-js and mistral-tokenizer-js on the site, and Hugging Face's tokenizers in the tests.
- **Comparison.** [Headroom](https://github.com/headroomlabs-ai/headroom), a tool with the same aim, is measured next to ours.
- **Type.** Vollkorn, Nunito Sans, Spline Sans Mono and Caveat, from Fontsource.
