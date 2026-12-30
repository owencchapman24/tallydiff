"""Focused release checks using small stdlib-built archives, without a build backend."""

import base64
import csv
import hashlib
import io
import tarfile
import tomllib
from importlib.metadata import metadata, version
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.build_windows_preview import ARCHIVE, CHECKSUM, build_preview, verify_preview
from scripts.check_release_artifacts import (
    PACKAGE_MODULES,
    PROJECT_FILES,
    ArtifactContentError,
    check_release_artifacts,
)
from scripts.prepare_release import prepare_release

VERSION = "1.0.0"
PACKAGE = f"tallydiff-{VERSION}"
INFO = f"{PACKAGE}.dist-info"
METADATA = (
    f"Metadata-Version: 2.4\nName: tallydiff\nVersion: {VERSION}\nRequires-Python: >=3.12\n"
    "Requires-Dist: openpyxl>=3.1.5\nRequires-Dist: streamlit>=1.65.0\n\n"
).encode()
WHEEL = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n\n"


@pytest.fixture
def release(tmp_path):
    project = tmp_path / "project"
    files = {name: b"project content\n" for name in PROJECT_FILES}
    files["pyproject.toml"] = (
        f'[project]\nname = "tallydiff"\nversion = "{VERSION}"\n'
        'dependencies = ["openpyxl>=3.1.5", "streamlit>=1.65.0"]\n'
    ).encode()
    files.update({f"src/{name}": b"# runtime source\n" for name in PACKAGE_MODULES})
    files.update({"scripts/guard.py": b"# script\n", "tests/test_example.py": b"# test\n"})
    files.update({name: b"# subset developer source\n" for name in SUBSET_DEVELOPER_FILES})
    files.update({name: b"# review developer source\n" for name in REVIEW_DEVELOPER_FILES})
    for name, data in files.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    wheel = {name: files[f"src/{name}"] for name in PACKAGE_MODULES}
    wheel[f"{INFO}/entry_points.txt"] = b"[console_scripts]\ntallydiff = tallydiff.__main__:main\n"
    wheel.update({f"{INFO}/METADATA": METADATA, f"{INFO}/WHEEL": WHEEL, f"{INFO}/RECORD": b""})
    source = {f"{PACKAGE}/{name}": data for name, data in files.items()}
    source[f"{PACKAGE}/PKG-INFO"] = METADATA
    return project, tmp_path / "dist", wheel, source


SUBSET_DEVELOPER_FILES = (
    "scripts/subset_oracle.py",
    "scripts/subset_benchmark.py",
    "tests/test_subset_oracle.py",
    "tests/test_subset_benchmark.py",
    "tests/test_realistic_one_to_many.py",
)
REVIEW_DEVELOPER_FILES = (
    "scripts/review_oracle.py",
    "scripts/review_benchmark.py",
    "tests/test_review_scale.py",
)
EXPECTED_RUNTIME_MODULES = frozenset(
    {
        "tallydiff/__init__.py",
        "tallydiff/__main__.py",
        "tallydiff/_decimal.py",
        "tallydiff/_json_limits.py",
        "tallydiff/amounts.py",
        "tallydiff/app.py",
        "tallydiff/configuration.py",
        "tallydiff/discovery.py",
        "tallydiff/engine.py",
        "tallydiff/export.py",
        "tallydiff/html_report.py",
        "tallydiff/ingest.py",
        "tallydiff/models.py",
        "tallydiff/normalization.py",
        "tallydiff/normalization_config.py",
        "tallydiff/presentation.py",
        "tallydiff/profiles.py",
        "tallydiff/report_xlsx.py",
        "tallydiff/reporting.py",
        "tallydiff/review.py",
        "tallydiff/subset_matching.py",
        "tallydiff/xlsx.py",
    }
)


def record_bytes(wheel):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    for name, data in wheel.items():
        if name == f"{INFO}/RECORD":
            writer.writerow((name, "", ""))
        else:
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            writer.writerow((name, "sha256=" + digest, str(len(data))))
    return output.getvalue().encode()


def write_archives(release):
    _, dist, wheel, source = release
    dist.mkdir(exist_ok=True)
    if not wheel[f"{INFO}/RECORD"]:
        wheel[f"{INFO}/RECORD"] = record_bytes(wheel)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl", "w") as archive:
        for name, data in wheel.items():
            archive.writestr(name, data)
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "w:gz") as archive:
        for name, data in source.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


def check(release):
    project, dist, _, _ = release
    write_archives(release)
    return check_release_artifacts(dist, project_root=project)


def test_valid_artifacts_preserve_runtime_and_repository_files(release):
    _, _, wheel, source = release
    assert check(release) == (len(wheel), len(source))


def test_preview_contains_only_the_user_files_and_locked_runtime(release):
    project, dist, _, source = release
    (project / "sample_data/private.csv").write_bytes(b"local export")
    (project / "review.json").write_bytes(b"local annotations")
    for name, data in (
        ("Start TallyDiff.cmd", b"@echo off\r\necho TallyDiff\n"),
        ("docs/windows-quick-start.txt", b"Quick start\nSecond line\r\n"),
    ):
        source[f"{PACKAGE}/{name}"] = data
        (project / name).write_bytes(data)
    write_archives(release)
    build_preview(dist, project_root=project)
    data = verify_preview(dist, project_root=project)
    assert (dist / CHECKSUM).read_bytes() == (
        f"{hashlib.sha256(data).hexdigest()}  TallyDiff-Windows-preview.zip\n".encode("ascii")
    )
    with ZipFile(io.BytesIO(data)) as archive:
        expected = {
            "Start TallyDiff.cmd",
            "Read me first.txt",
            "app/pyproject.toml",
            "app/uv.lock",
            "app/README.md",
            "app/.streamlit/config.toml",
            *(f"app/src/{name}" for name in EXPECTED_RUNTIME_MODULES),
            *(
                f"sample_data/{name}.csv"
                for name in ("file_a", "file_b", "ledger", "statement", "invoices", "payments")
            ),
        }
        assert archive.namelist() == sorted(f"TallyDiff/{name}" for name in expected)
        for name in expected:
            content = archive.read(f"TallyDiff/{name}")
            if name == "Start TallyDiff.cmd":
                assert content == b"@echo off\r\necho TallyDiff\r\n"
            elif name in ("Read me first.txt", "app/README.md"):
                assert content == b"Quick start\r\nSecond line\r\n"
            else:
                assert content == source[f"{PACKAGE}/{name.removeprefix('app/')}"]
    build_preview(dist, project_root=project)
    assert (dist / ARCHIVE).read_bytes() == data


def test_preview_rejects_modified_files_even_with_a_replaced_checksum(release):
    project, dist, _, _ = release
    write_archives(release)
    build_preview(dist, project_root=project)
    (dist / CHECKSUM).write_bytes(b"stale checksum")
    with pytest.raises(ArtifactContentError, match="checksum"):
        verify_preview(dist, project_root=project)
    with ZipFile(dist / ARCHIVE, "a") as archive:
        archive.writestr("TallyDiff/extra.csv", b"unexpected data")
    digest = hashlib.sha256((dist / ARCHIVE).read_bytes()).hexdigest()
    (dist / CHECKSUM).write_bytes(f"{digest}  {ARCHIVE}\n".encode("ascii"))
    with pytest.raises(ArtifactContentError, match="differs from the checked"):
        verify_preview(dist, project_root=project)


def test_stale_launcher_cannot_enter_the_preview(release):
    project, dist, _, _ = release
    write_archives(release)
    (project / "Start TallyDiff.cmd").write_bytes(b"changed")
    with pytest.raises(ArtifactContentError, match="Start TallyDiff"):
        build_preview(dist, project_root=project)
    assert not (dist / ARCHIVE).exists() and not (dist / CHECKSUM).exists()


def test_release_collects_only_checked_downloads_and_exact_checksums(release, tmp_path):
    project, dist, _, source = release
    write_archives(release)
    build_preview(dist, project_root=project)
    (dist / "split-payment-example.zip").write_bytes(b"locally regenerated")
    (dist / "private.csv").write_bytes(b"local data")
    (dist / "tallydiff-0.9.0.tar.gz").write_bytes(b"earlier release")
    folder = tmp_path / "candidate"
    prepare_release(dist, folder, project_root=project)
    expected = {
        ARCHIVE: (dist / ARCHIVE).read_bytes(),
        f"{PACKAGE}-py3-none-any.whl": (dist / f"{PACKAGE}-py3-none-any.whl").read_bytes(),
        f"{PACKAGE}.tar.gz": (dist / f"{PACKAGE}.tar.gz").read_bytes(),
        "split-payment-example.zip": source[f"{PACKAGE}/docs/split-payment-example.zip"],
    }
    assert {p.name for p in folder.iterdir()} == {*expected, "SHA256SUMS"}
    for name, data in expected.items():
        assert (folder / name).read_bytes() == data
    assert (folder / "SHA256SUMS").read_bytes() == b"".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n".encode("ascii")
        for name, data in expected.items()
    )
    with pytest.raises(FileExistsError):
        prepare_release(dist, folder, project_root=project)
    prepare_release(dist, folder, project_root=project, check=True)


@pytest.mark.parametrize(
    "name", ["private.csv", "SHA256SUMS", ARCHIVE, "split-payment-example.zip"]
)
def test_release_check_rejects_changes_without_overwriting(release, tmp_path, name):
    project, dist, _, _ = release
    write_archives(release)
    build_preview(dist, project_root=project)
    folder = tmp_path / "candidate"
    prepare_release(dist, folder, project_root=project)
    (folder / name).write_bytes(b"changed")
    with pytest.raises(ArtifactContentError):
        prepare_release(dist, folder, check=True, project_root=project)
    assert (folder / name).read_bytes() == b"changed"


def test_release_never_stages_a_failed_build(release, tmp_path):
    project, dist, _, _ = release
    write_archives(release)
    build_preview(dist, project_root=project)
    (project / "docs/split-payment-example.zip").write_bytes(b"replacement")
    folder = tmp_path / "candidate"
    with pytest.raises(ArtifactContentError, match="split-payment-example"):
        prepare_release(dist, folder, project_root=project)
    assert not folder.exists()


def test_windows_start_is_only_in_the_source_distribution():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    targets = config["tool"]["hatch"]["build"]["targets"]
    name = "Start TallyDiff.cmd"
    assert name in PROJECT_FILES and (project / name).is_file()
    assert targets["sdist"]["include"].count(f"/{name}") == 1
    assert not any(path.endswith(".cmd") for path in targets["wheel"]["only-include"])


def test_only_named_synthetic_inputs_and_saved_files_can_enter_the_source_archive():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    include = config["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]
    for prefix in ("sample_data/", "tests/fixtures/"):
        intended = {f"/{name}" for name in PROJECT_FILES if name.startswith(prefix)}
        assert intended
        assert {name for name in include if name.startswith(f"/{prefix}")} == intended


def test_wheel_must_provide_only_the_local_launcher(release):
    release[2][f"{INFO}/entry_points.txt"] += b"other = tallydiff.__main__:main\n"
    with pytest.raises(ArtifactContentError, match="launcher entry points"):
        check(release)


def test_installed_release_metadata_matches_unchanged_runtime_contract():
    assert version("tallydiff") == VERSION
    installed = metadata("tallydiff")
    assert installed["Requires-Python"] == ">=3.12"
    assert installed.get_all("Requires-Dist") == ["openpyxl>=3.1.5", "streamlit>=1.65.0"]
    assert not any(name.casefold().startswith("license") for name in installed.keys())


def test_subset_developer_sources_follow_existing_sdist_only_policy(release):
    project = Path(__file__).resolve().parents[1]
    targets = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
        "hatch"
    ]["build"]["targets"]
    assert "/scripts/*.py" in targets["sdist"]["include"]
    assert "/tests/*.py" in targets["sdist"]["include"]
    assert all((project / name).is_file() for name in SUBSET_DEVELOPER_FILES)
    _, dist, _, _ = release
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert not set(SUBSET_DEVELOPER_FILES) & set(archive.namelist())
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        assert {f"{PACKAGE}/{name}" for name in SUBSET_DEVELOPER_FILES} <= set(archive.getnames())


def test_subset_matching_is_in_each_runtime_allowlist_exactly_once():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    targets = config["tool"]["hatch"]["build"]["targets"]
    assert targets["wheel"]["only-include"].count("src/tallydiff/subset_matching.py") == 1
    assert targets["sdist"]["include"].count("/src/tallydiff/subset_matching.py") == 1
    assert "tallydiff/subset_matching.py" in PACKAGE_MODULES


def test_release_freezes_exact_complete_runtime_module_allowlists():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    targets = config["tool"]["hatch"]["build"]["targets"]
    wheel_modules = targets["wheel"]["only-include"]
    source_modules = [name for name in targets["sdist"]["include"] if name.startswith("/src/")]
    assert PACKAGE_MODULES == EXPECTED_RUNTIME_MODULES
    assert set(wheel_modules) == {f"src/{name}" for name in EXPECTED_RUNTIME_MODULES}
    assert set(source_modules) == {f"/src/{name}" for name in EXPECTED_RUNTIME_MODULES}
    assert len(wheel_modules) == len(source_modules) == len(EXPECTED_RUNTIME_MODULES) == 22


@pytest.mark.parametrize("module", ["reporting", "html_report", "report_xlsx"])
def test_reporting_is_in_each_runtime_allowlist_exactly_once(module):
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    targets = config["tool"]["hatch"]["build"]["targets"]
    assert targets["wheel"]["only-include"].count(f"src/tallydiff/{module}.py") == 1
    assert targets["sdist"]["include"].count(f"/src/tallydiff/{module}.py") == 1
    assert f"tallydiff/{module}.py" in PACKAGE_MODULES


@pytest.mark.parametrize("module", ["reporting", "html_report", "report_xlsx"])
def test_reporting_ships_exactly_once_with_checkout_source_bytes(release, module):
    project, dist, wheel, source = release
    checkout = Path(__file__).resolve().parents[1] / f"src/tallydiff/{module}.py"
    data = checkout.read_bytes()
    package_name = f"tallydiff/{module}.py"
    source_name = f"{PACKAGE}/src/{package_name}"
    (project / "src" / package_name).write_bytes(data)
    wheel[package_name] = data
    source[source_name] = data
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert archive.namelist().count(package_name) == 1
        assert archive.read(package_name) == data
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        assert archive.getnames().count(source_name) == 1
        assert archive.extractfile(source_name).read() == data


@pytest.mark.parametrize("module", ["reporting", "html_report", "report_xlsx"])
@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize("change", ["content", "line_endings"])
def test_reporting_source_bytes_must_match_checkout(release, module, artifact, change):
    changed = b"# stale reporting module\n" if change == "content" else b"# runtime source\r\n"
    if artifact == "wheel":
        release[2][f"tallydiff/{module}.py"] = changed
    else:
        release[3][f"{PACKAGE}/src/tallydiff/{module}.py"] = changed
    with pytest.raises(ArtifactContentError, match="differs from current project"):
        check(release)


@pytest.mark.parametrize("module", ["reporting", "html_report", "report_xlsx"])
@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_reporting_duplicate_archive_members_are_rejected(release, module, artifact):
    project, dist, _, _ = release
    write_archives(release)
    if artifact == "wheel":
        with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl", "a") as archive:
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr(f"tallydiff/{module}.py", b"# duplicate reporting module\n")
    else:
        with tarfile.open(dist / f"{PACKAGE}.tar.gz", "w:gz") as archive:
            name = f"{PACKAGE}/src/tallydiff/{module}.py"
            for data in (b"# runtime source\n", b"# duplicate reporting module\n"):
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    with pytest.raises(ArtifactContentError, match="Duplicate .* member"):
        check_release_artifacts(dist, project_root=project)


def test_discovery_ships_exactly_once_in_both_archives(release):
    _, dist, _, _ = release
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert archive.namelist().count("tallydiff/discovery.py") == 1
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        assert archive.getnames().count(f"{PACKAGE}/src/tallydiff/discovery.py") == 1


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_discovery_source_bytes_must_match_checkout(release, artifact):
    _, _, wheel, source = release
    if artifact == "wheel":
        wheel["tallydiff/discovery.py"] = b"# stale discovery profile"
    else:
        source[f"{PACKAGE}/src/tallydiff/discovery.py"] = b"# stale discovery profile"
    with pytest.raises(ArtifactContentError, match="differs from current project"):
        check(release)


def test_review_scale_developer_sources_follow_existing_sdist_only_policy(release):
    project = Path(__file__).resolve().parents[1]
    targets = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
        "hatch"
    ]["build"]["targets"]
    assert "/scripts/*.py" in targets["sdist"]["include"]
    assert "/tests/*.py" in targets["sdist"]["include"]
    assert all((project / name).is_file() for name in REVIEW_DEVELOPER_FILES)
    _, dist, _, _ = release
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert not set(REVIEW_DEVELOPER_FILES) & set(archive.namelist())
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        assert {f"{PACKAGE}/{name}" for name in REVIEW_DEVELOPER_FILES} <= set(archive.getnames())


def test_subset_matching_ships_exactly_once_in_both_archives(release):
    _, dist, _, _ = release
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert archive.namelist().count("tallydiff/subset_matching.py") == 1
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        assert archive.getnames().count(f"{PACKAGE}/src/tallydiff/subset_matching.py") == 1


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_subset_matching_source_bytes_must_match_checkout(release, artifact):
    _, _, wheel, source = release
    if artifact == "wheel":
        wheel["tallydiff/subset_matching.py"] = b"# stale subset search"
    else:
        source[f"{PACKAGE}/src/tallydiff/subset_matching.py"] = b"# stale subset search"
    with pytest.raises(ArtifactContentError, match="differs from current project"):
        check(release)


def test_review_is_in_each_runtime_allowlist_exactly_once():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    targets = config["tool"]["hatch"]["build"]["targets"]
    assert targets["wheel"]["only-include"].count("src/tallydiff/review.py") == 1
    assert targets["sdist"]["include"].count("/src/tallydiff/review.py") == 1
    assert "tallydiff/review.py" in PACKAGE_MODULES


def test_review_ships_exactly_once_in_both_archives(release):
    project, dist, _, _ = release
    checkout = Path(__file__).resolve().parents[1] / "src/tallydiff/review.py"
    data = checkout.read_bytes()
    (project / "src/tallydiff/review.py").write_bytes(data)
    release[2]["tallydiff/review.py"] = data
    release[3][f"{PACKAGE}/src/tallydiff/review.py"] = data
    check(release)
    with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl") as archive:
        assert archive.namelist().count("tallydiff/review.py") == 1
        assert archive.read("tallydiff/review.py") == data
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "r:gz") as archive:
        name = f"{PACKAGE}/src/tallydiff/review.py"
        assert archive.getnames().count(name) == 1
        assert archive.extractfile(name).read() == data


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize("change", ["content", "line_endings"])
def test_review_source_bytes_must_match_checkout(release, artifact, change):
    changed = b"# stale review domain\n" if change == "content" else b"# runtime source\r\n"
    if artifact == "wheel":
        release[2]["tallydiff/review.py"] = changed
    else:
        release[3][f"{PACKAGE}/src/tallydiff/review.py"] = changed
    with pytest.raises(ArtifactContentError, match="differs from current project"):
        check(release)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_review_duplicate_archive_members_are_rejected(release, artifact):
    project, dist, _, _ = release
    write_archives(release)
    if artifact == "wheel":
        with ZipFile(dist / f"{PACKAGE}-py3-none-any.whl", "a") as archive:
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr("tallydiff/review.py", b"# duplicate review domain\n")
    else:
        with tarfile.open(dist / f"{PACKAGE}.tar.gz", "w:gz") as archive:
            name = f"{PACKAGE}/src/tallydiff/review.py"
            for data in (b"# runtime source\n", b"# duplicate review domain\n"):
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    with pytest.raises(ArtifactContentError, match="Duplicate .* member"):
        check_release_artifacts(dist, project_root=project)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize(
    "name",
    [
        "%SystemDrive%/cache/data.bin",
        "benchmark_output/generated.csv",
        "benchmark_output/review_v07.json",
        "review_v07.json",
        "scripts/review_v07.json",
        ".pytest_cache/data",
        ".pytest-tmp/data",
        ".ruff_cache/data",
        ".uv-cache/data",
        ".venv/pyvenv.cfg",
        "build/temp.py",
        "dist/old.whl",
        ".vscode/settings.json",
        ".idea/workspace.xml",
        "src/tallydiff/__pycache__/app.pyc",
        "review.patch",
        "review.diff",
        "Users/cheer/temp.tmp",
    ],
)
def test_local_artifacts_are_rejected_on_either_side(release, artifact, name):
    _, _, wheel, source = release
    if artifact == "wheel":
        wheel[name] = b"local junk"
    else:
        source[f"{PACKAGE}/{name}"] = b"local junk"
    with pytest.raises(ArtifactContentError, match="Local artifact|unexpected"):
        check(release)


@pytest.mark.parametrize(
    "name",
    [
        "tests/test_local.py",
        "scripts/local.py",
        "local-note.txt",
        "tallydiff/untracked_helper.py",
        "tallydiff/local-note.txt",
        "LICENSE",
    ],
)
def test_wheel_rejects_nonruntime_files(release, name):
    release[2][name] = b"unintended"
    with pytest.raises(ArtifactContentError, match="Local artifact|unexpected"):
        check(release)


def test_sdist_rejects_arbitrary_untracked_root_files(release):
    release[3][f"{PACKAGE}/local-note.txt"] = b"untracked"
    with pytest.raises(ArtifactContentError, match="unexpected"):
        check(release)


@pytest.mark.parametrize("name", ["LICENSE", "LICENSE.txt", "scripts/LICENSE.py"])
def test_sdist_rejects_unexpected_license(release, name):
    release[3][f"{PACKAGE}/{name}"] = b"unintended license"
    with pytest.raises(ArtifactContentError, match="Local artifact"):
        check(release)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize(
    "module",
    sorted(
        name.removeprefix("tallydiff/").removesuffix(".py") for name in EXPECTED_RUNTIME_MODULES
    ),
)
def test_required_runtime_module_cannot_be_omitted(release, artifact, module):
    _, _, wheel, source = release
    del (wheel if artifact == "wheel" else source)[
        f"tallydiff/{module}.py" if artifact == "wheel" else f"{PACKAGE}/src/tallydiff/{module}.py"
    ]
    with pytest.raises(ArtifactContentError, match="missing"):
        check(release)


@pytest.mark.parametrize("name", ["README.md", "pyproject.toml", "sample_data/file_a.csv"])
def test_required_project_content_cannot_be_omitted(release, name):
    del release[3][f"{PACKAGE}/{name}"]
    with pytest.raises(ArtifactContentError, match="missing"):
        check(release)


@pytest.mark.parametrize("name", ["untracked_helper.py", "local-note.txt"])
def test_sdist_rejects_arbitrary_package_local_files(release, name):
    release[3][f"{PACKAGE}/src/tallydiff/{name}"] = b"unintended"
    with pytest.raises(ArtifactContentError, match="unexpected"):
        check(release)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize(
    "old,new",
    [
        (f"Version: {VERSION}".encode(), b"Version: 0.7.0"),
        (b"Name: tallydiff", b"Name: another-project"),
        (b"Requires-Python: >=3.12", b"Requires-Python: >=3.10"),
        (b"streamlit>=1.65.0", b"streamlit>=1.66.0"),
    ],
)
def test_invalid_package_metadata_is_rejected(release, artifact, old, new):
    _, _, wheel, source = release
    if artifact == "wheel":
        wheel[f"{INFO}/METADATA"] = METADATA.replace(old, new)
    else:
        source[f"{PACKAGE}/PKG-INFO"] = METADATA.replace(old, new)
    with pytest.raises(ArtifactContentError, match="metadata"):
        check(release)


def test_invalid_wheel_tag_is_rejected(release):
    release[2][f"{INFO}/WHEEL"] = WHEEL.replace(b"py3-none-any", b"cp312-none-any")
    with pytest.raises(ArtifactContentError, match="Wheel metadata"):
        check(release)


def test_wheel_must_remain_pure_python(release):
    release[2][f"{INFO}/WHEEL"] = WHEEL.replace(b"Root-Is-Purelib: true", b"Root-Is-Purelib: false")
    with pytest.raises(ArtifactContentError, match="Wheel metadata"):
        check(release)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
@pytest.mark.parametrize(
    "field",
    [
        "License: MIT",
        "License-Expression: MIT",
        "License-File: LICENSE",
        "Classifier: License :: OSI Approved :: MIT License",
    ],
)
def test_license_metadata_is_rejected(release, artifact, field):
    changed = METADATA.replace(b"\n\n", b"\n" + field.encode() + b"\n\n")
    if artifact == "wheel":
        release[2][f"{INFO}/METADATA"] = changed
    else:
        release[3][f"{PACKAGE}/PKG-INFO"] = changed
    with pytest.raises(ArtifactContentError, match="unlicensed"):
        check(release)


@pytest.mark.parametrize(
    "tamper",
    ["hash", "size", "omitted", "duplicate", "unknown", "self_hash", "fields", "encoding", "csv"],
)
def test_record_integrity_is_not_optional(release, tamper):
    wheel = release[2]
    rows = list(csv.reader(io.StringIO(record_bytes(wheel).decode())))
    index = next(index for index, row in enumerate(rows) if row[0] != f"{INFO}/RECORD")
    if tamper == "hash":
        rows[index][1] = "sha256=wrong"
    elif tamper == "size":
        rows[index][2] = str(int(rows[index][2]) + 1)
    elif tamper == "omitted":
        rows.pop(index)
    elif tamper == "duplicate":
        rows.append(rows[index])
    elif tamper == "unknown":
        rows.append(["outside.py", "sha256=wrong", "0"])
    elif tamper == "self_hash":
        next(row for row in rows if row[0] == f"{INFO}/RECORD")[1] = "sha256=wrong"
    elif tamper == "fields":
        rows[index].append("extra")
    output = io.StringIO(newline="")
    csv.writer(output).writerows(rows)
    wheel[f"{INFO}/RECORD"] = (
        b"\xff"
        if tamper == "encoding"
        else b'"unterminated'
        if tamper == "csv"
        else output.getvalue().encode()
    )
    with pytest.raises(ArtifactContentError, match="RECORD"):
        check(release)


@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_archived_source_must_match_current_checkout(release, artifact):
    _, _, wheel, source = release
    if artifact == "wheel":
        wheel["tallydiff/engine.py"] = b"# stale runtime"
    else:
        source[f"{PACKAGE}/README.md"] = b"stale documentation"
    with pytest.raises(ArtifactContentError, match="differs from current project"):
        check(release)


@pytest.mark.parametrize(
    "name",
    [
        "../outside.txt",
        "/absolute.txt",
        "dir\\file.txt",
        "C:/Users/cheer/local.txt",
        "C:relative.txt",
        f"{PACKAGE}/C:/Users/cheer/local.txt",
        f"{PACKAGE}/C:relative.txt",
    ],
)
@pytest.mark.parametrize("artifact", ["wheel", "sdist"])
def test_unsafe_archive_names_are_rejected_without_extraction(release, name, artifact):
    release[2 if artifact == "wheel" else 3][name] = b"unsafe"
    with pytest.raises(ArtifactContentError, match="Invalid archive path|unexpected"):
        check(release)


def test_sdist_rejects_symbolic_links(release):
    project, dist, _, _ = release
    write_archives(release)
    with tarfile.open(dist / f"{PACKAGE}.tar.gz", "w:gz") as archive:
        member = tarfile.TarInfo(f"{PACKAGE}/link")
        member.type = tarfile.SYMTYPE
        member.linkname = "../../outside"
        archive.addfile(member)
    with pytest.raises(ArtifactContentError, match="Invalid source-distribution member"):
        check_release_artifacts(dist, project_root=project)
