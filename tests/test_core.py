import os
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

import msps.core
from msps.cli import app
from msps.config import Config
from msps.core import (
    MissingProfileError,
    Msps,
    MspsError,
    diff_profile_files,
    find_settings_profiles,
)
from msps.maven import Maven
from msps.model import NoActiveProfile


@pytest.fixture
def m2_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use an empty temporary directory as the Maven home and as HOME."""
    home = tmp_path / "home"
    home.mkdir()
    m2 = tmp_path / "m2"
    m2.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("M2_HOME", str(m2))
    return m2


def write_profiles(m2: Path, names: list[str], current: str | None = None) -> None:
    for name in names:
        (m2 / f"settings__{name}.xml").write_text(f"<settings>{name}</settings>")
    if current is not None:
        (m2 / "settings.xml").symlink_to(m2 / f"settings__{current}.xml")


def link_target(m2: Path) -> str:
    return os.readlink(m2 / "settings.xml")


def test_discovery_maps_names_to_paths_ordered_by_name(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_profiles(m2_home, ["c", "a", "b"])
    # Path.glob gives no ordering guarantee, so return the files out of name order.
    unordered = [str(m2_home / f"settings__{name}.xml") for name in ["c", "a", "b"]]
    monkeypatch.setattr(
        Path, "glob", lambda self, pattern: iter([Path(p) for p in unordered])
    )
    assert list(find_settings_profiles(Maven(), Config()).items()) == [
        ("a", str(m2_home / "settings__a.xml")),
        ("b", str(m2_home / "settings__b.xml")),
        ("c", str(m2_home / "settings__c.xml")),
    ]


def test_discovery_ignores_non_profile_files(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"])
    (m2_home / "settings.xml").write_text("<settings/>")
    (m2_home / "other.xml").write_text("<other/>")
    (m2_home / "settings__b.txt").write_text("not xml")
    (m2_home / "notes.md").write_text("notes")
    assert list(find_settings_profiles(Maven(), Config())) == ["a"]


def test_no_profile_file_raises_readable_error(m2_home: Path) -> None:
    (m2_home / "settings.xml").write_text("<settings/>")
    with pytest.raises(MspsError) as excinfo:
        Msps(maven=Maven())
    message = str(excinfo.value)
    assert str(m2_home) in message
    assert "settings__<profile_name>.xml" in message


def test_current_profile_from_symlink(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    assert Msps(maven=Maven())._current_profile == "a"


def test_current_profile_is_none_without_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    assert Msps(maven=Maven())._current_profile is None


def test_switch_to_named_profile(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    Msps(maven=Maven()).switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")
    assert "Profile changed from a to b." in capsys.readouterr().out


@pytest.mark.parametrize("switch", ["switch_to_none", "switch_next"])
def test_rotation_wraps_around(m2_home: Path, switch: str) -> None:
    write_profiles(m2_home, ["a", "b", "c"], current="a")
    for expected in ["b", "c", "a"]:
        msps = Msps(maven=Maven())
        if switch == "switch_next":
            msps.switch_next()
        else:
            msps.switch_to(None)
        assert link_target(m2_home) == str(m2_home / f"settings__{expected}.xml")


def test_next_profile_without_current_is_first_by_name(m2_home: Path) -> None:
    write_profiles(m2_home, ["b", "a"])
    assert Msps(maven=Maven())._get_next_profile() == "a"


def test_switch_to_missing_profile_raises_and_keeps_link(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    with pytest.raises(MissingProfileError) as excinfo:
        Msps(maven=Maven()).switch_to("missing")
    assert excinfo.value.profile == "missing"
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_list_prints_profile_names(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["alpha", "beta"], current="alpha")
    Msps(maven=Maven()).list()
    out = capsys.readouterr().out
    assert "Available settings profiles:" in out
    assert "alpha" in out
    assert "beta" in out


def test_switch_creates_link_without_settings_file(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["b", "a"])
    Msps(maven=Maven()).switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")
    assert "Profile changed from <empty> to b." in capsys.readouterr().out


def test_switch_next_creates_first_link_without_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["b", "a"])
    Msps(maven=Maven()).switch_to(None)
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_regular_settings_file_has_no_current_profile_and_lists(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["a"])
    (m2_home / "settings.xml").write_text("<settings>original</settings>")
    msps = Msps(maven=Maven())
    assert msps._current_profile is None
    msps.list()
    assert "Available settings profiles:" in capsys.readouterr().out


def test_switch_refuses_regular_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"])
    settings = m2_home / "settings.xml"
    settings.write_bytes(b"<settings>original</settings>")
    with pytest.raises(MspsError) as excinfo:
        Msps(maven=Maven()).switch_to("a")
    message = str(excinfo.value)
    assert "not a symbolic link" in message
    assert "settings__<name>.xml" in message
    assert "No changes were made." in message
    assert settings.read_bytes() == b"<settings>original</settings>"
    assert not settings.is_symlink()
    assert sorted(p.name for p in m2_home.iterdir()) == [
        "settings.xml",
        "settings__a.xml",
    ]


def test_dangling_link_has_no_current_profile_and_is_replaced(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    (m2_home / "settings.xml").symlink_to(m2_home / "gone.xml")
    msps = Msps(maven=Maven())
    assert msps._current_profile is None
    msps.switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")


def test_link_to_foreign_file_is_replaced(m2_home: Path, tmp_path: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    foreign = tmp_path / "elsewhere" / "settings__a.xml"
    foreign.parent.mkdir()
    foreign.write_text("<settings>foreign</settings>")
    (m2_home / "settings.xml").symlink_to(foreign)
    msps = Msps(maven=Maven())
    assert msps._current_profile is None
    msps.switch_to("a")
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")
    assert foreign.read_text() == "<settings>foreign</settings>"


def test_switch_refuses_profile_removed_after_discovery(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    msps = Msps(maven=Maven())
    (m2_home / "settings__b.xml").unlink()
    with pytest.raises(MspsError, match="does not exist"):
        msps.switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")
    assert not any(p.name.startswith(".msps") for p in m2_home.iterdir())


def test_switch_refuses_profile_outside_maven_home(
    m2_home: Path, tmp_path: Path
) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    msps = Msps(maven=Maven())
    outside = tmp_path / "outside" / "settings__b.xml"
    outside.parent.mkdir()
    outside.write_text("<settings/>")
    msps._profiles["b"] = str(outside)
    with pytest.raises(MspsError, match="not located directly"):
        msps.switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_switch_supports_profile_file_that_is_a_symlink(
    m2_home: Path, tmp_path: Path
) -> None:
    write_profiles(m2_home, ["a"], current="a")
    dotfiles = tmp_path / "dotfiles"
    dotfiles.mkdir()
    real = dotfiles / "b.xml"
    real.write_text("<settings>b</settings>")
    (m2_home / "settings__b.xml").symlink_to(real)
    Msps(maven=Maven()).switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")


def test_failed_replacement_keeps_previous_link_and_removes_temporary(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    msps = Msps(maven=Maven())

    def fail(src: object, dst: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(MspsError, match="replace failed"):
        msps.switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")
    assert sorted(p.name for p in m2_home.iterdir()) == [
        "settings.xml",
        "settings__a.xml",
        "settings__b.xml",
    ]


def test_existing_temporary_name_is_not_touched(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    temporary = m2_home / f".msps-settings-{os.getpid()}.tmp"
    temporary.write_text("user file")
    with pytest.raises(MspsError):
        Msps(maven=Maven()).switch_to("b")
    assert temporary.read_text() == "user file"
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_os_error_text_is_reported(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    msps = Msps(maven=Maven())

    def deny(self: Path, target: object, *args: object, **kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "symlink_to", deny)
    with pytest.raises(MspsError, match="Permission denied"):
        msps.switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_cli_switch_changes_link(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    result = CliRunner().invoke(app, ["switch", "b"], env={"M2_HOME": str(m2_home)})
    assert result.exit_code == 0
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")


def test_cli_switch_missing_profile_exits_with_one(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    result = CliRunner().invoke(
        app, ["switch", "missing"], env={"M2_HOME": str(m2_home)}
    )
    assert result.exit_code == 1
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")


def test_importing_core_exposes_no_module_level_collaborators() -> None:
    assert not any(hasattr(msps.core, n) for n in ("maven", "config", "printer"))


def test_cli_list_uses_m2_home_set_only_for_the_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("M2_HOME", raising=False)
    other = tmp_path / "other"
    other.mkdir()
    write_profiles(other, ["gamma", "delta"])
    result = CliRunner().invoke(app, ["list"], env={"M2_HOME": str(other)})
    assert result.exit_code == 0
    assert "gamma" in result.output
    assert "delta" in result.output
    assert "M2_HOME" not in os.environ


def run_cli(m2: Path, *args: str) -> Result:
    return CliRunner().invoke(app, list(args), env={"M2_HOME": str(m2)})


def assert_no_traceback(result: Result) -> None:
    assert "Traceback" not in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_cli_switch_without_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    result = run_cli(m2_home, "switch", "b")
    assert result.exit_code == 0
    assert "Profile changed from <empty> to b." in result.output
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")
    assert_no_traceback(result)


def test_cli_switch_next_without_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["b", "a"])
    result = run_cli(m2_home, "switch")
    assert result.exit_code == 0
    assert "Profile changed from <empty> to a." in result.output
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")
    assert_no_traceback(result)


def test_cli_regular_settings_file(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"])
    settings = m2_home / "settings.xml"
    settings.write_bytes(b"keep")

    listed = run_cli(m2_home, "list")
    assert listed.exit_code == 0
    assert_no_traceback(listed)

    for args in (["switch", "a"], ["switch"]):
        result = run_cli(m2_home, *args)
        assert result.exit_code == 1
        assert "not a symbolic link" in result.output
        assert "No changes were made." in result.output
        assert_no_traceback(result)
        assert settings.read_bytes() == b"keep"
        assert not settings.is_symlink()


@pytest.mark.parametrize("args", [["list"], ["switch"], ["switch", "a"]])
def test_cli_no_profile_file(m2_home: Path, args: list[str]) -> None:
    result = run_cli(m2_home, *args)
    assert result.exit_code == 1
    assert "No settings profile file found" in result.output
    assert "settings__<profile_name>.xml" in result.output
    assert_no_traceback(result)


def test_cli_unknown_profile_prints_panel(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"], current="a")
    result = run_cli(m2_home, "switch", "missing")
    assert result.exit_code == 1
    assert "Missing profile: missing" in result.output
    assert_no_traceback(result)


def test_active_profile_is_read_on_demand_after_a_switch(m2_home: Path) -> None:
    write_profiles(m2_home, ["work", "home"], current="work")
    msps_instance = Msps()
    assert msps_instance.active_profile is not None
    assert msps_instance.active_profile.name == "work"
    msps_instance.switch_to("home")
    assert msps_instance.active_profile is not None
    assert msps_instance.active_profile.name == "home"
    assert msps_instance.active_profile.path == str(m2_home / "settings__home.xml")


def test_diff_profile_files_returns_unified_diff(tmp_path: Path) -> None:
    path_a = tmp_path / "settings__a.xml"
    path_b = tmp_path / "settings__b.xml"
    path_a.write_text("1\n2\n3\n4\n5\n6\n7\n8\n9\n")
    path_b.write_text("1\n2\n3\n4\nfive\n6\n7\n8\n9\n")
    assert diff_profile_files(path_a, path_b) == [
        "--- settings__a.xml\n",
        "+++ settings__b.xml\n",
        "@@ -2,7 +2,7 @@\n",
        " 2\n",
        " 3\n",
        " 4\n",
        "-5\n",
        "+five\n",
        " 6\n",
        " 7\n",
        " 8\n",
    ]


def test_diff_profile_files_is_empty_for_identical_files(tmp_path: Path) -> None:
    path_a = tmp_path / "settings__a.xml"
    path_a.write_text("<settings/>\n")
    assert diff_profile_files(path_a, path_a) == []


def test_diff_profile_files_replaces_invalid_utf8(tmp_path: Path) -> None:
    path_a = tmp_path / "settings__a.xml"
    path_b = tmp_path / "settings__b.xml"
    path_a.write_bytes(b"<a>\xff</a>\n")
    path_b.write_bytes(b"<a/>\n")
    assert "-<a>\ufffd</a>\n" in diff_profile_files(path_a, path_b)


def test_diff_profile_files_reports_unreadable_file(tmp_path: Path) -> None:
    path_a = tmp_path / "settings__a.xml"
    path_a.write_text("<a/>\n")
    with pytest.raises(MspsError, match="Could not read"):
        diff_profile_files(path_a, tmp_path / "settings__missing.xml")


def copy_profile(m2: Path, name: str) -> None:
    (m2 / "settings.xml").write_bytes((m2 / f"settings__{name}.xml").read_bytes())


def test_copy_switch_creates_regular_file_with_profile_bytes(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["a", "b"])
    Msps(maven=Maven()).switch_to("b", copy=True)
    settings = m2_home / "settings.xml"
    assert not settings.is_symlink()
    assert settings.read_bytes() == (m2_home / "settings__b.xml").read_bytes()
    assert "Profile changed from <empty> to b." in capsys.readouterr().out
    assert sorted(p.name for p in m2_home.iterdir()) == [
        "settings.xml",
        "settings__a.xml",
        "settings__b.xml",
    ]


def test_copy_rotation_wraps_around(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b", "c"])
    copy_profile(m2_home, "a")
    for expected in ["b", "c", "a"]:
        Msps(maven=Maven()).switch_to(None, copy=True)
        settings = m2_home / "settings.xml"
        assert not settings.is_symlink()
        assert settings.read_bytes() == f"<settings>{expected}</settings>".encode()


def test_copy_is_the_active_profile(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    copy_profile(m2_home, "b")
    active = Msps(maven=Maven()).active_profile
    assert active is not None
    assert active.name == "b"
    assert active.path == str(m2_home / "settings__b.xml")


def test_identical_profiles_report_the_first_by_name(m2_home: Path) -> None:
    for name in ["b", "a"]:
        (m2_home / f"settings__{name}.xml").write_text("same")
    (m2_home / "settings.xml").write_text("same")
    assert Msps(maven=Maven())._current_profile == "a"


def test_same_size_different_content_is_not_active(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"])
    (m2_home / "settings.xml").write_text("<settings>x</settings>")
    assert Msps(maven=Maven())._current_profile is None


@pytest.mark.parametrize("copy", [True, False])
def test_edited_copy_is_never_overwritten(m2_home: Path, copy: bool) -> None:
    write_profiles(m2_home, ["a", "b"])
    copy_profile(m2_home, "a")
    settings = m2_home / "settings.xml"
    settings.write_bytes(settings.read_bytes() + b"\nedited")
    before = settings.read_bytes()
    with pytest.raises(MspsError, match="not a symbolic link"):
        Msps(maven=Maven()).switch_to("b", copy=copy)
    assert settings.read_bytes() == before
    assert not settings.is_symlink()


def test_unmodified_copy_is_replaced_by_link(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    copy_profile(m2_home, "a")
    Msps(maven=Maven()).switch_to("b")
    assert link_target(m2_home) == str(m2_home / "settings__b.xml")


def test_link_is_replaced_by_copy(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    Msps(maven=Maven()).switch_to("b", copy=True)
    settings = m2_home / "settings.xml"
    assert not settings.is_symlink()
    assert settings.read_bytes() == b"<settings>b</settings>"


def test_failed_copy_keeps_previous_file_and_removes_temporary(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_profiles(m2_home, ["a", "b"])
    copy_profile(m2_home, "a")
    msps = Msps(maven=Maven())

    def fail(src: object, dst: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(MspsError, match="replace failed"):
        msps.switch_to("b", copy=True)
    assert (m2_home / "settings.xml").read_bytes() == b"<settings>a</settings>"
    assert sorted(p.name for p in m2_home.iterdir()) == [
        "settings.xml",
        "settings__a.xml",
        "settings__b.xml",
    ]


def test_copy_is_private_even_with_a_permissive_umask(m2_home: Path) -> None:
    write_profiles(m2_home, ["a", "b"])
    (m2_home / "settings__b.xml").chmod(0o600)
    previous = os.umask(0o022)
    try:
        Msps(maven=Maven()).switch_to("b", copy=True)
    finally:
        os.umask(previous)
    assert (m2_home / "settings.xml").stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("copy", [True, False])
def test_profile_linked_to_settings_does_not_match_itself(
    m2_home: Path, copy: bool
) -> None:
    write_profiles(m2_home, ["b"])
    settings = m2_home / "settings.xml"
    settings.write_bytes(b"<settings>edited</settings>")
    (m2_home / "settings__a.xml").symlink_to(settings)
    with pytest.raises(MspsError, match="not a symbolic link"):
        Msps(maven=Maven()).switch_to("b", copy=copy)
    assert settings.read_bytes() == b"<settings>edited</settings>"


def test_unreadable_candidate_does_not_hide_a_later_match(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ["a", "b"]:
        (m2_home / f"settings__{name}.xml").write_text("same")
    (m2_home / "settings.xml").write_text("same")
    original = Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self.name == "settings__a.xml":
            raise PermissionError("unreadable")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    assert Msps(maven=Maven())._current_profile == "b"


def test_settings_directory_is_not_replaced(m2_home: Path) -> None:
    write_profiles(m2_home, ["a"])
    (m2_home / "settings.xml").mkdir()
    msps = Msps(maven=Maven())
    assert msps._current_profile is None
    with pytest.raises(MspsError, match="not a symbolic link"):
        msps.switch_to("a", copy=True)
    assert (m2_home / "settings.xml").is_dir()


def test_unreadable_profile_during_comparison_means_no_active_profile(
    m2_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_profiles(m2_home, ["a"])
    copy_profile(m2_home, "a")

    def deny(self: Path) -> bytes:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", deny)
    result = Msps(maven=Maven()).check_active_profile()
    assert isinstance(result, NoActiveProfile)
    assert "Permission denied" in result.reason
