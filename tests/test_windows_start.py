"""Run the source launcher without touching installed packages or opening a browser."""

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from scripts import windows_preview_smoke
from scripts.windows_preview_smoke import _clean_environment

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Explorer launcher")
START = Path(__file__).resolve().parents[1] / "Start TallyDiff.cmd"


def _fake_command(target: Path) -> None:
    # A venv's small redirector runs the first argument (run or install)
    # as a Python script. No package manager is invoked.
    venv.EnvBuilder().create(target.parent.parent)
    shutil.copyfile(target.parent.parent / "Scripts/python.exe", target)


@pytest.fixture
def source_folder(tmp_path):
    project = tmp_path / "TallyDiff & accounts !"
    (project / "src/tallydiff").mkdir(parents=True)
    shutil.copyfile(START, project / START.name)
    for name in ("uv.lock", "pyproject.toml", "src/tallydiff/__main__.py"):
        (project / name).touch()
    return project


def _start(folder: Path, answer="N"):
    env = os.environ.copy()
    env.update(
        USERPROFILE=str(folder / "user"),
        LOCALAPPDATA=str(folder / "local"),
        PATH=str(folder / "tools/Scripts"),
    )
    return subprocess.run(
        [env["COMSPEC"], "/d", "/c", "call", str(folder / START.name)],
        cwd=folder.parent,
        env=env,
        input=answer + "\n",
        capture_output=True,
        text=True,
        errors="replace",
        timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("GITHUB_ACTIONS", "false"),
        ("RUNNER_ENVIRONMENT", "self-hosted"),
        ("GITHUB_EVENT_NAME", "pull_request"),
        ("GITHUB_REF", "refs/heads/main"),
    ],
)
def test_clean_install_is_limited_to_disposable_development_runs(tmp_path, monkeypatch, key, value):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/v1.0-dev")
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError, match="disposable"):
        _clean_environment(tmp_path)


def test_partial_extraction(source_folder):
    (source_folder / "uv.lock").unlink()
    reply = _start(source_folder)
    assert reply.returncode != 0
    assert "Extract the entire TallyDiff ZIP" in reply.stdout


def test_smoke_recognizes_a_successful_install_that_needs_a_new_window(source_folder, monkeypatch):
    monkeypatch.setattr(windows_preview_smoke, "START", START.name)
    shim = source_folder / "local/Microsoft/WindowsApps/winget.exe"
    shim.parent.mkdir(parents=True)
    _fake_command(shim)
    (source_folder / "install").write_text("print('WinGet stand-in')\n")
    env = os.environ | {
        "USERPROFILE": str(source_folder / "user"),
        "LOCALAPPDATA": str(source_folder / "local"),
        "PATH": str(source_folder / "empty"),
    }
    assert windows_preview_smoke._launch(source_folder, env, phase="WinGet installation")
    assert "WinGet stand-in" in (source_folder / "start.log").read_text()


@pytest.mark.parametrize("browser,connected", [("msedge\n", True), ("", False)])
def test_browser_check_distinguishes_a_real_connection(monkeypatch, browser, connected):
    probe = Mock(return_value=subprocess.CompletedProcess([], 0, stdout=browser))
    monkeypatch.setattr(subprocess, "run", probe)
    assert windows_preview_smoke._check_browser(61234) is connected


@pytest.fixture
def cleanup(monkeypatch, tmp_path):
    launcher = Mock(pid=456)
    launcher.poll.return_value = None
    kill = Mock(return_value=subprocess.CompletedProcess([], 255))
    connect = MagicMock(side_effect=ConnectionRefusedError)
    monkeypatch.setattr(subprocess, "run", kill)
    monkeypatch.setattr(windows_preview_smoke.socket, "create_connection", connect)
    return launcher, tmp_path, kill, connect


def test_child_cleanup_warning_requires_verified_shutdown(cleanup, capsys):
    launcher, system, kill, connect = cleanup
    windows_preview_smoke._stop_launcher(launcher, system, 61234, True)
    assert kill.call_args.args[0] == [system / "taskkill.exe", "/PID", "456", "/T", "/F"]
    launcher.wait.assert_called_once_with(timeout=10)
    connect.assert_called_once_with(("127.0.0.1", 61234), timeout=4)
    assert "::warning::taskkill exited 255" in capsys.readouterr().out


@pytest.mark.parametrize(
    "code,port,connected", [(255, None, True), (255, 61234, False), (1, 61234, True)]
)
def test_other_cleanup_errors_remain_fatal(cleanup, code, port, connected):
    launcher, system, kill, _ = cleanup
    kill.return_value.returncode = code
    with pytest.raises(subprocess.CalledProcessError):
        windows_preview_smoke._stop_launcher(launcher, system, port, connected)


def test_cleanup_rejects_a_live_launcher_or_inconclusive_connection(cleanup):
    launcher, system, _, connect = cleanup
    launcher.wait.side_effect = subprocess.TimeoutExpired("cmd", 10)
    with pytest.raises(subprocess.TimeoutExpired):
        windows_preview_smoke._stop_launcher(launcher, system, 61234, True)
    connect.assert_not_called()
    launcher.wait.side_effect = None
    connect.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        windows_preview_smoke._stop_launcher(launcher, system, 61234, True)


@pytest.mark.parametrize("code", [0, 255])
def test_cleanup_rejects_a_server_still_listening(cleanup, monkeypatch, code):
    launcher, system, kill, connect = cleanup
    kill.return_value.returncode = code
    connect.side_effect = None
    clock = Mock()
    clock.monotonic.side_effect = [0, 11]
    monkeypatch.setattr(windows_preview_smoke, "time", clock)
    with pytest.raises(RuntimeError, match="still listening"):
        windows_preview_smoke._stop_launcher(launcher, system, 61234, True)


def test_no_package_manager(source_folder):
    reply = _start(source_folder)
    assert reply.returncode != 0
    assert "docs.astral.sh/uv/" in reply.stdout


def test_overlapping_source_and_preview_require_a_fresh_folder(source_folder):
    (source_folder / "app").mkdir()
    (source_folder / "app/pyproject.toml").touch()
    reply = _start(source_folder)
    assert reply.returncode != 0
    assert "new, empty folder" in reply.stdout
    assert "Starting TallyDiff" not in reply.stdout


def test_preview_starts_from_the_app_subfolder(source_folder):
    app = source_folder / "app"
    (app / "src/tallydiff").mkdir(parents=True)
    for name in ("uv.lock", "pyproject.toml", "src/tallydiff/__main__.py"):
        (app / name).touch()
    (source_folder / "pyproject.toml").unlink()
    _fake_command(source_folder / "tools/Scripts/uv.exe")
    (app / "run").write_text("import sys\nprint('PREVIEW', *sys.argv[1:])\n")
    reply = _start(source_folder)
    assert reply.returncode == 0, reply
    args = "PREVIEW --locked --no-dev --python >=3.12,<3.15 python -I -m tallydiff --open-browser"
    assert args in reply.stdout
    (app / "uv.lock").unlink()
    reply = _start(source_folder)
    assert reply.returncode != 0 and "Extract the entire TallyDiff ZIP" in reply.stdout


@pytest.mark.parametrize("exit_code", [0, 1, -1])
def test_launch_from_other_directory(source_folder, exit_code):
    _fake_command(source_folder / "tools/Scripts/uv.exe")
    (source_folder / "run").write_text(
        f"import sys\nprint('ARGS', *sys.argv[1:])\nsys.exit({exit_code})\n"
    )
    reply = _start(source_folder)
    assert reply.returncode == int(exit_code != 0), reply
    args = "ARGS --locked --no-dev --python >=3.12,<3.15 python -I -m tallydiff --open-browser"
    assert args in reply.stdout
    assert ("TallyDiff stopped" in reply.stdout) == bool(exit_code)


@pytest.mark.parametrize(
    ("answer", "exit_code"), [("N", 0), ("Y", 0), ("Y", 1), ("Y", -1978335212)]
)
def test_install_requires_explicit_consent_and_success(source_folder, answer, exit_code):
    shim = source_folder / "local/Microsoft/WindowsApps/winget.exe"
    shim.parent.mkdir(parents=True)
    _fake_command(shim)
    (source_folder / "install").write_text(
        f"import sys\nprint('INSTALL', *sys.argv[1:])\nsys.exit({exit_code})\n"
    )
    reply = _start(source_folder, answer)
    assert "Install uv with Windows Package Manager now?" in reply.stdout + reply.stderr
    installed = answer == "Y" and exit_code == 0
    command = "INSTALL --id=astral-sh.uv -e --source winget --scope user"
    assert (command in reply.stdout) == (answer == "Y")
    assert ("Please reopen" in reply.stdout) == installed
    assert ("docs.astral.sh/uv/" in reply.stdout) == (not installed)
    assert (reply.returncode == 0) == installed
