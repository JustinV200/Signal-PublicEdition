"""A scripted ACP agent on stdio. The first prompt of a Signal turn says what to do.

A prompt starting "do: " holds a JSON list of rounds, one list of steps per session/prompt:
the first runs for that prompt, the rest for the follow-ups Signal sends. A round ends at a
"reply" step, else with end_turn. Every message received is appended to the file in
FAKE_ACP_LOG. FAKE_ACP_START (JSON) sets how the start behaves; "deaf" ignores session/cancel,
and a method listed in "wait" is answered once the file <log>.go exists.

Steps (each a one-key dict):
  say: text            a message chunk
  tool: id             a tool call: pending with part of its input, then running with all of it
  ask: [{...}]         permission requests at once; see _ask
  question: true       a form elicitation in OpenCode's shape; a decline ends the round, cancelled
  overrun: "marked"|"unmarked"|"nopid"   a command running in the background
  child: "plain"|"setsid"                a process left running
  retry: n             n "model server didn't answer" notices, each cleared (null) after
  other: text          a chunk and an overrun update for another session
  cancel: true         wait for session/cancel
  compaction: status   how the next /compact ends ("completed", "failed" or null)
  after: [steps]       run these once this round's reply has gone out
  reply: stopReason    reply now and stop
  error: message       an error reply
  broken: true         a line that isn't JSON
  exit: code           die
  sleep: seconds
"""

import json
import os
import subprocess
import sys
import threading
import time

SLEEPER = [sys.executable, "-c", "import time; time.sleep(120)"]
OPTIONS = [
    {"optionId": "once", "kind": "allow_once", "name": "Allow"},
    {"optionId": "always", "kind": "allow_always", "name": "Always"},
    {"optionId": "no", "kind": "reject_once", "name": "Reject"},
    {"optionId": "never", "kind": "reject_always", "name": "Never"},
]


def _choices(*labels: str) -> list[dict]:
    return [{"const": label, "title": label, "description": f"about {label}"} for label in labels]


def _own(title: str) -> dict:
    return {"type": "string", "title": f"{title} (other)", "description": "Type your own answer"}


# A single and a multi-select question, each with its "_custom" twin.
QUESTIONS = {
    "q0": {"type": "string", "title": "Colour", "description": "Which colour?"}
    | {"oneOf": _choices("Red", "Blue")},
    "q0_custom": _own("Colour"),
    "q1": {"type": "array", "title": "Days", "description": "Which days?"}
    | {"items": {"anyOf": _choices("Mon", "Tue")}},
    "q1_custom": _own("Days"),
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FakeAgent:
    def __init__(self) -> None:
        self.start = json.loads(os.environ.get("FAKE_ACP_START", "{}"))
        self.log = open(os.environ["FAKE_ACP_LOG"], "a", encoding="utf-8")  # noqa: SIM115
        self.lock = threading.Lock()
        self.rounds: list = []
        self.session = ""
        self.sessions = 0
        self.next_id = 0
        self.answers: dict = {}  # request id -> the waiters, oldest first: (Event, [result])
        self.cancelled = threading.Event()
        self.compaction = "completed"

    def note(self, entry: dict) -> None:
        with self.lock:
            self.log.write(json.dumps(entry) + "\n")
            self.log.flush()

    def send(self, message: dict) -> None:
        with self.lock:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            sys.stdout.flush()

    def update(self, update: dict, session: str | None = None) -> None:
        params = {"sessionId": session or self.session, "update": update}
        self.send({"method": "session/update", "params": params})

    def say(self, text: str, session: str | None = None) -> None:
        chunk = {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}}
        self.update(chunk, session)

    def request(self, method: str, params: dict, request_id=None):
        """Send one request; returns a function that waits for its result."""
        self.next_id += 1
        request_id = request_id if request_id is not None else f"r{self.next_id}"
        waiting = (threading.Event(), [])
        self.answers.setdefault(request_id, []).append(waiting)
        self.send({"id": request_id, "method": method, "params": params})

        def answer():
            waiting[0].wait(30)
            return waiting[1][0] if waiting[1] else None

        return answer

    def running(self, pid, session: str | None = None) -> None:
        self.next_id += 1
        metadata = {"status": "running"} if pid is None else {"status": "running", "pid": pid}
        update = {"sessionUpdate": "tool_call_update", "toolCallId": f"cmd{self.next_id}"}
        self.update({**update, "rawOutput": {"metadata": metadata}}, session)

    def spawn(self, kind: str) -> int:
        env = dict(os.environ)
        if kind == "unmarked":
            env.pop("SIGNAL_ROOM_RUN", None)
        child = subprocess.Popen(
            SLEEPER,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
            start_new_session=kind == "setsid",
        )
        with open(os.environ["FAKE_ACP_LOG"] + ".pids", "a", encoding="utf-8") as pids:
            pids.write(f"{kind} {child.pid}\n")
        return child.pid

    def _ask(self, asks: list) -> bool:
        """One request per entry ({id?, session?, call?, options?}); False once one is refused
        while others still wait, as a CLI that ends its turn at a refusal."""
        waits = []
        for ask in asks:
            params = {
                "sessionId": ask.get("session") or self.session,
                "toolCall": ask.get("call", {"toolCallId": "t", "title": "Bash", "rawInput": {}}),
                "options": ask.get("options", OPTIONS),
            }
            waits.append(self.request("session/request_permission", params, ask.get("id")))
        for answer in waits:
            result = answer()
            chosen = (result or {}).get("outcome", {}).get("optionId")
            if chosen != "once":
                return False
        return True

    def run(self, steps: list, prompt_id) -> None:
        after: list = []
        for step in steps:
            ((kind, value),) = step.items()
            if kind == "say":
                self.say(value)
            elif kind == "tool":
                call = {"toolCallId": value, "name": "shell", "title": "shell"}
                pending = {"status": "pending", "rawInput": {"cwd": "/work"}}
                self.update({"sessionUpdate": "tool_call", **call, **pending})
                running = {"status": "in_progress", "title": "do a", "rawInput": {"a": 1}}
                self.update({"sessionUpdate": "tool_call_update", "toolCallId": value, **running})
            elif kind == "ask":
                if not self._ask(value):
                    self.reply(prompt_id, "cancelled", after)
                    return
            elif kind == "question":
                params = {"sessionId": self.session, "mode": "form", "message": "Questions"}
                params["requestedSchema"] = {"type": "object", "properties": QUESTIONS}
                answer = self.request("elicitation/create", params)()
                if (answer or {}).get("action") != "accept":
                    self.reply(prompt_id, "cancelled", after)
                    return
            elif kind == "overrun":
                self.running(None if value == "nopid" else self.spawn(value))
            elif kind == "child":
                self.spawn(value)
            elif kind == "retry":
                for _ in range(value):
                    for notice in ({"attempt": 2}, None):
                        meta = {"opencode/retry": notice}
                        self.update({"sessionUpdate": "session_info_update", "_meta": meta})
            elif kind == "other":
                self.say(value, "ses_other")
                self.running(os.getpid(), "ses_other")
            elif kind == "cancel":
                self.cancelled.wait(60)
                self.reply(prompt_id, "cancelled", after)
                return
            elif kind == "compaction":
                self.compaction = value
            elif kind == "after":
                after = value
            elif kind == "reply":
                self.reply(prompt_id, value, after)
                return
            elif kind == "error":
                self.send({"id": prompt_id, "error": {"code": -32000, "message": value}})
                return
            elif kind == "broken":
                with self.lock:
                    sys.stdout.write("this is not json\n")
                    sys.stdout.flush()
            elif kind == "exit":
                sys.stderr.write("fake agent is dying\n")
                sys.stderr.flush()
                os._exit(value)
            elif kind == "sleep":
                time.sleep(value)
        self.reply(prompt_id, "end_turn", after)

    def reply(self, prompt_id, reason: str, after: list) -> None:
        if prompt_id is None:  # The end of the work after a reply.
            self.update({"sessionUpdate": "_after_done"})
            return
        self.send({"id": prompt_id, "result": {"stopReason": reason}})
        if after:
            time.sleep(0.02)
            self.run(after, None)

    def prompt(self, message: dict) -> None:
        text = message["params"]["prompt"][0]["text"]
        if text == "/compact":
            if self.compaction is not None:
                meta = {"opencode/compaction": {"status": "started", "reason": "manual"}}
                self.update({"sessionUpdate": "session_info_update", "_meta": meta})
                meta = {"opencode/compaction": {"status": self.compaction, "reason": "manual"}}
                self.update({"sessionUpdate": "session_info_update", "_meta": meta})
            self.reply(message["id"], "end_turn", [])
            return
        if text.startswith("do: "):
            self.rounds = json.loads(text[4:])
        self.run(self.rounds.pop(0) if self.rounds else [], message["id"])

    def handle(self, message: dict) -> None:
        method, params = message.get("method"), message.get("params", {})
        if method is None:
            waiting = self.answers.get(message.get("id"))
            if waiting:
                event, result = waiting.pop(0)
                result.append(message.get("result"))
                event.set()
        elif method == "session/prompt":
            self.cancelled.clear()  # Here, so a quick cancel isn't lost.
            threading.Thread(target=self.prompt, args=(message,), daemon=True).start()
        elif method == "session/cancel":
            if not self.start.get("deaf"):
                self.cancelled.set()
        elif method in self.start.get("hang", []):
            pass
        elif method in self.start.get("refuse", []):
            self.send({"id": message["id"], "error": {"code": -32000, "message": "no such thing"}})
        elif method == "session/new":
            self.sessions += 1
            self.session = f"ses_{os.getpid()}_{self.sessions}"
            self.send({"id": message["id"], "result": {"sessionId": self.session}})
        else:
            if method == "session/resume":
                self.session = params["sessionId"]
            self.send({"id": message["id"], "result": {}})

    def serve(self) -> None:
        if self.start.get("child"):
            self.spawn("plain")
        for line in sys.stdin:
            message = json.loads(line)
            self.note(message)
            if message.get("method") in self.start.get("wait", []):
                while not os.path.exists(os.environ["FAKE_ACP_LOG"] + ".go"):
                    time.sleep(0.01)
            self.handle(message)


if __name__ == "__main__":
    FakeAgent().serve()
