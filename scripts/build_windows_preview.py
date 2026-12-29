"""Build or verify the Windows source preview from the inspected release artifacts."""

import argparse
import hashlib
import io
import tarfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from scripts.check_release_artifacts import (
    PACKAGE_MODULES,
    PROJECT_FILES,
    ROOT,
    ArtifactContentError,
    verified_release_files,
)

ARCHIVE = "TallyDiff-Windows-preview.zip"
CHECKSUM = ARCHIVE + ".sha256"
GUIDE = "docs/windows-quick-start.txt"
START = "Start TallyDiff.cmd"


def _windows_text(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def _preview_bytes(dist_dir: Path, project_root: Path) -> bytes:
    # Use the exact bytes compared with the checkout. Never walk a user's
    # project or sample directory to decide what to put in the ZIP.
    _, source = verified_release_files(dist_dir, project_root=project_root)
    guide = _windows_text(source[GUIDE])
    files = {
        START: _windows_text(source[START]),
        "Read me first.txt": guide,
        # The project build reads README.md. The repository README links to
        # screenshots and reference guides that aren't part of this ZIP.
        "app/README.md": guide,
    }
    for name in PROJECT_FILES:
        if name.startswith("sample_data/"):
            files[name] = source[name]
    for name in ("pyproject.toml", "uv.lock", ".streamlit/config.toml"):
        files[f"app/{name}"] = source[name]
    for module in PACKAGE_MODULES:
        files[f"app/src/{module}"] = source[f"src/{module}"]

    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, content in sorted(files.items()):
            # ZipInfo defaults to a fixed timestamp. Discard host permissions
            # and directory paths so repeated builds have the same digest.
            entry = ZipInfo(f"TallyDiff/{name}")
            entry.create_system = 0
            entry.external_attr = 0x20  # Windows archive bit
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def _checksum(data: bytes) -> bytes:
    return f"{hashlib.sha256(data).hexdigest()}  {ARCHIVE}\n".encode("ascii")


def build_preview(dist_dir: Path, *, project_root: Path = ROOT) -> None:
    """Write only after both the wheel and the source distribution pass inspection."""
    data = _preview_bytes(dist_dir, project_root)
    (dist_dir / ARCHIVE).write_bytes(data)
    (dist_dir / CHECKSUM).write_bytes(_checksum(data))


def verify_preview(dist_dir: Path, *, project_root: Path = ROOT) -> bytes:
    """Return verified bytes for extraction. A matching checksum alone is insufficient."""
    data = (dist_dir / ARCHIVE).read_bytes()
    if data != _preview_bytes(dist_dir, project_root):
        raise ArtifactContentError("Windows preview differs from the checked release files")
    if (dist_dir / CHECKSUM).read_bytes() != _checksum(data):
        raise ArtifactContentError("Windows preview checksum differs")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"))
    parser.add_argument(
        "--check", action="store_true", help="Verify existing files without writing"
    )
    args = parser.parse_args()
    try:
        if not args.check:
            build_preview(args.dist_dir)
        data = verify_preview(args.dist_dir)
    except (OSError, ValueError, tarfile.TarError, BadZipFile) as exc:
        parser.exit(1, f"Windows preview failed: {exc}\n")
    print(_checksum(data).decode("ascii"), end="")


if __name__ == "__main__":
    main()
