"""Packaged Windows/cross-platform sidecar entrypoint for PyInstaller bundle."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="SENTINEL AI Local Security Sidecar")
    parser.add_argument("--host", default=os.environ.get("SENTINEL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("SENTINEL_PORT", "8765")))
    args = parser.parse_args()

    # Enforce localhost-only binding
    bind_host = "127.0.0.1" if args.host in {"127.0.0.1", "localhost", "::1"} else "127.0.0.1"
    os.environ["SENTINEL_HOST"] = bind_host
    os.environ["SENTINEL_PORT"] = str(args.port)

    if getattr(sys, "frozen", False):
        bundle_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        if str(bundle_dir) not in sys.path:
            sys.path.insert(0, str(bundle_dir))
    else:
        project_root = Path(__file__).resolve().parent.parent
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))

    from backend.main import app

    uvicorn.run(app, host=bind_host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
