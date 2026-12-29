"""Exercise the local launcher without starting a long-lived web server."""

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


@pytest.mark.parametrize(
    "args",
    [
        ["--port", "0"],
        ["--port", "-1"],
        ["--port", "65536"],
        ["--port", "1.5"],
        ["--port"],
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
    assert "127.0.0.1" in result.stdout
