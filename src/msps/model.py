from typing import NamedTuple

MavenProfiles = dict[str, str]


class ActiveProfile(NamedTuple):
    name: str
    path: str


class NoActiveProfile(NamedTuple):
    reason: str
