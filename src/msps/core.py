#!/usr/bin/env python

import os
import re
from pathlib import Path

from msps.config import Config
from msps.maven import Maven
from msps.model import MavenProfiles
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

    def switch_to(self, profile: str | None) -> None:
        if profile:
            self._validate_profile(profile)
            self._switch_to(profile)
        else:
            self.switch_next()

    def switch_next(self) -> None:
        self._switch_to(self._get_next_profile())

    def list(self) -> None:
        self._printer.print_profiles(self._profiles)

    def _get_current_profile(self) -> str | None:
        settings = self._maven.maven_settings
        if not settings.is_symlink():
            return None
        try:
            target = settings.readlink()
        except OSError:
            return None

        target_path = os.path.normpath(settings.parent / target)
        for name, path in self._profiles.items():
            if os.path.normpath(path) == target_path:
                return name
        return None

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

    def _switch_to(self, next_profile: str) -> None:
        settings = self._maven.maven_settings
        if os.path.lexists(settings) and not settings.is_symlink():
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
