# Run TallyDiff locally

## Start from the project folder

With [uv](https://docs.astral.sh/uv/) installed, run this command in the folder
containing `pyproject.toml`.

```sh
uv run --locked tallydiff
```

The first run may download Python and the locked dependencies. The project
requires Python 3.12 or newer. You can use the same command on subsequent runs.
The equivalent module command is `uv run --locked python -m tallydiff`.

## Start from an installed wheel

If you already installed the TallyDiff wheel and its dependencies in a virtual
environment, activate that environment and run this command from any folder.

```sh
tallydiff
```

If your shell cannot find the command, use `python -m tallydiff` with the
Python interpreter where you installed the package.

## Open and stop the app

Open <http://127.0.0.1:8501> when the URL appears in the terminal. Keep the
terminal open while you work. Try a [synthetic example](demo.md) before
uploading your own files.

The launcher starts Streamlit on the loopback address `127.0.0.1` and disables
usage telemetry and automatic browser opening. It locates the packaged app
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
- **Need command help?** Add `--help` to either launch command. Only the port
  can be changed through the launcher.
