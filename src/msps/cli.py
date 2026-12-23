import builtins
import json
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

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
    copy: Annotated[
        bool,
        typer.Option(
            "--copy",
            envvar="MSPS_COPY",
            help=(
                "Copy the profile file to settings.xml instead of linking it. "
                "Can also be enabled with the MSPS_COPY environment variable."
            ),
        ),
    ] = False,
) -> None:
    """Switch to the next profile or the specified profile."""
    with _report_errors():
        Msps().switch_to(profile, copy)


@app.command()
def list() -> None:
    with _report_errors():
        Msps().list()


def _stdout_is_terminal() -> bool:
    return sys.stdout.isatty()


@app.command()
def show(
    profile: Annotated[
        str | None, typer.Argument(autocompletion=complete_profile)
    ] = None,
) -> None:
    """Print the content of a profile's settings file (the active one by default)."""
    with _report_errors():
        if profile is None:
            try:
                result = Msps().check_active_profile()
            except MspsError:
                result = NoActiveProfile(
                    "No settings profile file found "
                    "(profile files must be named settings__<profile_name>.xml)."
                )
            if isinstance(result, NoActiveProfile):
                typer.echo(result.reason, err=True)
                raise typer.Exit(code=1)
            path = Path(result.path)
        else:
            path = Msps().profile_path(profile)

        if _stdout_is_terminal():
            try:
                Printer().print_file(path)
            except OSError as error:
                raise MspsError(f"Could not read {path}: {error}") from error
        else:
            try:
                data = path.read_bytes()
            except OSError as error:
                raise MspsError(f"Could not read {path}: {error}") from error
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()


@app.command()
def diff(
    profile_a: Annotated[str, typer.Argument(autocompletion=complete_profile)],
    profile_b: Annotated[str, typer.Argument(autocompletion=complete_profile)],
) -> None:
    """Print the unified diff of two profiles' settings files.

    Exits with 0 whenever the comparison ran, whether or not the files differ.
    """
    with _report_errors():
        msps = Msps()
        path_a = msps.profile_path(profile_a)
        path_b = msps.profile_path(profile_b)
        lines = diff_profile_files(path_a, path_b)

    if not lines:
        typer.echo(f"Profiles {profile_a} and {profile_b} are identical.", err=True)
        return

    text = "".join(lines)
    if _stdout_is_terminal():
        Printer().print_diff(text)
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()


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
