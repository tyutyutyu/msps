import os
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / ".scripts"
SECTION = SCRIPTS / "changelog-section.sh"
RELEASE = SCRIPTS / "changelog-release.sh"

CHANGELOG = """\
# Changelog

Intro text.

## [Unreleased]

### Added

- New feature.

### Fixed

- A bug.

## [2.0.0] - 2025-05-06

### Changed

- Something changed.

## [1.0.0] - 2025-01-01

- First release.
"""


def run(
    script: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(script), *args],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **(env or {})},
    )


def write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(content)
    return path


def test_section_prints_exact_body(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)

    result = run(SECTION, "2.0.0", str(path))

    assert result.returncode == 0
    assert result.stdout == "### Changed\n\n- Something changed.\n"
    assert result.stderr == ""


def test_section_matches_version_literally(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)

    result = run(SECTION, "2x0.0", str(path))

    assert result.returncode == 1


def test_section_missing_version_fails(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)

    result = run(SECTION, "3.0.0", str(path))

    assert result.returncode == 1
    assert result.stdout == ""
    assert "3.0.0" in result.stderr


def test_section_without_entries_fails(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "# Changelog\n\n## [1.0.0] - 2025-01-01\n\n\n"
        "## [0.9.0] - 2024-01-01\n\n- Old.\n",
    )

    result = run(SECTION, "1.0.0", str(path))

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr != ""


def test_release_moves_unreleased_entries(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)

    result = run(RELEASE, "3.0.0", str(path), env={"CHANGELOG_DATE": "2026-01-02"})

    assert result.returncode == 0
    assert path.read_text() == CHANGELOG.replace(
        "## [Unreleased]\n\n### Added",
        "## [Unreleased]\n\n## [3.0.0] - 2026-01-02\n\n### Added",
    )
    assert run(SECTION, "3.0.0", str(path)).stdout == (
        "### Added\n\n- New feature.\n\n### Fixed\n\n- A bug.\n"
    )
    assert list(tmp_path.iterdir()) == [path]


def test_release_defaults_to_today_in_utc(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)
    today = subprocess.run(
        ["date", "-u", "+%Y-%m-%d"], capture_output=True, text=True, check=True
    ).stdout.strip()
    env = {k: v for k, v in os.environ.items() if k != "CHANGELOG_DATE"}

    result = subprocess.run(
        ["bash", str(RELEASE), "3.0.0", str(path)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )

    assert result.returncode == 0
    assert f"## [3.0.0] - {today}\n" in path.read_text()


def test_release_with_empty_unreleased_fails_and_keeps_file(tmp_path: Path) -> None:
    content = "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2025-01-01\n\n- First.\n"
    path = write(tmp_path, content)
    before = path.read_bytes()

    result = run(RELEASE, "2.0.0", str(path))

    assert result.returncode == 1
    assert result.stderr != ""
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_release_without_unreleased_fails_and_keeps_file(tmp_path: Path) -> None:
    path = write(tmp_path, "# Changelog\n\n## [1.0.0] - 2025-01-01\n\n- First.\n")
    before = path.read_bytes()

    result = run(RELEASE, "2.0.0", str(path))

    assert result.returncode == 1
    assert result.stderr != ""
    assert path.read_bytes() == before


def test_release_with_existing_version_fails_and_keeps_file(tmp_path: Path) -> None:
    path = write(tmp_path, CHANGELOG)
    before = path.read_bytes()

    result = run(RELEASE, "2.0.0", str(path))

    assert result.returncode == 1
    assert "2.0.0" in result.stderr
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]
