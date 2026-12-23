# agents/local

The local model server: LM Studio, Ollama, llama.cpp or another OpenAI-compatible one.

- `check_endpoint(url)`: plain http to `127.0.0.1`, `[::1]` or `localhost` (rewritten to `127.0.0.1`), path empty or `/v1`. Returns it without `/v1`; else raises `ModelRefused`.
- `list_local(url)`: the `LocalModel`s there (`id`, `context`, `has_tools`, `digest`, `format`, `is_loaded`). Raises `ModelRefused` for the address and `EndpointDown` (a sentence) for a down, slow or broken server. It only reads: nothing it asks makes a server load a model.
- `read_server(url)`: `Listing(models, unnameable, unreadable, server)`, `server` being `lm_studio`, `ollama`, `llama_cpp` (it answers `/props`) or `unknown`. `unnameable` are the ids no model string can hold (`parse_ref` allows `@` and llama.cpp's absolute paths) and `unreadable` the Ollama models whose `/api/show` failed; `catalog` turns both into warnings. An entry with no id is skipped silently.
- `is_open_to_network(url)`: whether the port also answers on one of this PC's own non-loopback addresses (a bare TCP connect; no other machine is touched).
- Requests (`fetch.py`) follow no redirect, use no proxy, wait 3 s each (10 s for a whole listing) and read at most 2 MB.
- Left out: cloud models (`:cloud`, `-cloud`, `remote_host`, `remote_model`), names `parse_ref` refuses, embedding models and models the server says have no tools.
- Server kinds, asked in this order:
  - LM Studio (`/api/v0/models`): context is `loaded_context_length` when loaded, else `max_context_length`. That maximum is not what a request gets: a model LM Studio loads because a request asked for it often gets only 8192. Whoever starts an agent (U3b) must not trust `context` while `is_loaded` is False.
  - Ollama (`/api/version`): context is the loaded size (`/api/ps`), else the model's own (`/api/show`). An Ollama model that isn't loaded yet may be served less than shown, so start Ollama with `OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_NO_CLOUD=1`.
  - Others: ids from `/v1/models`, context from llama.cpp's `n_ctx` (`/props`), `has_tools` False and `is_loaded` None (they don't say).
- Context unknown: 8192. Never more than 131072.

Depends on: `models` (`parse_ref`, `ModelRefused`), `psutil` (this PC's addresses), the standard library.
