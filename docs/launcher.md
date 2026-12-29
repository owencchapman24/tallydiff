# Run TallyDiff locally

## Windows development preview

1. Get the [v1.0 development ZIP](https://github.com/owencchapman24/tallydiff/archive/refs/heads/v1.0-dev.zip).
   This preview tracks the development branch. In File Explorer, right-click
   the ZIP and select **Extract All**. Choose a folder where you can save files.
2. Open the extracted folder containing `uv.lock` and double-click
   **Start TallyDiff.cmd**. Windows may hide the `.cmd` extension.
3. If TallyDiff needs **uv**, the tool that sets up Python and the required
   packages, you can press **Y** to install it through Windows Package Manager.
   Press **N** to stop. If Windows Package Manager is unavailable, follow
   [the uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)
   or ask your IT team to install uv. Reopen the launcher if prompted.
4. Allow time for the first download. Keep the window open. When the app is
   ready, your browser should open automatically. If it stays closed, open
   the local address printed in the window.

For a first reconciliation, select **Try sample files** and **Continue to
mapping**. Read the three pairs, choose **Use sample columns** and check
the selections. Choose **Continue to run** and **Run reconciliation**.
The three exceptions explain why File A totals **245 more** than File B.
Select an exception to see the original invoice amounts.

Use **Start TallyDiff** again the next time. Save your review before
stopping the app. Closing the tab alone leaves the server running.

## First installation from the v0.9.0 release

For a reproducible installation, use the latest tested tag and its lockfile.
Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then
[download the v0.9.0 source archive](https://github.com/owencchapman24/tallydiff/archive/refs/tags/v0.9.0.zip)
and extract it. In a terminal, open the extracted folder that contains
`pyproject.toml` and `uv.lock`. If you use Git, you can get the same files with

```sh
git clone --branch v0.9.0 --single-branch https://github.com/owencchapman24/tallydiff.git
cd tallydiff
```

The commands above select the stable tag. To test changes on a development
branch, run the next command from your existing development checkout.

## Start from the project folder

With [uv](https://docs.astral.sh/uv/) installed, run this command in the folder
containing `pyproject.toml`.

```sh
uv run --locked tallydiff
```

The first run may download Python and the locked dependencies. The project
requires Python 3.12 or newer. You can use the same command on subsequent runs.
The equivalent module command is `uv run --locked python -m tallydiff`.

In the development preview, add `--open-browser` to either command for
automatic opening. With this option the launcher chooses another local port
if 8501 is busy. Specifying `--port` always requests that exact port.

## Start from an installed wheel

If you have a built wheel, open a terminal in the folder that contains it.
These commands create a separate environment and install the wheel with
compatible dependencies. Use the source instructions above for the exact
dependency versions tested with the release.

```sh
uv venv --python 3.12
uv pip install --python .venv ./tallydiff-0.9.0-py3-none-any.whl
```

On Windows, run `.\.venv\Scripts\tallydiff.exe`. On macOS or Linux, run
`./.venv/bin/tallydiff`. With that environment activated you can also run
the following command from any folder.

```sh
tallydiff
```

If your shell cannot find the command, use `python -m tallydiff` with the
Python interpreter where you installed the package.

## Open and stop the app

For the default terminal command, open <http://127.0.0.1:8501> when the
URL appears. If you chose another port, use the printed address. Keep the
terminal open while you work. Try **Files → Try sample files** first.
On **Mapping**, pair **Vendor ID** with **Supplier** and **Invoice Number**
with **Invoice Ref**. Choose **Invoice Amount** and **Gross Amount**.
Keep the defaults on **Run** and select **Run reconciliation**. Expect
**+245** and **three exceptions**. This sample is built into the wheel.
The additional [synthetic examples](demo.md) use CSVs from the source archive.

The launcher starts Streamlit on the loopback address `127.0.0.1` and disables
usage telemetry. Terminal commands leave the browser closed by default.
The launcher locates the packaged app
directly, so you can run the installed wheel without a checkout or a local
`.streamlit/config.toml` file.

Download any reports and review sessions you need before closing the tab.
Press **Ctrl+C** in the terminal to stop the server. Closing the tab alone
leaves the server running.

## Troubleshooting

- **Port already in use.** Stop the previous server or choose another available
  port with `uv run --locked python -m tallydiff --port 8502`. For an installed
  wheel, use `python -m tallydiff --port 8502`. Open <http://127.0.0.1:8502>.
- **No module named tallydiff.** Check that you activated the environment
  containing the wheel, or use the project command from the checkout.
- **Need command help?** Add `--help` to either launch command.
