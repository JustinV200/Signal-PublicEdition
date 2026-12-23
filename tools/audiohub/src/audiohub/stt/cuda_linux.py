"""Makes the pip-installed NVIDIA cuBLAS/cuDNN libraries loadable on Linux.

The counterpart of `cuda_dlls.py`. CTranslate2 loads these by bare name on
first GPU use, which only searches the system's library folders, not the
wheels' `site-packages/nvidia/<lib>/lib`. Loading each one by full path with
RTLD_GLOBAL first makes the later load by name find it, with no
LD_LIBRARY_PATH.
"""

import ctypes
import logging
from collections.abc import Callable, Iterable
from pathlib import Path

from audiohub.stt.cuda_dlls import nvidia_package_roots

logger = logging.getLogger(__name__)

# In load order: cublas needs cublasLt.
LIBRARIES = ("libcublasLt.so.12", "libcublas.so.12", "libcudnn.so.9")

# Libraries loaded by this process, so a second call does nothing.
_loaded: dict[str, Path] = {}


def preload_nvidia_libs(
    search_roots: Iterable[Path] | None = None,
    load: Callable[..., object] = ctypes.CDLL,
) -> list[Path]:
    """Load the NVIDIA wheel libraries once per process.

    A library that is absent or won't load is logged, not raised: the model
    loader then falls back to the CPU.

    Args:
        search_roots: Folders holding `<lib>/lib`. Defaults to the install
            locations of the `nvidia` namespace package.
        load: Loads one library (tests pass a fake).

    Returns:
        The libraries newly loaded by this call.
    """
    roots = list(search_roots) if search_roots is not None else nvidia_package_roots()
    newly_loaded: list[Path] = []
    for name in LIBRARIES:
        if name in _loaded:
            continue
        path = next((found for root in roots for found in sorted(root.glob(f"*/lib/{name}"))), None)
        if path is None:
            logger.warning("NVIDIA library %s not found; CUDA STT will likely fail", name)
            continue
        try:
            load(str(path), mode=ctypes.RTLD_GLOBAL)
        except OSError:
            logger.warning("could not load %s; CUDA STT will likely fail", path, exc_info=True)
            continue
        _loaded[name] = path
        newly_loaded.append(path)
    return newly_loaded
