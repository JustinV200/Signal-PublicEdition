"""Open or shut the phone door: a second listener on 127.0.0.1, only while remote.json is valid.

`console serve` calls reload() once its local port is open, and the local
`console phone` route calls it again after `enable` or `disable`, so the door
follows the file without a restart. A missing file keeps it shut; an invalid
one too (logged). A port that won't bind shuts it with a feed note and never
stops the local server. The console never runs `tailscale serve` itself.
"""

import asyncio
import logging
from pathlib import Path

from aiohttp import web

from signal_console.appearance import start_phone_appearance
from signal_console.paths import LOOPBACK_HOST
from signal_console.phone import RemoteConfig, RemoteConfigError, door_note, load_remote_config
from signal_console.server.remote.access import PhoneAccess
from signal_console.server.remote.app import build_phone_app
from signal_console.server.services import Services

SHUTDOWN_TIMEOUT_S = 2.0
BIND_FAILED = "Phone access couldn't start: port {port} wouldn't open (see server.log)."

log = logging.getLogger(__name__)


class PhoneDoor:
    """Runs the phone door's app while the config allows it."""

    def __init__(
        self, services: Services, phone: PhoneAccess, web_dir: Path, config_path: Path
    ) -> None:
        """Wire the door, shut.

        Args:
            services: The running server's services.
            phone: The door's sessions, devices and limits (its `config` is kept current).
            web_dir: The built frontend.
            config_path: .state/remote.json.
        """
        self.phone = phone
        self._services = services
        self._web_dir = web_dir
        self._config_path = config_path
        self._runner: web.AppRunner | None = None

    async def reload(self) -> RemoteConfig | None:
        """Re-read remote.json and open, re-open or shut the door to match.

        Returns:
            The config the door is open with now, or None while it's shut.
        """
        try:
            wanted = load_remote_config(self._config_path)
        except RemoteConfigError as error:
            log.warning("phone door stays shut: %s", error)
            wanted = None
        if wanted == self.phone.config:
            return wanted
        await self._shut()
        if wanted is not None and not await self._open(wanted):
            self.phone.note(BIND_FAILED.format(port=wanted.listen_port))
            return None
        self.phone.note(door_note(self.phone.config))
        return self.phone.config

    async def close(self) -> None:
        """Shut the door (server shutdown); no note."""
        await self._shut()

    async def _open(self, config: RemoteConfig) -> bool:
        try:
            # A thread: the write locks .state down (icacls on Windows).
            await asyncio.to_thread(start_phone_appearance, self._services.appearance_path)
        except OSError:
            # The phone shows the default look until one is picked there.
            log.exception("couldn't save the phone's own look")
        app = build_phone_app(self._services, self.phone, config, self._web_dir)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=SHUTDOWN_TIMEOUT_S)
        await runner.setup()
        try:
            await web.TCPSite(runner, LOOPBACK_HOST, config.listen_port).start()
        except OSError:
            log.exception("phone door couldn't listen on port %d", config.listen_port)
            await runner.cleanup()
            return False
        self._runner = runner
        self.phone.config = config
        log.info("phone door on %s:%d for %s", LOOPBACK_HOST, config.listen_port, config.host)
        return True

    async def _shut(self) -> None:
        # Disabling (or re-opening with a new config) signs every phone page out.
        if self.phone.config is not None:
            self.phone.sign_out_pages()
        self.phone.config = None
        if self._runner is not None:
            runner, self._runner = self._runner, None
            await runner.cleanup()
