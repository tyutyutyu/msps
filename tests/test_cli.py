import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from msps.cli import app, complete_profile

USAGE_ERROR_EXIT_CODE = 2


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
    assert "diff" in result.output


def test_switch_help() -> None:
    """Verify the switch subcommand responds to --help without touching the disk."""
    runner = CliRunner()
    result = runner.invoke(app, ["switch", "--help"])
    assert result.exit_code == 0


def test_switch_help_shows_copy_option() -> None:
    result = CliRunner().invoke(app, ["switch", "--help"])
    output = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    assert "--copy" in output
    assert "MSPS_COPY" in output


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
    (tmp_path / "settings.xml").write_text("<edited/>")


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
        (
            _no_active_regular_file,
            "settings.xml is not a symbolic link and matches no profile file.",
        ),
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


def _diff(tmp_path: Path, *args: str) -> Result:
    return CliRunner().invoke(app, ["diff", *args], env={"M2_HOME": str(tmp_path)})


def _make_diff_home(tmp_path: Path) -> None:
    (tmp_path / "settings__a.xml").write_text("<settings>\n  <a/>\n</settings>\n")
    (tmp_path / "settings__b.xml").write_text("<settings>\n  <b/>\n</settings>\n")


def test_diff_different_profiles(tmp_path: Path) -> None:
    _make_diff_home(tmp_path)
    result = _diff(tmp_path, "a", "b")
    assert result.exit_code == 0
    assert result.stdout.startswith("--- settings__a.xml\n+++ settings__b.xml\n")
    lines = result.stdout.splitlines()
    assert [line for line in lines if line.startswith("-") and line[1] != "-"] == [
        "-  <a/>"
    ]
    assert [line for line in lines if line.startswith("+") and line[1] != "+"] == [
        "+  <b/>"
    ]
    assert result.stderr == ""


def test_diff_writes_unchanged_bytes(tmp_path: Path) -> None:
    (tmp_path / "settings__a.xml").write_bytes(
        "<s>\r\n  <a/> Grüße\r\n</s>\r\n".encode()
    )
    (tmp_path / "settings__b.xml").write_bytes(
        "<s>\r\n  <b/> 日本語\r\n</s>\r\n".encode()
    )
    result = _diff(tmp_path, "a", "b")
    assert result.exit_code == 0
    expected = (
        "--- settings__a.xml\n"
        "+++ settings__b.xml\n"
        "@@ -1,3 +1,3 @@\n"
        " <s>\r\n"
        "-  <a/> Grüße\r\n"
        "+  <b/> 日本語\r\n"
        " </s>\r\n"
    )
    assert result.stdout_bytes == expected.encode()


def test_diff_identical_profiles(tmp_path: Path) -> None:
    _make_diff_home(tmp_path)
    (tmp_path / "settings__c.xml").write_text("<settings>\n  <a/>\n</settings>\n")
    result = _diff(tmp_path, "a", "c")
    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == "Profiles a and c are identical.\n"


def test_diff_same_profile_twice(tmp_path: Path) -> None:
    _make_diff_home(tmp_path)
    result = _diff(tmp_path, "a", "a")
    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == "Profiles a and a are identical.\n"


@pytest.mark.parametrize("args", [("nope", "a"), ("a", "nope")])
def test_diff_unknown_profile(tmp_path: Path, args: tuple[str, str]) -> None:
    _make_diff_home(tmp_path)
    result = _diff(tmp_path, *args)
    assert result.exit_code == 1
    assert "Missing profile" in result.output
    assert "nope" in result.output


def test_diff_first_unknown_name_is_reported(tmp_path: Path) -> None:
    _make_diff_home(tmp_path)
    result = _diff(tmp_path, "one", "two")
    assert result.exit_code == 1
    assert "one" in result.output
    assert "two" not in result.output.replace("Maven", "")


@pytest.mark.parametrize("args", [(), ("a",)])
def test_diff_missing_argument(tmp_path: Path, args: tuple[str, ...]) -> None:
    _make_diff_home(tmp_path)
    result = _diff(tmp_path, *args)
    assert result.exit_code == USAGE_ERROR_EXIT_CODE


def test_diff_unreadable_profile(tmp_path: Path) -> None:
    _make_diff_home(tmp_path)
    (tmp_path / "settings__b.xml").unlink()
    (tmp_path / "settings__b.xml").mkdir()
    result = _diff(tmp_path, "a", "b")
    assert result.exit_code == 1
    assert "Could not read" in result.output
    assert "Traceback" not in result.output


def test_diff_uses_highlighting_on_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_diff_home(tmp_path)
    monkeypatch.setenv("M2_HOME", str(tmp_path))
    printed: list[str] = []
    monkeypatch.setattr("msps.cli._stdout_is_terminal", lambda: True)
    monkeypatch.setattr(
        "msps.cli.Printer.print_diff", lambda _self, text: printed.append(text)
    )
    result = CliRunner().invoke(app, ["diff", "a", "b"])
    assert result.exit_code == 0
    assert result.stdout == ""
    assert len(printed) == 1
    assert printed[0].startswith("--- settings__a.xml\n+++ settings__b.xml\n")


def _copy_home(tmp_path: Path) -> None:
    for name in ("a", "b"):
        (tmp_path / f"settings__{name}.xml").write_text(f"<{name}/>")


def test_current_reports_copied_profile(tmp_path: Path) -> None:
    _copy_home(tmp_path)
    (tmp_path / "settings.xml").write_bytes(b"<b/>")
    assert _invoke(tmp_path).stdout == "b\n"
    data = json.loads(_invoke(tmp_path, "--json").stdout)
    assert data == {"profile": "b", "path": str(tmp_path / "settings__b.xml")}


def test_current_reports_first_identical_profile_by_name(tmp_path: Path) -> None:
    for name in ("b", "a"):
        (tmp_path / f"settings__{name}.xml").write_text("<same/>")
    (tmp_path / "settings.xml").write_bytes(b"<same/>")
    assert _invoke(tmp_path).stdout == "a\n"


def test_switch_copy_option_and_environment_variable(tmp_path: Path) -> None:
    _copy_home(tmp_path)
    runner = CliRunner()
    result = runner.invoke(
        app, ["switch", "--copy", "a"], env={"M2_HOME": str(tmp_path)}
    )
    assert result.exit_code == 0
    assert "Profile changed from <empty> to a." in result.output
    settings = tmp_path / "settings.xml"
    assert not settings.is_symlink()
    assert settings.read_bytes() == b"<a/>"

    result = runner.invoke(
        app, ["switch"], env={"M2_HOME": str(tmp_path), "MSPS_COPY": "1"}
    )
    assert result.exit_code == 0
    assert not settings.is_symlink()
    assert settings.read_bytes() == b"<b/>"


@pytest.mark.parametrize("copy", [True, False])
def test_switch_refuses_edited_copy(tmp_path: Path, copy: bool) -> None:
    _copy_home(tmp_path)
    settings = tmp_path / "settings.xml"
    settings.write_bytes(b"<a/>edited")
    args = ["switch", "b", *(["--copy"] if copy else [])]
    result = CliRunner().invoke(app, args, env={"M2_HOME": str(tmp_path)})
    assert result.exit_code == 1
    assert settings.read_bytes() == b"<a/>edited"
    assert not settings.is_symlink()
