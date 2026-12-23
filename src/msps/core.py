#!/usr/bin/env python

import difflib
import os
import re
from pathlib import Path

from msps.config import Config
from msps.maven import Maven
from msps.model import ActiveProfile, MavenProfiles, NoActiveProfile
from msps.ui import Printer


class MspsError(Exception):
    """A failure that is reported to the user as a readable message."""


class MissingProfileError(MspsError):
    def __init__(self, m2_home: str, profile: str, profiles: MavenProfiles) -> None:
        super().__init__(f"Missing profile: {profile}")
        self.m2_home = m2_home
        self.profile = profile
        self.profiles = profiles


def find_settings_profiles(maven: Maven, config: Config) -> MavenProfiles:
    profiles: MavenProfiles = {}
    for path in maven.m2_home.glob("*.xml"):
        match = re.fullmatch(config.settings_file_pattern, path.name)
        if match:
            profiles[match.group(1)] = str(path)
    return dict(sorted(profiles.items()))


def diff_profile_files(path_a: Path, path_b: Path) -> list[str]:
    """Return the unified diff (three context lines) of two profile files.

    The header names are the file names. The list is empty for identical files.
    """
    lines_a = _read_lines(path_a)
    lines_b = _read_lines(path_b)
    return list(
        difflib.unified_diff(lines_a, lines_b, fromfile=path_a.name, tofile=path_b.name)
    )


def _read_lines(path: Path) -> list[str]:
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError as error:
        raise MspsError(f"Could not read {path}: {error}") from error
    return text.splitlines(keepends=True)


class Msps:
    def __init__(
        self,
        maven: Maven | None = None,
        config: Config | None = None,
        printer: Printer | None = None,
    ) -> None:
        self._maven = maven or Maven()
        self._config = config or Config()
        self._printer = printer or Printer()

        self._profiles = find_settings_profiles(self._maven, self._config)
        if not self._profiles:
            raise MspsError(
                "No settings profile file found.\n"
                f"Maven home directory: {self._maven.m2_home}\n"
                "Profile files must be named settings__<profile_name>.xml."
            )

        self._current_profile = self._get_current_profile()

    @property
    def active_profile(self) -> ActiveProfile | None:
        result = self.check_active_profile()
        return result if isinstance(result, ActiveProfile) else None

    def check_active_profile(self) -> ActiveProfile | NoActiveProfile:
        """Detect the active profile now and name the reason when there is none."""
        name, reason = self._detect_current_profile()
        if name is None:
            return NoActiveProfile(reason)
        profile_file = Path(self._profiles[name])
        if not profile_file.is_file():
            return NoActiveProfile(
                f"The profile file {profile_file} does not exist or is not a file."
            )
        return ActiveProfile(name, os.path.abspath(profile_file))

    def profile_path(self, profile: str) -> Path:
        """Return the settings file of ``profile``; raise if the name is unknown."""
        self._validate_profile(profile)
        return Path(self._profiles[profile])

    def switch_to(self, profile: str | None, copy: bool = False) -> None:
        if profile:
            self._validate_profile(profile)
            self._switch_to(profile, copy)
        else:
            self.switch_next(copy)

    def switch_next(self, copy: bool = False) -> None:
        self._switch_to(self._get_next_profile(), copy)

    def list(self) -> None:
        self._printer.print_profiles(self._profiles)

    def _get_current_profile(self) -> str | None:
        return self._detect_current_profile()[0]

    def _detect_current_profile(self) -> tuple[str | None, str]:
        settings = self._maven.maven_settings
        if not os.path.lexists(settings):
            return None, f"{settings} does not exist."
        if not settings.is_symlink():
            return self._detect_profile_by_content(settings)
        try:
            target = settings.readlink()
        except OSError as error:
            return None, f"{settings} cannot be read: {error}"

        target_path = os.path.normpath(settings.parent / target)
        for name, path in self._profiles.items():
            if os.path.normpath(path) == target_path:
                return name, ""
        return None, f"{settings} points to {target_path}, which is not a profile file."

    def _detect_profile_by_content(self, settings: Path) -> tuple[str | None, str]:
        """Find the first profile (by name) whose file is byte-identical to settings."""
        reason = f"{settings} is not a symbolic link and matches no profile file."
        if not settings.is_file():
            return None, reason
        try:
            settings_stat = settings.stat()
            content = settings.read_bytes()
        except OSError as error:
            return None, f"{settings} cannot be compared with the profiles: {error}"
        for name, path in self._profiles.items():
            profile_file = Path(path)
            try:
                if not profile_file.is_file():
                    continue
                profile_stat = profile_file.stat()
                if profile_stat.st_size != settings_stat.st_size:
                    continue
                if os.path.samestat(profile_stat, settings_stat):
                    continue
                if profile_file.read_bytes() == content:
                    return name, ""
            except OSError:
                continue
        return None, reason

    def _get_next_profile(self) -> str:
        if not self._current_profile:
            return str(next(iter(self._profiles)))
        profiles: list[str] = list(self._profiles.keys())
        if profiles.index(self._current_profile) == len(profiles) - 1:
            return profiles[0]
        return profiles[profiles.index(self._current_profile) + 1]

    def _validate_profile(self, profile: str) -> None:
        if profile not in self._profiles:
            raise MissingProfileError(str(self._maven.m2_home), profile, self._profiles)

    def _switch_to(self, next_profile: str, copy: bool = False) -> None:
        settings = self._maven.maven_settings
        if (
            os.path.lexists(settings)
            and not settings.is_symlink()
            and self._detect_current_profile()[0] is None
        ):
            raise MspsError(
                f"{settings} is not a symbolic link managed by msps.\n"
                f"Rename it to settings__<name>.xml (for example "
                f"{self._maven.m2_home / 'settings__default.xml'}) "
                "and run the command again.\n"
                "No changes were made."
            )

        next_settings = Path(self._profiles[next_profile])
        self._check_target(next_settings)

        temporary = settings.with_name(f".msps-settings-{os.getpid()}.tmp")
        created = False
        try:
            if copy:
                data = next_settings.read_bytes()
                descriptor = os.open(
                    temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
                created = True
                with os.fdopen(descriptor, "wb") as file:
                    file.write(data)
            else:
                temporary.symlink_to(next_settings)
                created = True
            os.replace(temporary, settings)
        except OSError as error:
            if created:
                temporary.unlink(missing_ok=True)
            raise MspsError(
                f"Could not switch to profile {next_profile}: {error}\n"
                "No changes were made."
            ) from error

        self._printer.print_result_l2(
            str(self._maven.m2_home),
            self._current_profile,
            next_profile,
            self._profiles,
        )

    def _check_target(self, profile_file: Path) -> None:
        # The profile file's own symbolic link is deliberately not resolved.
        if profile_file.parent != self._maven.m2_home:
            raise MspsError(
                f"{profile_file} is not located directly in the Maven home "
                f"directory {self._maven.m2_home}.\n"
                "No changes were made."
            )
        if not profile_file.is_file():
            raise MspsError(
                f"The profile file {profile_file} does not exist or is not a file.\n"
                "No changes were made."
            )
