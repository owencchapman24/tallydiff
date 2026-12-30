"""Exercise the verified Windows preview. By default, capture the browser request."""

import argparse
import errno
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from scripts.build_windows_preview import verify_preview

LOOPBACK = "127.0.0.1"
START = r"TallyDiff\Start TallyDiff.cmd"
SAMPLE = """
from pathlib import Path
from streamlit.testing.v1 import AppTest
import tallydiff

# Windows TEMP can use an 8.3 alias even when imports use the long path.
project = Path.cwd().resolve(strict=True)
script = Path(tallydiff.__file__).resolve(strict=True).with_name("app.py")
if script != project / "src/tallydiff/app.py":
    raise RuntimeError(f"Imported TallyDiff outside the preview: {script}")
app = AppTest.from_file(str(script), default_timeout=30).run()
app.toggle(key="use_sample").set_value(True).run()
for key in ("to_mapping", "use_sample_columns", "to_run", "run"):
    app.button(key=key).click().run()
result = app.session_state.completed[1]
if app.exception or result.control_difference != 245 or len(result.exceptions) != 3:
    raise RuntimeError("Unexpected sample reconciliation")
print("Installed sample: +245 and 3 exceptions")
"""


def _environment(work: Path) -> dict[str, str]:
    uv = shutil.which("uv.exe")
    if not uv:
        raise RuntimeError("Install uv and put uv.exe on PATH before testing the preview")
    python = str(Path(sys.base_prefix, "python.exe").resolve(strict=True))
    handler = work / "capture.py"
    handler.write_text(
        "from pathlib import Path\nimport sys\n"
        "Path(__file__).with_suffix('.txt').write_text(sys.argv[1], encoding='ascii')\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    for key in ("VIRTUAL_ENV", "UV_PROJECT", "UV_DIRECTORY", "UV_OFFLINE"):
        env.pop(key, None)
    env.update(
        PATH=os.pathsep.join(
            [str(Path(uv).resolve().parent), str(Path(python).parent), env["PATH"]]
        ),
        USERPROFILE=str(work),
        LOCALAPPDATA=str(work / "local"),
        UV_CACHE_DIR=str(work / "cache"),
        UV_PROJECT_ENVIRONMENT=str(work / "TallyDiff/app/.venv"),
        UV_PYTHON=python,
        UV_PYTHON_DOWNLOADS="never",
        BROWSER=f'"{python}" -I "{handler}" "%s"',
    )
    # Refuse to start if webbrowser would use a system browser or misparse a path.
    check = (
        "import sys, webbrowser\n"
        "b = webbrowser.get()\n"
        "if [b.name, *b.args] != sys.argv[1:]: raise RuntimeError('Unsafe browser handler')\n"
        "if not b.open('about:blank'): raise RuntimeError('Browser capture failed')\n"
    )
    subprocess.run(
        [python, "-I", "-c", check, python, "-I", handler, "%s"],
        cwd=work,
        env=env,
        timeout=15,
        check=True,
    )
    if handler.with_suffix(".txt").read_text(encoding="ascii") != "about:blank":
        raise RuntimeError("Browser capture returned the wrong address")
    return env


def _clean_environment(work: Path) -> dict[str, str]:
    # Never answer an installer prompt on a developer's PC or a self-hosted runner.
    if (
        os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or os.environ.get("GITHUB_EVENT_NAME") != "push"
        or os.environ.get("GITHUB_REF") != "refs/heads/v1.0-dev"
    ):
        raise RuntimeError("Clean installation requires a disposable GitHub-hosted runner")
    system = Path(os.environ["SYSTEMROOT"])
    local = Path(os.environ["LOCALAPPDATA"], "Microsoft")
    winget = local / "WindowsApps/winget.exe"
    subprocess.run([winget, "--version"], check=True, timeout=30)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("UV_", "PYTHON")) and k not in {"BROWSER", "VIRTUAL_ENV"}
    }
    env.update(
        PATH=os.pathsep.join(map(str, (system / "System32", system))),
        UV_PYTHON_PREFERENCE="only-managed",
        UV_PYTHON_INSTALL_DIR=str(work / "runtimes"),
        UV_PYTHON_BIN_DIR=str(work / "bin"),
        UV_CACHE_DIR=str(work / "cache"),
    )
    if (
        shutil.which("uv.exe", path=env["PATH"])
        or Path(env["USERPROFILE"], ".local/bin/uv.exe").exists()
        or (local / "WinGet/Links/uv.exe").exists()
    ):
        raise RuntimeError("uv is already available to the launcher")
    return env


def _check_browser(port: int) -> bool:
    # An OS browser association can be unavailable in a noninteractive session.
    # Report that separately from installer and server failures.
    script = f"""
    for ($i = 0; $i -lt 15; $i++) {{
        $clients = Get-NetTCPConnection -RemoteAddress 127.0.0.1 -RemotePort {port} `
            -State Established -ErrorAction SilentlyContinue
        foreach ($client in $clients) {{
            $name = (Get-Process -Id $client.OwningProcess -ErrorAction SilentlyContinue).Name
            if ($name -in 'msedge','chrome','firefox') {{
                Write-Output $name
                exit 0
            }}
        }}
        Start-Sleep -Seconds 1
    }}
    exit 0
    """
    shell = Path(os.environ["SYSTEMROOT"], "System32/WindowsPowerShell/v1.0/powershell.exe")
    result = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=60,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    browser = result.stdout.strip()
    if browser.lower() in {"msedge", "chrome", "firefox"}:
        print(f"Default browser connected on port {port} ({browser})", flush=True)
        return True
    print("::warning::No default browser connection observed on the hosted runner")
    return False


def _stop_launcher(
    process: subprocess.Popen, system: Path, healthy_port: int | None, browser_connected: bool
) -> None:
    # Target only our live cmd.exe tree. The port is evidence of shutdown, never a PID lookup.
    cleanup = None
    if process.poll() is None:
        cleanup = subprocess.run(
            [system / "taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
            timeout=20,
            stdout=subprocess.DEVNULL,
        )
    process.wait(timeout=10)
    if healthy_port is not None:
        deadline = time.monotonic() + 10
        while True:
            try:
                with socket.create_connection((LOOPBACK, healthy_port), timeout=4):
                    pass
            except ConnectionRefusedError:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Preview still listening on port {healthy_port}")
            time.sleep(0.2)
    if cleanup is not None and cleanup.returncode:
        # On hosted Windows, taskkill can report a child it couldn't terminate after
        # launching Edge. Only tolerate that status after verifying both shutdowns.
        if cleanup.returncode != 255 or healthy_port is None or not browser_connected:
            cleanup.check_returncode()
        print("::warning::taskkill exited 255, but the launcher and preview server stopped")


def _with_installed_uv(env: dict[str, str]) -> dict[str, str]:
    """Pick up the WinGet entry a newly opened window would inherit."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        path, _ = winreg.QueryValueEx(key, "Path")
    location = shutil.which("uv.exe", path=os.path.expandvars(path))
    root = Path(env["LOCALAPPDATA"], "Microsoft/WinGet")
    if not location or not Path(location).is_relative_to(root):
        raise RuntimeError("No user WinGet installation of uv found after restart request")
    return env | {"PATH": str(Path(location).parent) + os.pathsep + env["PATH"]}


def _launch(work: Path, env: dict[str, str], *, phase: str) -> bool:
    """Return true only if a successful installation asks for a new window."""
    install = phase == "WinGet installation"
    offline = phase == "Offline restart"
    system = Path(env["SYSTEMROOT"], "System32")
    log = work / "start.log"
    capture = work / "capture.txt"
    capture.unlink(missing_ok=True)
    healthy_port = None
    browser_connected = False
    with log.open("wb") as output:
        process = subprocess.Popen(
            [system / "cmd.exe", "/d", "/c", "call", START],
            cwd=work,
            env=env | {"UV_OFFLINE": "1"} if offline else env,
            stdin=subprocess.PIPE if install else subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            if install:
                process.stdin.write(b"Y\n")
                process.stdin.close()
            deadline = time.monotonic() + (60 if offline else 240)
            while process.poll() is None and time.monotonic() < deadline:
                if install or phase == "Reopen after installation":
                    output_text = log.read_text(errors="replace")
                    hint = re.search(r"visit (http://127\.0\.0\.1:(\d+))/", output_text)
                    if not hint:
                        time.sleep(0.5)
                        continue
                    if (
                        install
                        and "Install uv with Windows Package Manager now?" not in output_text
                    ):
                        raise RuntimeError("WinGet prompt missing")
                    url = hint[1]
                    browser_connected = _check_browser(int(hint[2]))
                    break
                elif capture.exists() and capture.stat().st_size:
                    url = capture.read_text(encoding="ascii").rstrip("/")
                    break
                time.sleep(0.2)
            else:
                if install and process.returncode == 0:
                    log_text = log.read_text(errors="replace")
                    if (
                        "Install uv with Windows Package Manager now?" in log_text
                        and "Please reopen Start TallyDiff" in log_text
                    ):
                        return True
                raise RuntimeError(f"{phase} failed or timed out")
            match = re.fullmatch(r"http://127\.0\.0\.1:(\d+)", url)
            if not match or int(match[1]) == 8501:
                raise RuntimeError(f"Unexpected browser address: {url!r}")
            if f"visit {url}/" not in log.read_text(errors="replace"):
                raise RuntimeError("Printed URL differs from the captured browser target")
            with closing(HTTPConnection(LOOPBACK, int(match[1]), timeout=10)) as connection:
                connection.request("GET", "/_stcore/health")
                response = connection.getresponse()
                if response.status != 200 or response.read() != b"ok":
                    raise RuntimeError("Streamlit health check failed")
            healthy_port = int(match[1])
            print(f"{phase}: {url} healthy", flush=True)
            return False
        except Exception:
            print(log.read_text(errors="replace")[-2000:], file=sys.stderr)
            raise
        finally:
            _stop_launcher(process, system, healthy_port, browser_connected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"))
    parser.add_argument(
        "--clean-install", action="store_true", help="Install uv via WinGet on hosted CI only"
    )
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("The Windows preview smoke test requires Windows")
    # Consume the exact bytes verified against this checkout, without reopening the ZIP.
    verified = verify_preview(args.dist_dir)
    with tempfile.TemporaryDirectory(prefix="TD & ") as temp:
        work = Path(temp)
        with ZipFile(BytesIO(verified)) as archive:
            archive.extractall(work)
        env = _clean_environment(work) if args.clean_install else _environment(work)
        with socket.socket() as guard:
            try:
                guard.bind((LOOPBACK, 8501))
                guard.listen()
            except OSError as exc:
                if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                    raise
            if args.clean_install:
                if _launch(work, env, phase="WinGet installation"):
                    _launch(work, _with_installed_uv(env), phase="Reopen after installation")
            else:
                _launch(work, env, phase="First launch")
                _launch(work, env, phase="Offline restart")
        project = work / "TallyDiff/app"
        sample = SAMPLE
        if args.clean_install:
            sample += """
import sys
if not Path(sys.base_prefix).resolve(strict=True).is_relative_to(project.parents[1] / 'runtimes'):
    raise RuntimeError("Expected a freshly downloaded Python")
if not (3, 12) <= sys.version_info[:2] < (3, 15):
    raise RuntimeError("Expected Python with a locked Windows PyArrow wheel")
print("Fresh managed Python", sys.version)
"""
        subprocess.run(
            [project / ".venv/Scripts/python.exe", "-I", "-"],
            cwd=project,
            env=env,
            input=sample,
            text=True,
            check=True,
            timeout=90,
        )


if __name__ == "__main__":
    main()
