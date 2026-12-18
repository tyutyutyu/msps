#!/usr/bin/env python

import re
import sys
from pathlib import Path

from msps.config import Config
from msps.maven import Maven
from msps.model import MavenProfiles
from msps.ui import Printer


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
            raise FileNotFoundError("No settings profile file found")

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
        try:
            target = self._maven.maven_settings.readlink()
        except FileNotFoundError:
            return None

        match = re.fullmatch(self._config.settings_file_pattern, target.name)
        return match.group(1) if match else None

    def _get_next_profile(self) -> str:
        if not self._current_profile:
            return str(next(iter(self._profiles)))
        profiles: list[str] = list(self._profiles.keys())
        if profiles.index(self._current_profile) == len(profiles) - 1:
            return profiles[0]
        return profiles[profiles.index(self._current_profile) + 1]

    def _validate_profile(self, profile: str) -> None:
        if profile not in self._profiles:
            self._printer.print_missing_profile(
                str(self._maven.m2_home), profile, self._profiles
            )
            sys.exit(1)

    def _switch_to(self, next_profile: str) -> None:
        next_settings = Path(self._profiles[next_profile])
        self._maven.maven_settings.unlink()
        self._maven.maven_settings.symlink_to(next_settings)

        self._printer.print_result_l2(
            str(self._maven.m2_home),
            self._current_profile,
            next_profile,
            self._profiles,
        )
