import builtins
import json
from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

import typer

from msps.config import Config
from msps.core import MissingProfileError, Msps, MspsError, find_settings_profiles
from msps.maven import Maven
from msps.model import NoActiveProfile
from msps.ui import Printer

app = typer.Typer()


@contextmanager
def _report_errors() -> Generator[None]:
    try:
        yield
    except MissingProfileError as error:
        Printer().print_missing_profile(error.m2_home, error.profile, error.profiles)
        raise typer.Exit(code=1) from error
    except MspsError as error:
        Printer().print_error(str(error))
        raise typer.Exit(code=1) from error


def complete_profile(incomplete: str) -> builtins.list[str]:
    """Return the profile names starting with ``incomplete`` for shell completion.

    Never raises and never prints, so a failure cannot corrupt the command line.
    """
    try:
        profiles = find_settings_profiles(Maven(), Config())
        return sorted(name for name in profiles if name.startswith(incomplete))
    except Exception:
        return []


@app.command()
def switch(
    profile: Annotated[
        str | None, typer.Argument(autocompletion=complete_profile)
    ] = None,
) -> None:
    with _report_errors():
        Msps().switch_to(profile)


@app.command()
def list() -> None:
    with _report_errors():
        Msps().list()


@app.command()
def current(
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Print the active profile in a machine-readable form."""
    try:
        result = Msps().check_active_profile()
    except MspsError:
        result = NoActiveProfile(
            "No settings profile file found "
            "(profile files must be named settings__<profile_name>.xml)."
        )

    if isinstance(result, NoActiveProfile):
        if json_output:
            typer.echo(json.dumps({"profile": None, "path": None}))
        typer.echo(result.reason, err=True)
        raise typer.Exit(code=1)

    if json_output:
        typer.echo(json.dumps({"profile": result.name, "path": result.path}))
    else:
        typer.echo(result.name)


if __name__ == "__main__":
    app()
