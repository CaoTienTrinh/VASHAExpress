"""Compatibility launcher for the production Next.js build."""
from pathlib import Path
from shutil import which
from subprocess import call

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    node = which("node")
    if not node or not (root / ".next" / "BUILD_ID").exists():
        raise SystemExit("Install Node.js and run npm ci && npm run build first.")
    raise SystemExit(call([node, "node_modules/next/dist/bin/next", "start",
                           "-H", "127.0.0.1", "-p", "3000"], cwd=root))
