"""Run TallyDiff in a local browser session."""

import argparse
import errno
import runpy
import socket
import sys
from contextlib import ExitStack, chdir
from pathlib import Path

_DEFAULT_PORT = 8501
_LOOPBACK = "127.0.0.1"


def _browser_port(requested: int | None) -> int:
    """Check the requested port before displaying it. Only the default can move."""
    with socket.socket() as probe:
        try:
            probe.bind((_LOOPBACK, requested or _DEFAULT_PORT))
        except OSError as exc:
            # Windows can report a reserved port as access denied.
            if requested is not None or exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
        else:
            return probe.getsockname()[1]
    with socket.socket() as probe:
        probe.bind((_LOOPBACK, 0))
        return probe.getsockname()[1]


def _print_browser_hint(port: int) -> None:
    from streamlit import get_option

    scheme = "https" if get_option("server.sslCertFile") else "http"
    path = get_option("server.baseUrlPath").strip("/")
    print(
        "Wait for the server to start. If no tab opens, visit "
        f"{scheme}://{_LOOPBACK}:{port}/{path}\n"
        "Save your review before pressing Ctrl+C to stop TallyDiff.",
        flush=True,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m tallydiff",
        description="Start TallyDiff on 127.0.0.1. Open the printed URL and press Ctrl+C to stop.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--port", type=int, help=f"local port from 1 to 65535 (default: {_DEFAULT_PORT})"
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="open the app after startup and choose a free port if the default is busy "
        "and --port was omitted",
    )
    args = parser.parse_args(argv)
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    port = args.port or _DEFAULT_PORT
    if args.open_browser:
        try:
            port = _browser_port(args.port)
        except OSError as exc:
            parser.error(f"could not use local port {port}: {exc}")

    app = Path(__file__).resolve().with_name("app.py")
    # Invoke the public 'python -m streamlit' CLI in the foreground so that stopping
    # the launcher also stops the server. Ignore unrelated project settings in cwd.
    previous_argv = sys.argv
    try:
        with chdir(app.parent), ExitStack() as cleanup:
            sys.argv = [
                "streamlit",
                "run",
                str(app),
                f"--server.address={_LOOPBACK}",
                f"--server.port={port}",
                "--server.headless=false" if args.open_browser else "--server.headless=true",
                f"--browser.serverAddress={_LOOPBACK}",
                f"--browser.serverPort={port}",
                "--browser.gatherUsageStats=false",
                "--client.toolbarMode=viewer",
                "--theme.primaryColor=#0B8075",
            ]
            # Streamlit opens the configured URL only after binding successfully.
            if args.open_browser:
                from streamlit import config

                # Hide developer setup prompts in both the browser and terminal.
                # Streamlit also hides its URL banner, so supply the fallback here.
                sys.argv.extend(
                    ["--server.showEmailPrompt=false", "--logger.hideWelcomeMessage=true"]
                )
                # Reading settings before the CLI parses its flags causes a
                # spurious server configuration change and restart warning.
                cleanup.callback(
                    config.on_config_parsed(lambda: _print_browser_hint(port), force_connect=True)
                )
            runpy.run_module("streamlit", run_name="__main__", alter_sys=True)
    finally:
        sys.argv = previous_argv


if __name__ == "__main__":
    main()
