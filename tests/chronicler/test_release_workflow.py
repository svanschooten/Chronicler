"""The release workflow: the check of the tag against the source, and what a release holds."""

import os
import subprocess
import sys

import pytest
import yaml

from tests.paths import REPO_ROOT

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release-workflow.yml"


def _jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


@pytest.mark.skipif(sys.platform == "win32", reason="the job runs in bash on Ubuntu")
@pytest.mark.parametrize(
    ("tag", "source", "error"),
    [
        ("v1.2.2", "1.2.2", None),
        ("1.2.2", "1.2.2", None),
        ("v1.2.2", "1.1.5", "tag again"),
        # The dots are not wildcards.
        ("v1.2.2", "1x2.2", "tag again"),
        ("v2.0.0-rc1", "2.0.0-rc1", "not a semver release"),
    ],
)
def test_a_tag_the_source_disagrees_with_is_refused(tmp_path, tag, source, error):
    """Ticket 088: four releases went out while the source still said 1.1.5."""
    (tmp_path / "chronicler").mkdir()
    (tmp_path / "chronicler" / "__init__.py").write_text(
        f'"""Doc."""\n\n__version__ = "{source}"\n'
    )
    [script] = [step["run"] for step in _jobs()["version"]["steps"] if "run" in step]

    result = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=tmp_path,
        env={**os.environ, "RAW_TAG": tag, "GITHUB_OUTPUT": str(tmp_path / "output")},
        capture_output=True,
        text=True,
    )

    assert (result.returncode == 0) is (error is None), result.stdout + result.stderr
    if error:
        assert "::error::" in result.stdout
        assert error in result.stdout


def test_the_check_reads_the_tagged_commit_and_comes_before_every_build():
    jobs = _jobs()
    [checkout] = [s for s in jobs["version"]["steps"] if "checkout" in s.get("uses", "")]
    assert checkout["with"]["ref"] == "${{ github.event.release.tag_name || inputs.tag }}"
    assert "version" in jobs["runtime"]["needs"]


def test_the_embedded_runtime_is_the_only_build():
    """Ticket 059."""
    assert set(_jobs()) == {"version", "checks", "runtime", "release"}


@pytest.mark.skipif(sys.platform == "win32", reason="a runner's bash, not Windows' own")
@pytest.mark.parametrize(
    ("platform", "built", "released"),
    [
        ("linux", ["Chronicler-console"], {"Chronicler": "Chronicler-console"}),
        (
            "windows",
            ["Chronicler-gui.exe", "Chronicler-console.exe"],
            {
                "Chronicler.exe": "Chronicler-gui.exe",
                "Chronicler-cli.exe": "Chronicler-console.exe",
            },
        ),
    ],
)
def test_the_released_files_have_plain_names(tmp_path, platform, built, released):
    [script] = [
        step["run"]
        for step in _jobs()["runtime"]["steps"]
        if step.get("name") == "Name the release assets"
    ]
    (tmp_path / "dist" / "runtime").mkdir(parents=True)
    for name in built:
        (tmp_path / "dist" / "runtime" / name).write_text(name)

    subprocess.run(
        ["bash", "-e", "-c", script.replace("${{ matrix.platform }}", platform)],
        cwd=tmp_path,
        check=True,
    )

    files = {file.name: file.read_text() for file in (tmp_path / "release").iterdir()}
    assert files == released


def test_a_release_holds_the_builds_and_not_the_test_reports():
    """The CI jobs run in the same workflow, so their reports are among its artifacts."""
    jobs = _jobs()
    [upload] = [s for s in jobs["runtime"]["steps"] if "upload-artifact" in s.get("uses", "")]
    [download] = [s for s in jobs["release"]["steps"] if "download-artifact" in s.get("uses", "")]

    assert download["with"]["pattern"] == "runtime-*"
    assert upload["with"]["name"].startswith("runtime-")


def test_files_reach_a_release_only_after_every_check():
    """Ticket 113: the build no longer waits for the checks, so the upload has to."""
    jobs = _jobs()

    assert set(jobs["release"]["needs"]) == {"version", "checks", "runtime"}
    # A condition such as always() would run it after a failed check.
    assert "if" not in jobs["release"]
