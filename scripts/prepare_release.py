"""Collect the four tested downloads and their checksums without publishing them."""

import argparse
import hashlib
import shutil
import tarfile
import tempfile
import tomllib
from pathlib import Path
from zipfile import BadZipFile

from scripts.build_windows_preview import ARCHIVE, CHECKSUM, verify_preview
from scripts.check_release_artifacts import ROOT, ArtifactContentError

EXAMPLE = "split-payment-example.zip"
MANIFEST = "SHA256SUMS"


def prepare_release(
    dist_dir: Path, output_dir: Path, *, check: bool = False, project_root: Path = ROOT
) -> None:
    """Copy only named assets, or compare an existing release to the verified build."""
    if not check and (output_dir.exists() or output_dir.is_symlink()):
        raise FileExistsError(f"Choose a new release folder: {output_dir}")
    project = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))
    package = f"tallydiff-{project['project']['version']}"
    wheel, source = f"{package}-py3-none-any.whl", f"{package}.tar.gz"
    names = (ARCHIVE, wheel, source, EXAMPLE)
    if not check:
        output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=None if check else output_dir.parent) as temp:
        # Verify the copies we will actually distribute, including the preview's sidecar.
        staging = Path(temp) / "assets"
        staging.mkdir()
        for name in (wheel, source, ARCHIVE, CHECKSUM):
            shutil.copyfile(dist_dir / name, staging / name)
        verify_preview(staging, project_root=project_root)
        (staging / CHECKSUM).unlink()

        # A separately generated example in dist/ can have different XLSX timestamps.
        # Take the exact example that passed the source archive checks.
        with tarfile.open(staging / source, "r:gz") as bundle:
            with bundle.extractfile(f"{package}/docs/{EXAMPLE}") as example:
                (staging / EXAMPLE).write_bytes(example.read())
        lines = []
        for name in names:
            digest = hashlib.sha256((staging / name).read_bytes()).hexdigest()
            lines.append(f"{digest}  {name}\n")
        (staging / MANIFEST).write_bytes("".join(lines).encode("ascii"))

        if check:
            if output_dir.is_symlink() or {p.name for p in output_dir.iterdir()} != {
                *names,
                MANIFEST,
            }:
                raise ArtifactContentError("Unexpected release folder contents")
            for name in (*names, MANIFEST):
                target = output_dir / name
                if (
                    target.is_symlink()
                    or not target.is_file()
                    or target.read_bytes() != (staging / name).read_bytes()
                ):
                    raise ArtifactContentError(f"Release file differs from verified build: {name}")
        else:
            staging.rename(output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="Check an existing release folder")
    args = parser.parse_args()
    try:
        prepare_release(args.dist_dir, args.output_dir, check=args.check)
    except (OSError, ValueError, tarfile.TarError, BadZipFile) as exc:
        parser.exit(1, f"Release preparation failed: {exc}\n")
    print(f"Verified four downloads and {MANIFEST} in {args.output_dir}")


if __name__ == "__main__":
    main()
