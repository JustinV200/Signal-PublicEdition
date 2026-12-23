"""The old PC's line to the new one: paired anew on every connection, retried when it drops."""

import http.client
import json
import secrets
import ssl
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from signal_fleet.errors import LinkLost, OutOfSpace, PeerRefused, Refused
from signal_fleet.link.pairing import (
    NEW_LABEL,
    NONCE_BYTES,
    OLD_LABEL,
    PROTOCOL,
    SESSION_LABEL,
    keyed,
    same,
)
from signal_fleet.link.tailscale import SERVE_PORT, Net, PeerPc

TIMEOUT_S = 60
RETRY_FOR_S = 600
MAX_PAUSE_S = 30
MAX_ANSWER = 256 << 20


@dataclass(frozen=True)
class Call:
    """One request. `body` is called again for each attempt."""

    path: str
    body: Callable[[], bytes | Iterable[bytes]]
    length: int
    headers: dict[str, str] = field(default_factory=dict)
    timeout_s: float = TIMEOUT_S


class Connection:
    """Sends nothing but hello and pair until the other end has proved it knows the code."""

    def __init__(
        self,
        net: Net,
        pc: PeerPc,
        code: str,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._net, self._pc, self._code = net, pc, code
        self._clock, self._sleep = clock, sleep
        self._http: http.client.HTTPConnection | None = None
        self._session = ""
        self._impostor = PeerRefused(
            f"that isn't {pc.name}, or its command was restarted; type the new code"
        )

    def send(self, call: Call) -> dict:
        """The answer to `call`. A dropped link is retried for 10 minutes from the first
        failure, so that a request which itself waited long is still retried; routes repeat.

        Raises:
            LinkLost: it stayed dropped.
            PeerRefused, OutOfSpace: the new PC said no.
            Refused: the two run different versions of fleet.
        """
        deadline = None
        pause = 1
        paired_again = False
        while True:
            try:
                if self._http is None or self._http.sock is None:
                    self.open()
                status, answer = self._exchange(call)
            except ssl.SSLCertVerificationError:
                self.close()
                raise self._impostor from None
            except (OSError, http.client.HTTPException):
                self.close()
                if deadline is None:
                    deadline = self._clock() + RETRY_FOR_S
                if self._clock() + pause > deadline:
                    raise LinkLost(f"{self._pc.name} stopped answering") from None
                self._sleep(pause)
                pause = min(pause * 2, MAX_PAUSE_S)
                continue
            if status == 200:
                return answer
            self.close()
            # A lost session: pair once more, which fails if the code has changed.
            if status == 403 and not paired_again:
                paired_again = True
                continue
            words = str(answer.get("error", f"error {status}"))
            raise OutOfSpace(words) if status == 507 else PeerRefused(words)

    def open(self) -> dict:
        """Connect and pair; returns the hello (name, platform, head).

        Raises:
            OSError, HTTPException: the link failed.
            PeerRefused: the other end doesn't know the code.
        """
        self.close()
        self._http = self._net.connect(self._pc, TIMEOUT_S)
        self._http.connect()
        # Never reconnect by itself: that would send without pairing.
        self._http.auto_open = 0
        status, hello = self._request("GET", "/v1/hello", None, {})
        if status != 200 or not isinstance(hello.get("nonce"), str):
            raise self._refuse()
        if hello.get("protocol") != PROTOCOL:
            self.close()
            raise Refused("the two PCs run different versions of fleet: update the older one")
        server, client = hello["nonce"], secrets.token_hex(NONCE_BYTES)
        proof = keyed(self._code, OLD_LABEL, server, client)
        body = json.dumps({"nonce": client, "proof": proof}).encode()
        status, answer = self._request("POST", "/v1/pair", body, {})
        expected = keyed(self._code, NEW_LABEL, server, client)
        if status != 200 or not same(str(answer.get("proof", "")), expected):
            raise self._refuse()
        self._session = keyed(self._code, SESSION_LABEL, server, client)
        return hello

    def close(self) -> None:
        if self._http is not None:
            self._http.close()
            self._http = None

    def _refuse(self) -> PeerRefused:
        self.close()
        return self._impostor

    def _exchange(self, call: Call) -> tuple[int, dict]:
        headers = {**call.headers, "X-Fleet-Session": self._session}
        headers["Content-Length"] = str(call.length)
        self._http.sock.settimeout(call.timeout_s)
        return self._request("POST", call.path, call.body(), headers)

    def _request(self, method: str, path: str, body, headers: dict) -> tuple[int, dict]:
        host = f"{self._pc.dns_name}:{SERVE_PORT}"
        self._http.request(method, path, body=body, headers={"Host": host, **headers})
        response = self._http.getresponse()
        data = response.read(MAX_ANSWER)
        try:
            answer = json.loads(data)
        except ValueError:
            answer = None
        if isinstance(answer, dict):
            return response.status, answer
        # Serve's own error page, when nothing listens behind it, is a dropped link.
        if response.status in (502, 503, 504):
            raise http.client.HTTPException("nothing behind the door")
        raise self._refuse()
