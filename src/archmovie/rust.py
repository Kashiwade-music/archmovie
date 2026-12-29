"""Build and run a small Rust program, to take the numbers in a video from the real code."""

import os
import subprocess
from pathlib import Path


def build(crate: Path, work: Path, name: str | None = None) -> Path:
    """Build the crate in release mode under work and return its executable (name: the crate folder's by default)."""
    target = Path(work).resolve() / "cargo"
    cmd = ["cargo", "build", "--release", "--quiet", "--manifest-path", str(Path(crate) / "Cargo.toml")]
    subprocess.run(cmd, check=True, env=os.environ | {"CARGO_TARGET_DIR": str(target)})
    suffix = ".exe" if os.name == "nt" else ""
    return target / "release" / f"{name or Path(crate).resolve().name}{suffix}"


def run(exe: Path, *args: object) -> None:
    subprocess.run([str(exe), *map(str, args)], check=True)
