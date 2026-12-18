import os
import unittest
from pathlib import Path
from unittest import mock

from msps.maven import Maven


class TestMaven(unittest.TestCase):
    @mock.patch.dict(os.environ, {"M2_HOME": "/custom/path"})
    def test_M2_HOME1(self) -> None:
        maven = Maven()
        self.assertEqual(maven.m2_home, Path("/custom/path"))
        self.assertEqual(maven.maven_settings, Path("/custom/path/settings.xml"))

    def test_M2_HOME2(self) -> None:
        with mock.patch.dict(os.environ):
            os.environ.pop("M2_HOME", None)
            maven = Maven()
        self.assertEqual(maven.m2_home, Path.home() / ".m2")
        self.assertEqual(maven.maven_settings, Path.home() / ".m2" / "settings.xml")

    @mock.patch.dict(os.environ, {"M2_HOME": ""})
    def test_empty_M2_HOME_is_treated_as_unset(self) -> None:
        self.assertEqual(Maven().m2_home, Path.home() / ".m2")
