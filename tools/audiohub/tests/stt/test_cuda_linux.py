"""Tests for audiohub.stt.cuda_linux with fake library files and a fake loader."""

from pathlib import Path

from audiohub.stt import cuda_linux


def test_loads_in_order_once_and_a_failure_is_not_raised(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(cuda_linux, "_loaded", {})
    for folder, name in zip(("cublas", "cublas", "cudnn"), cuda_linux.LIBRARIES, strict=True):
        lib_dir = tmp_path / folder / "lib"
        lib_dir.mkdir(parents=True, exist_ok=True)
        (lib_dir / name).write_bytes(b"")
    attempts: list[str] = []

    def load(path: str, mode: int) -> None:
        attempts.append(Path(path).name)
        if path.endswith("libcublas.so.12"):
            raise OSError("broken library")

    loaded = cuda_linux.preload_nvidia_libs([tmp_path], load=load)
    assert attempts == list(cuda_linux.LIBRARIES)
    assert [path.name for path in loaded] == ["libcublasLt.so.12", "libcudnn.so.9"]
    assert cuda_linux.preload_nvidia_libs([tmp_path], load=load) == []
    assert attempts.count("libcudnn.so.9") == 1
