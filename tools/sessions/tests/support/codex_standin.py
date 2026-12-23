"""A stand-in OpenAI Responses server on loopback, and a small MCP server, for the real
codex CLI. Models are code_mode_only, so a call is one `exec` of JavaScript.

Run as a script, this file is the MCP server: one tool, marked readOnlyHint.
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def js(source: str) -> dict:
    """One `exec` call, as the model sends it."""
    return {"type": "custom_tool_call", "name": "exec", "input": source}


def shell(command: str, escalated: bool = False) -> dict:
    args = {"cmd": command}
    if escalated:
        args |= {"sandbox_permissions": "require_escalated", "justification": "Because."}
    return js(f"const r = await tools.exec_command({json.dumps(args)}); text(r.output);")


def patch(path: str, line: str) -> dict:
    body = f"*** Begin Patch\n*** Add File: {path}\n+{line}\n*** End Patch"
    return js(f"text(await tools.apply_patch({json.dumps(body)}));")


class StandIn:
    """Answers each model request with the next queued item, then with "done".

    Attributes:
        requests: Every request body, as text.
    """

    def __init__(self) -> None:
        self.items: list[dict] = []
        self.requests: list[str] = []
        self.count = 0
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_GET(self) -> None:
                self.send_response(404)
                self.end_headers()

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("content-length", 0)))
                if not self.path.endswith("/responses"):
                    self.send_response(404)
                    self.end_headers()
                    return
                stand_in.requests.append(body.decode(errors="replace"))
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for event in stand_in.events():
                    data = f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                    self.wfile.write(data.encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def events(self) -> list[dict]:
        self.count += 1
        number = self.count
        done = {
            "type": "message",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "done"}],
        }
        item = self.items.pop(0) if self.items else done
        item = {"id": f"item_{number}", "call_id": f"call_{number}", **item}
        usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
        usage |= {"input_tokens_details": None, "output_tokens_details": None}
        response = {"id": f"resp_{number}"}
        return [
            {"type": "response.created", "response": response},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": response | {"usage": usage}},
        ]

    @property
    def argv(self) -> tuple[str, ...]:
        """The arguments that make app-server use this server, with no sign-in."""
        url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        provider = f'{{name="stand",base_url="{url}",wire_api="responses"}}'
        return ("-c", 'model_provider="stand"', "-c", f"model_providers.stand={provider}")

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def serve_mcp() -> None:
    tool = {
        "name": "look",
        "description": "Look.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    }
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message.get("method")
        if method == "initialize":
            result = {
                "protocolVersion": message["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "stand", "version": "1"},
            }
        elif method == "tools/list":
            result = {"tools": [tool]}
        elif method == "tools/call":
            result = {"content": [{"type": "text", "text": "looked"}]}
        else:
            result = {}
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)


if __name__ == "__main__":
    serve_mcp()
