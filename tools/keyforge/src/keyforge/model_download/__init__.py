"""Downloads KeyForge's trained model (release v1.0.0) into the configured model folder."""

from keyforge.model_download.fetch import DownloadError, download_model
from keyforge.model_download.release import FILES, VERSION

__all__ = ["DownloadError", "FILES", "VERSION", "download_model"]
