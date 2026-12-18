import os
from pathlib import Path


class Maven:
    def __init__(self) -> None:
        m2_home = os.environ.get("M2_HOME")
        self._m2_home = Path(m2_home) if m2_home else Path.home() / ".m2"
        self._maven_settings = self._m2_home / "settings.xml"

    @property
    def m2_home(self) -> Path:
        return self._m2_home

    @property
    def maven_settings(self) -> Path:
        return self._maven_settings
