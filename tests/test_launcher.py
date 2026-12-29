"""Exercise the local launcher without starting a long-lived web server."""

import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tallydiff import __main__ as launcher


@pytest.mark.parametrize(
    ("args", "port"),
    [([], 8501), (["--port", "1"], 1), (["--port=65535"], 65535)],
)
def test_launch_uses_packaged_app_and_explicit_local_settings(monkeypatch, tmp_path, args, port):
    caller = tmp_path / "another project"
    caller.mkdir()
    (caller / "app.py").write_text("raise AssertionError", encoding="utf-8")
    monkeypatch.chdir(caller)
    monkeypatch.setenv("STREAMLIT_SERVER_ADDRESS", "0.0.0.0")
    monkeypatch.setenv("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "true")
    original_argv = sys.argv
    app = Path(launcher.__file__).resolve().with_name("app.py")

    def check_invocation(module, *, run_name, alter_sys):
        assert (module, run_name, alter_sys) == ("streamlit", "__main__", True)
        assert Path.cwd() == app.parent
        assert app.is_file()
        assert sys.argv[:3] == ["streamlit", "run", str(app)]
        assert set(sys.argv[3:]) == {
            "--server.address=127.0.0.1",
            f"--server.port={port}",
            "--server.headless=true",
            "--browser.serverAddress=127.0.0.1",
            f"--browser.serverPort={port}",
            "--browser.gatherUsageStats=false",
            "--client.toolbarMode=viewer",
            "--theme.primaryColor=#0B8075",
        }
        raise SystemExit(7)

    monkeypatch.setattr(launcher.runpy, "run_module", check_invocation)
    with pytest.raises(SystemExit) as exc:
        launcher.main(args)
    assert exc.value.code == 7
    assert sys.argv is original_argv
    assert Path.cwd() == caller


def test_only_automatic_browser_launch_moves_off_a_busy_port(monkeypatch, capsys):
    from streamlit import config

    original_argv, caller = sys.argv, Path.cwd()
    launches = []
    callbacks = []

    def subscribe(callback, *, force_connect):
        assert force_connect
        callbacks.append(callback)
        return lambda: callbacks.remove(callback)

    def capture(module, *, run_name, alter_sys):
        assert module == "streamlit"
        launches.append(dict(arg.split("=", 1) for arg in sys.argv[3:]))
        for callback in callbacks:
            callback()

    monkeypatch.setattr(config, "on_config_parsed", subscribe)
    monkeypatch.setattr(launcher.runpy, "run_module", capture)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        busy = listener.getsockname()[1]
        monkeypatch.setattr(launcher, "_DEFAULT_PORT", busy)
        launcher.main(["--open-browser"])
        with pytest.raises(SystemExit) as exc:
            launcher.main(["--open-browser", "--port", str(busy)])
        assert exc.value.code == 2
        captured = capsys.readouterr()
        assert f"could not use local port {busy}" in captured.err
        assert f"http://127.0.0.1:{busy}/" not in captured.out
        launcher.main([])
    launcher.main(["--open-browser"])
    launcher.main(["--open-browser", "--port", str(busy)])
    automatic, normal, available, explicit = launches
    assert callbacks == []
    assert 1 <= int(automatic["--server.port"]) <= 65535
    assert automatic["--server.port"] != str(busy)
    assert explicit["--server.port"] == normal["--server.port"] == str(busy)
    assert available["--server.port"] == str(busy)
    assert normal["--server.headless"] == "true"
    output = captured.out
    assert f"http://127.0.0.1:{automatic['--server.port']}/" in output
    assert "Ctrl+C" in output
    for options in (automatic, explicit, available):
        assert options["--server.headless"] == "false"
        assert options["--server.showEmailPrompt"] == "false"
        assert options["--logger.hideWelcomeMessage"] == "true"
        assert options["--browser.gatherUsageStats"] == "false"
        assert options["--server.address"] == options["--browser.serverAddress"] == "127.0.0.1"
        assert options["--server.port"] == options["--browser.serverPort"]
    assert sys.argv is original_argv
    assert Path.cwd() == caller


def test_fallback_respects_browser_path_and_protocol(monkeypatch, capsys):
    import streamlit

    options = {"server.sslCertFile": "cert.pem", "server.baseUrlPath": "/books/"}
    monkeypatch.setattr(streamlit, "get_option", options.__getitem__)
    launcher._print_browser_hint(6789)
    assert "https://127.0.0.1:6789/books" in capsys.readouterr().out


def test_port_selection_failure_stops_before_startup(monkeypatch, capsys):
    def fail(requested):
        raise OSError("no available ports")

    monkeypatch.setattr(launcher, "_browser_port", fail)
    monkeypatch.setattr(launcher.runpy, "run_module", lambda *a, **kw: pytest.fail("launched"))
    with pytest.raises(SystemExit) as exc:
        launcher.main(["--open-browser"])
    assert exc.value.code == 2
    assert "could not use local port" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [
        ["--port", "0"],
        ["--port", "-1"],
        ["--port", "65536"],
        ["--port", "1.5"],
        ["--port"],
        ["--open-browser", "--port", "0"],
        ["--open-browser=false"],
        ["--open"],
        ["--server.address=0.0.0.0"],
        ["--browser.gatherUsageStats=true"],
        ["--", "other.py"],
    ],
)
def test_bad_ports_and_extra_arguments_do_not_start_streamlit(monkeypatch, args):
    def unexpected_launch(*args, **kwargs):
        pytest.fail("Unexpected Streamlit launch")

    monkeypatch.setattr(launcher.runpy, "run_module", unexpected_launch)
    with pytest.raises(SystemExit) as exc:
        launcher.main(args)
    assert exc.value.code == 2


def test_module_help_outside_project(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-m", "tallydiff", "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert "python -m tallydiff" in result.stdout
    assert "--port" in result.stdout
    assert "--open-browser" in result.stdout
    assert "127.0.0.1" in result.stdout
