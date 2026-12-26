"""Reject local runtime files in the Git index without reading their contents."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def local_only(path: Path) -> bool:
    name = path.name.lower()
    return (
        (name != ".env.example" and (name.startswith(".env.") or name.endswith(".env")))
        or name.endswith((".key", ".p12", ".pfx", ".duckdb"))
        or bool(set(path.parts) & {".local-storage", "de-samples", ".venv", "__pycache__"})
    )


def main():
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "."], cwd=ROOT)
    blocked = [p for p in files.decode().split("\0") if p and local_only(Path(p))]
    if blocked:
        raise SystemExit("Local files tracked in backend:\n" + "\n".join(blocked))


if __name__ == "__main__":
    main()
