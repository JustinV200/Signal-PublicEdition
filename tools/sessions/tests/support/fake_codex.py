"""A scripted `codex app-server` on stdio, behaving as 0.179.0 did: code-mode item ids, no
raw events, "no active turn to interrupt" before turn/started, null rate limits and "no
rollout found" for a thread that never had a turn.

Its settings come in one argument, --fake=<JSON>: log (a file every message received, and
every call that "ran", is appended to), signed_out, models, reply (fields that replace those
of a thread reply), wait (methods held until <log>.go exists; "turn/started" too), deaf
(ignores turn/interrupt), unknown_flag, resume_error.

A prompt "do: " holds a JSON list of steps, each a one-key dict:
  say: text            a reply
  command: {...}       a shell call: item/started, then its approval request
  patch: {...}         a fileChange item (none with "item": false), then its approval request
  mcp: {...}           an MCP tool approval (an elicitation)
  question: [...]      item/tool/requestUserInput
  ask: {method, params} any other request
  usage: {...}         account/rateLimits/updated
  cancel: true         wait for turn/interrupt
  fail: info           the turn ends failed with this codexErrorInfo
  exit: code           die
  sleep: seconds
"""

import json
import os
import queue
import sys
import threading
import time
import uuid

_SETTINGS = next((a[7:] for a in sys.argv if a.startswith("--fake=")), "{}")


class FakeCodex:
    def __init__(self, settings: dict) -> None:
        self.settings = settings
        self.log = settings["log"]
        self.lock = threading.Lock()
        self.thread = ""
        self.turn = ""
        self.old_turn = "turn-before"
        self.is_started = False
        self.cancelled = threading.Event()
        self.next_id = 0
        self.answers: dict[int, queue.Queue] = {}

    def note(self, entry: dict) -> None:
        with self.lock, open(self.log, "a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")

    def send(self, message: dict) -> None:
        with self.lock:
            sys.stdout.write(json.dumps(message) + "\n")
            sys.stdout.flush()

    def notify(self, method: str, params: dict) -> None:
        self.send({"method": method, "params": params})

    def of_turn(self, method: str, **params) -> None:
        self.notify(method, {"threadId": self.thread, "turnId": self.turn, **params})

    def hold(self, method: str) -> None:
        if method in self.settings.get("wait", []):
            while not os.path.exists(self.log + ".go"):
                time.sleep(0.01)

    # -- requests from the client ------------------------------------------------

    def serve(self) -> None:
        if flag := self.settings.get("unknown_flag"):
            print(f"Error: Unknown feature flag: {flag}", file=sys.stderr)
            sys.exit(1)
        for line in sys.stdin:
            message = json.loads(line)
            self.note(message)
            if "method" not in message:
                self.answers.pop(message["id"]).put(message)
            elif "id" in message:
                threading.Thread(target=self.call, args=(message,), daemon=True).start()

    def call(self, message: dict) -> None:
        method, params = message["method"], message.get("params") or {}
        if method != "turn/start":
            self.hold(method)
        result = getattr(self, method.replace("/", "_"))(params)
        if isinstance(result, str):
            self.send({"id": message["id"], "error": {"code": -32600, "message": result}})
            return
        after = result.pop("__after__", None)
        self.send({"id": message["id"], "result": result})
        if after:
            after()

    def initialize(self, params: dict) -> dict:
        return {"userAgent": "signal/0.179.0 (Fake Linux)"}

    def account_read(self, params: dict) -> dict:
        if self.settings.get("signed_out"):
            return {"account": None, "requiresOpenaiAuth": True}
        account = {"type": "chatgpt", "email": "owner@example.com", "planType": "plus"}
        return {"account": account, "requiresOpenaiAuth": True}

    def model_list(self, params: dict) -> dict:
        names = self.settings.get("models", ["gpt-6.2-sol", "gpt-6.2-terra"])
        data = [{"id": n, "model": n, "isDefault": i == 0} for i, n in enumerate(names)]
        return {"data": data, "nextCursor": None}

    def _thread(self, thread_id: str, params: dict) -> dict:
        self.thread = thread_id
        config = params["config"]
        reply = {
            "thread": {"id": thread_id},
            "approvalPolicy": params["approvalPolicy"],
            "approvalsReviewer": params["approvalsReviewer"],
            "activePermissionProfile": {"id": config["default_permissions"], "extends": None},
            "sandbox": {"type": "workspaceWrite", "networkAccess": False},
            "cwd": params["cwd"],
            "instructionSources": [],
            "model": params.get("model"),
        }
        return reply | self.settings.get("reply", {})

    def thread_start(self, params: dict) -> dict:
        return self._thread(str(uuid.uuid4()), params)

    def thread_resume(self, params: dict) -> dict | str:
        thread_id = params["threadId"]
        if error := self.settings.get("resume_error"):
            return error
        if not os.path.exists(f"{self.log}.{thread_id}.rollout"):
            return f"no rollout found for thread id {thread_id}"
        return self._thread(thread_id, params)

    def turn_start(self, params: dict) -> dict:
        self.turn, self.is_started = str(uuid.uuid4()), False
        self.cancelled.clear()
        open(f"{self.log}.{self.thread}.rollout", "w").close()
        text = params["input"][0]["text"]
        steps = json.loads(text[4:]) if text.startswith("do: ") else [{"say": "ok"}]
        self.hold("turn/start")
        reply = {"turn": {"id": self.turn, "status": "inProgress", "items": []}}
        return reply | {"__after__": lambda: self.run(steps)}

    def turn_interrupt(self, params: dict) -> dict | str:
        if not self.is_started or params.get("turnId") != self.turn:
            return "no active turn to interrupt"
        if not self.settings.get("deaf"):
            self.cancelled.set()
        return {}

    def thread_backgroundTerminals_clean(self, params: dict) -> dict | str:
        return self.settings.get("clean_error") or {}

    def thread_compact_start(self, params: dict) -> dict:
        self.turn, self.is_started = str(uuid.uuid4()), False
        self.cancelled.clear()
        item = {"type": "contextCompaction", "id": "compaction-1"}
        return {"__after__": lambda: self.run([{"item": item}])}

    # -- the turn ----------------------------------------------------------------

    def run(self, steps: list) -> None:
        self.hold("turn/started")
        self.is_started = True
        turn = {"id": self.turn, "status": "inProgress", "items": []}
        self.notify("turn/started", {"threadId": self.thread, "turn": turn})
        self.notify("account/rateLimits/updated", {"rateLimits": {"primary": None}})
        status, error = "completed", None
        for step in steps:
            if self.cancelled.is_set():
                break
            ((kind, value),) = step.items()
            if kind == "fail":
                status, error = "failed", {"message": f"it {value}", "codexErrorInfo": value}
                break
            getattr(self, f"step_{kind}")(value)
        if self.cancelled.is_set():
            status, error = "interrupted", None
        ended, self.old_turn = {"id": self.turn, "status": status, "items": []}, self.turn
        self.note({"completed": status})
        notice = {"threadId": self.thread, "turn": ended | {"error": error}}
        self.notify("turn/completed", notice)

    def step_say(self, text: str) -> None:
        self.of_turn("item/agentMessage/delta", itemId="msg-1", delta=text)
        self.of_turn("item/completed", item={"type": "agentMessage", "id": "msg-1", "text": text})
        usage = {"last": {"totalTokens": 100}, "modelContextWindow": 1000}
        self.of_turn("thread/tokenUsage/updated", tokenUsage=usage)

    def step_item(self, item: dict) -> None:
        self.of_turn("item/completed", item=item)

    def ask_client(self, method: str, params: dict) -> dict:
        self.next_id += 1
        request_id = params.pop("__id__", self.next_id)
        waiting = self.answers[request_id] = queue.Queue()
        self.send({"id": request_id, "method": method, "params": params})
        while not self.cancelled.is_set():
            try:
                return waiting.get(timeout=0.01)
            except queue.Empty:
                continue
        try:  # A late answer, as after a real interrupt.
            return waiting.get(timeout=2)
        except queue.Empty:
            return {}

    def request(self, method: str, extra: dict, base: dict) -> dict:
        """Send one request of this turn; `extra` may replace any param ("old": an earlier
        turn, "other": another thread)."""
        params = {"threadId": self.thread, "turnId": self.turn, **base, **extra}
        if params.get("turnId") == "old":
            params["turnId"] = self.old_turn
        reply = self.ask_client(method, params)
        self.note({"answered": method, "reply": reply.get("result"), "for": base.get("itemId")})
        return reply.get("result") or {}

    def step_command(self, spec: dict) -> None:
        spec = dict(spec)
        item_id = spec.pop("itemId", f"exec-{uuid.uuid4()}")
        command = spec.pop("command", "/bin/bash -lc 'ls'")
        cwd = spec.pop("cwd", os.getcwd())
        item = {"type": "commandExecution", "id": item_id, "command": command, "cwd": cwd}
        self.of_turn("item/started", item=item)
        base = {"itemId": item_id, "command": command, "cwd": cwd, "kind": "command"}
        result = self.request("item/commandExecution/requestApproval", spec, base)
        if result.get("decision") == "accept":
            self.note({"ran": command})

    def step_patch(self, spec: dict) -> None:
        spec = dict(spec)
        item_id = spec.pop("itemId", f"exec-{uuid.uuid4()}")
        changes = spec.pop("changes", [{"path": "a.txt", "kind": {"type": "add"}, "diff": ""}])
        if spec.pop("item", True):
            item = {"type": "fileChange", "id": item_id, "changes": changes}
            self.of_turn("item/started", item=item)
        result = self.request("item/fileChange/requestApproval", spec, {"itemId": item_id})
        if result.get("decision") == "accept":
            self.note({"ran": "patch", "paths": [c["path"] for c in changes]})

    def step_mcp(self, spec: dict) -> None:
        spec = dict(spec)
        server, tool = spec.pop("server", "sessions"), spec.pop("tool", "list_tree")
        meta = {"codex_approval_kind": "mcp_tool_call", "tool_name": tool}
        meta |= {"tool_params": spec.pop("args", {}), "annotations": spec.pop("annotations", {})}
        if not spec.pop("mark", True):
            del meta["codex_approval_kind"]
        base = {"serverName": server, "mode": "form", "message": "Allow?", "_meta": meta}
        result = self.request("mcpServer/elicitation/request", spec, base)
        if result.get("action") == "accept":
            self.note({"ran": f"mcp__{server}__{tool}"})

    def step_question(self, questions: list) -> None:
        base = {"itemId": f"exec-{uuid.uuid4()}", "questions": questions, "isBlocking": True}
        self.request("item/tool/requestUserInput", {}, base)

    def step_ask(self, spec: dict) -> None:
        self.next_id += 1
        params = {"threadId": self.thread, "turnId": self.turn, **spec.get("params", {})}
        reply = self.ask_client(spec["method"], params)
        self.note({"answered": spec["method"], "reply": reply.get("result", reply.get("error"))})

    def step_usage(self, limits: dict) -> None:
        self.notify("account/rateLimits/updated", {"rateLimits": limits})

    def step_cancel(self, _value: bool) -> None:
        self.cancelled.wait(60)

    def step_exit(self, code: int) -> None:
        os._exit(code)

    def step_sleep(self, seconds: float) -> None:
        time.sleep(seconds)


if __name__ == "__main__":
    FakeCodex(json.loads(_SETTINGS)).serve()
