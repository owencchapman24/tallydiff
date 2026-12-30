# Run TallyDiff locally

## Choose a starting point

| Goal | What to open |
| --- | --- |
| Inspect a real report with synthetic data | [Split-payment example](case-study.md). The example ZIP contains the inputs, reports and saved review. |
| Run the preview on Windows | [Windows launcher](#windows-development-preview). The first start downloads dependencies. |
| Run the latest tagged version | [v0.9.0 source](#first-installation-from-the-v090-release) and its lockfile. |
| Test a built Python package | [Wheel instructions](#start-from-an-installed-wheel). The wheel includes the built-in sample. |

The preview is a local, single-user application. The [test workflow](development.md#continuous-integration)
checks the Windows launcher and runs the suite on Linux with Python 3.12 and
3.14. The [Windows test record](v1-readiness.md#stage-4-first-run) describes
the browser and installation checks. macOS has no automated test job.

## Windows development preview

1. Use **TallyDiff-Windows-preview.zip** if you have it, or get the
   [development branch source ZIP](https://github.com/owencchapman24/tallydiff/archive/refs/heads/v1.0-dev.zip).
   In File Explorer, right-click the ZIP and select **Extract All**.
   Choose a new, empty folder where you can save files.
2. Open the extracted folder and double-click **Start TallyDiff.cmd**.
   Windows may hide the `.cmd` extension. Keep the other files and folders
   beside the launcher. Only **TallyDiff-Windows-preview.zip** includes
   **Read me first.txt** and an **app** folder. In the development branch
   ZIP, the launcher sits beside **uv.lock**.
3. If TallyDiff needs **uv**, the tool that sets up Python and the required
   packages, you can press **Y** to install it through Windows Package Manager.
   Press **N** to stop. If Windows Package Manager is unavailable, follow
   [the uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)
   or ask your IT team to install uv. Reopen the launcher if prompted.
4. Allow time for the first download. The launcher chooses Python 3.12–3.14
   so it can use a prebuilt Windows package for PyArrow. Keep the window open.
   When the app is ready, your browser should open automatically. If it stays closed, open
   the local address printed in the window.

### Try the example and save your work

1. Select **Try sample files**. While **Preparing column mapping…** is
   visible, wait for **Continue to mapping**, then click it. Read the
   three pairs, choose **Use sample columns** and check the selections.
2. Choose **Continue to run** and **Run reconciliation**. File A totals
   **2550** and File B totals **2305**. The difference is **+245**.
3. Choose **Inspect exceptions**. Select **V001 / 1042** and compare
   **1250** with **1205**. This invoice explains **+45**. An invoice
   only in A adds **500**, and one only in B subtracts **300**.
4. Enter an **Analyst note**. **Save note** keeps it in the open tab.
   To keep it after closing, select **Prepare review downloads** beside
   the note, then **Download your review files** and **Download review
   session**. Keep the JSON. You can also download a CSV to read the
   annotations or choose **Export reports** for HTML and XLSX.
5. Open a fresh tab at the same local address or start TallyDiff again.
   Repeat steps 1 and 2. Choose **Save or resume a review** and expand
   **Resume a saved review**. Upload the JSON and click **Apply review
   session**. Select **V001 / 1042** to check your note.

For your own data, keep both original files unchanged. Use the same
worksheets, mapping and run settings to reopen a review. A mapping profile
can help repeat the settings. The review JSON holds your annotations.

Download your review before changing a file, worksheet or setting, or
applying a profile. These actions clear the current result and its notes.
If the review is too large for JSON, save the reviewed CSV. It preserves
the annotations for reading but cannot restore them in TallyDiff.

Press **Ctrl+C** in the launcher window when you finish. Closing the tab
alone leaves the server running.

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
uv run --locked --python 3.14 tallydiff
```

The first run may download Python and the locked dependencies. The project
requires Python 3.12 or newer. These instructions select 3.14 to use a tested
version. You can use the same command on subsequent runs.
The equivalent module command is `uv run --locked --python 3.14 python -m tallydiff`.

In the development preview, add `--open-browser` to either command for
automatic opening. With this option the launcher chooses another local port
if 8501 is busy. Specifying `--port` always requests that exact port.

## Start from an installed wheel

If you have the 1.0.0 candidate wheel, open a terminal in the folder that contains it.
These commands create a separate environment and install the wheel with
compatible dependencies. Use the source instructions above for the exact
dependency versions tested with the release.

```sh
uv venv --python 3.12
uv pip install --python .venv ./tallydiff-1.0.0-py3-none-any.whl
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
On **Mapping**, pair **Vendor ID** with **Supplier**. Click **+ Add key field**
and pair **Invoice Number** with **Invoice Ref**. Choose **Invoice Amount**
and **Gross Amount** as the amount columns.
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
  port with `uv run --locked --python 3.14 tallydiff --port 8502`. For an installed
  wheel, use `python -m tallydiff --port 8502`. Open <http://127.0.0.1:8502>.
- **PyArrow build error on Windows.** Extract the latest preview in a new
  folder and double-click the launcher. For a source checkout, use
  `uv run --locked --python 3.14 tallydiff`.
- **No module named tallydiff.** Check that you activated the environment
  containing the wheel, or use the project command from the checkout.
- **Need command help?** Add `--help` to either launch command.
