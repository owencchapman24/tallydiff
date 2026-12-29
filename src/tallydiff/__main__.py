"""Run TallyDiff in a local browser session."""

import argparse
import runpy
import sys
from contextlib import chdir
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m tallydiff",
        description="Start TallyDiff on 127.0.0.1. Open the printed URL and press Ctrl+C to stop.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--port", type=int, default=8501, help="local port from 1 to 65535 (default: 8501)"
    )
    port = parser.parse_args(argv).port
    if not 1 <= port <= 65535:
        parser.error("--port must be between 1 and 65535")

    app = Path(__file__).resolve().with_name("app.py")
    # Invoke the public 'python -m streamlit' CLI in the foreground so that stopping
    # the launcher also stops the server. Ignore unrelated project settings in cwd.
    previous_argv = sys.argv
    try:
        with chdir(app.parent):
            sys.argv = [
                "streamlit",
                "run",
                str(app),
                "--server.address=127.0.0.1",
                f"--server.port={port}",
                "--server.headless=true",
                "--browser.serverAddress=127.0.0.1",
                f"--browser.serverPort={port}",
                "--browser.gatherUsageStats=false",
                "--client.toolbarMode=viewer",
                "--theme.primaryColor=#0B8075",
            ]
            runpy.run_module("streamlit", run_name="__main__", alter_sys=True)
    finally:
        sys.argv = previous_argv


if __name__ == "__main__":
    main()
