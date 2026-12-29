"""Run the source launcher without touching installed packages or opening a browser."""

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest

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
    )


def test_partial_extraction(source_folder):
    (source_folder / "uv.lock").unlink()
    reply = _start(source_folder)
    assert reply.returncode != 0
    assert "Extract the entire TallyDiff ZIP" in reply.stdout


def test_no_package_manager(source_folder):
    reply = _start(source_folder)
    assert reply.returncode != 0
    assert "docs.astral.sh/uv/" in reply.stdout


@pytest.mark.parametrize("exit_code", [0, 1, -1])
def test_launch_from_other_directory(source_folder, exit_code):
    _fake_command(source_folder / "tools/Scripts/uv.exe")
    (source_folder / "run").write_text(
        f"import sys\nprint('ARGS', *sys.argv[1:])\nsys.exit({exit_code})\n"
    )
    reply = _start(source_folder)
    assert reply.returncode == int(exit_code != 0), reply
    assert "ARGS --locked --no-dev python -I -m tallydiff --open-browser" in reply.stdout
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
    installed = answer == "Y" and exit_code == 0
    assert ("INSTALL --id=astral-sh.uv -e --source winget" in reply.stdout) == (answer == "Y")
    assert ("Please reopen" in reply.stdout) == installed
    assert ("docs.astral.sh/uv/" in reply.stdout) == (not installed)
    assert (reply.returncode == 0) == installed
