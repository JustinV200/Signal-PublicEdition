"""The gmcli build this platform runs when rcs.toml doesn't name one: version, hash and path.

gmcli v1.2.0 (commit 8ed8eaf6), built from source with the recipe in tools/rcs/README.md.
The build is reproducible, one hash per target; only windows/amd64 and linux/amd64 are pinned.
"""

import os

PINNED_GMCLI_VERSION = "v1.2.0"
_WINDOWS_SHA256 = "727262b2802e30471771efb520facb0cfc04f261afd9816218e07870f6d602c3"
_LINUX_SHA256 = "b2e0003da60f346f79825297aab0dc513ad2e7f136c2dda764061a7cca245ef3"
PINNED_GMCLI_SHA256 = _WINDOWS_SHA256 if os.name == "nt" else _LINUX_SHA256
DEFAULT_ENGINE_COMMAND = (".state/bin/gmcli.exe",) if os.name == "nt" else (".state/bin/gmcli",)
