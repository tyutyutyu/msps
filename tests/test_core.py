import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

import msps.core
from msps.cli import app
from msps.config import Config
from msps.core import Msps, find_settings_profiles
from msps.maven import Maven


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


def test_no_profile_file_raises_file_not_found(m2_home: Path) -> None:
    (m2_home / "settings.xml").write_text("<settings/>")
    with pytest.raises(FileNotFoundError, match="No settings profile file found"):
        Msps(maven=Maven())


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


def test_switch_to_missing_profile_exits_and_keeps_link(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["a", "b"], current="a")
    with pytest.raises(SystemExit) as excinfo:
        Msps(maven=Maven()).switch_to("missing")
    assert excinfo.value.code == 1
    assert link_target(m2_home) == str(m2_home / "settings__a.xml")
    out = capsys.readouterr().out
    assert "Missing profile: missing" in out
    assert "No changes were made." in out


def test_list_prints_profile_names(
    m2_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_profiles(m2_home, ["alpha", "beta"], current="alpha")
    Msps(maven=Maven()).list()
    out = capsys.readouterr().out
    assert "Available settings profiles:" in out
    assert "alpha" in out
    assert "beta" in out


def test_known_defect_switch_fails_without_settings_file(m2_home: Path) -> None:
    # Known defect, pinned until it is fixed: unlinking the missing
    # settings.xml fails, so no link is created.
    write_profiles(m2_home, ["a"])
    with pytest.raises(FileNotFoundError):
        Msps(maven=Maven()).switch_to("a")
    assert not os.path.lexists(m2_home / "settings.xml")


def test_known_defect_regular_settings_file_raises_os_error(m2_home: Path) -> None:
    # Known defect, pinned until it is fixed: a regular settings.xml is not
    # a link, so reading it as one fails with OSError.
    write_profiles(m2_home, ["a"])
    settings = m2_home / "settings.xml"
    settings.write_text("<settings>original</settings>")
    with pytest.raises(OSError):
        Msps(maven=Maven())
    assert settings.read_text() == "<settings>original</settings>"
    assert not settings.is_symlink()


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
