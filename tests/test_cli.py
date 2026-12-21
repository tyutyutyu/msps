import json
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from msps.cli import app, complete_profile


def test_cli_imports() -> None:
    """Verify msps.cli and its typer dependency are importable."""
    assert app is not None


def test_cli_help() -> None:
    """Verify the main CLI entry point shows both subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "switch" in result.output
    assert "list" in result.output
    assert "current" in result.output
    assert "show" in result.output


def test_switch_help() -> None:
    """Verify the switch subcommand responds to --help without touching the disk."""
    runner = CliRunner()
    result = runner.invoke(app, ["switch", "--help"])
    assert result.exit_code == 0


def test_list_help() -> None:
    """Verify the list subcommand responds to --help without touching the filesystem."""
    runner = CliRunner()
    result = runner.invoke(app, ["list", "--help"])
    assert result.exit_code == 0


def _make_home(tmp_path: Path) -> Path:
    for name in ("work", "home"):
        (tmp_path / f"settings__{name}.xml").write_text("<settings/>")
    return tmp_path


def _invoke(tmp_path: Path, *args: str) -> Result:
    return CliRunner().invoke(app, ["current", *args], env={"M2_HOME": str(tmp_path)})


def _assert_clean_stdout(result: Result) -> None:
    assert "\x1b" not in result.stdout
    assert "╭" not in result.stdout


def test_current_plain(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings.xml").symlink_to(tmp_path / "settings__work.xml")
    result = _invoke(tmp_path)
    assert result.exit_code == 0
    assert result.stdout == "work\n"
    _assert_clean_stdout(result)


def test_current_json(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings.xml").symlink_to("settings__work.xml")
    result = _invoke(tmp_path, "--json")
    assert result.exit_code == 0
    assert result.stdout.count("\n") == 1
    assert json.loads(result.stdout) == {
        "profile": "work",
        "path": str(tmp_path / "settings__work.xml"),
    }
    _assert_clean_stdout(result)


def _no_active_missing(tmp_path: Path) -> None:
    _make_home(tmp_path)


def _no_active_regular_file(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings.xml").write_text("<settings/>")


def _no_active_unknown_target(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "other.txt").write_text("x")
    (tmp_path / "settings.xml").symlink_to(tmp_path / "other.txt")


def _no_active_no_profiles(tmp_path: Path) -> None:
    pass


def _no_active_directory_profile(tmp_path: Path) -> None:
    (tmp_path / "settings__work.xml").mkdir()
    (tmp_path / "settings.xml").symlink_to(tmp_path / "settings__work.xml")


def _no_active_dangling_profile(tmp_path: Path) -> None:
    (tmp_path / "settings__work.xml").symlink_to(tmp_path / "gone.xml")
    (tmp_path / "settings.xml").symlink_to(tmp_path / "settings__work.xml")


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        (_no_active_missing, "settings.xml does not exist."),
        (_no_active_regular_file, "settings.xml is not a symbolic link."),
        (_no_active_unknown_target, "which is not a profile file."),
        (_no_active_no_profiles, "No settings profile file found"),
        (_no_active_directory_profile, "does not exist or is not a file."),
        (_no_active_dangling_profile, "does not exist or is not a file."),
    ],
)
@pytest.mark.parametrize("json_mode", [False, True])
def test_current_no_active_profile(
    tmp_path: Path, setup: Callable[[Path], None], reason: str, json_mode: bool
) -> None:
    setup(tmp_path)
    result = _invoke(tmp_path, *(["--json"] if json_mode else []))
    assert result.exit_code == 1
    if json_mode:
        assert result.stdout == '{"profile": null, "path": null}\n'
    else:
        assert result.stdout == ""
    assert reason in result.stderr
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stderr
    assert "Traceback" not in result.stdout
    _assert_clean_stdout(result)


def test_complete_profile_filters_by_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("M2_HOME", str(tmp_path))
    for name in ("work", "personal"):
        (tmp_path / f"settings__{name}.xml").write_text("<settings/>")
    assert complete_profile("") == ["personal", "work"]
    assert complete_profile("w") == ["work"]
    assert complete_profile("x") == []


def test_complete_profile_without_profiles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("M2_HOME", str(tmp_path))
    assert complete_profile("") == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_complete_profile_missing_maven_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("M2_HOME", str(tmp_path / "missing"))
    assert complete_profile("") == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


_CONTENT = "<settings>\n  <!-- Grüße, 日本語 -->\n</settings>".encode()


def _show(tmp_path: Path, *args: str) -> Result:
    return CliRunner().invoke(app, ["show", *args], env={"M2_HOME": str(tmp_path)})


def test_show_profile_writes_unchanged_bytes(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings__work.xml").write_bytes(_CONTENT)
    result = _show(tmp_path, "work")
    assert result.exit_code == 0
    assert result.stdout_bytes == _CONTENT
    assert result.stderr == ""


def test_show_without_argument_shows_active_profile(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings__work.xml").write_bytes(_CONTENT)
    (tmp_path / "settings.xml").symlink_to(tmp_path / "settings__work.xml")
    result = _show(tmp_path)
    assert result.exit_code == 0
    assert result.stdout_bytes == _CONTENT


def test_show_without_active_profile(tmp_path: Path) -> None:
    _make_home(tmp_path)
    result = _show(tmp_path)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "settings.xml does not exist." in result.stderr
    assert len(result.stderr.splitlines()) == 1


def test_show_without_argument_in_empty_home(tmp_path: Path) -> None:
    result = _show(tmp_path)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "No settings profile file found" in result.stderr
    assert len(result.stderr.splitlines()) == 1


def test_show_unknown_profile(tmp_path: Path) -> None:
    _make_home(tmp_path)
    result = _show(tmp_path, "nope")
    assert result.exit_code == 1
    assert "Missing profile" in result.output


def test_show_unreadable_profile(tmp_path: Path) -> None:
    _make_home(tmp_path)
    (tmp_path / "settings__work.xml").unlink()
    (tmp_path / "settings__work.xml").mkdir()
    result = _show(tmp_path, "work")
    assert result.exit_code == 1
    assert "Could not read" in result.output
    assert "Traceback" not in result.output


def test_show_uses_highlighting_on_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_home(tmp_path)
    monkeypatch.setenv("M2_HOME", str(tmp_path))
    printed: list[Path] = []
    monkeypatch.setattr("msps.cli._stdout_is_terminal", lambda: True)
    monkeypatch.setattr(
        "msps.cli.Printer.print_file", lambda _self, path: printed.append(path)
    )
    result = CliRunner().invoke(app, ["show", "work"])
    assert result.exit_code == 0
    assert printed == [tmp_path / "settings__work.xml"]
