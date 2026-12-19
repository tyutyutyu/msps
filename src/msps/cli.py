from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

import typer

from msps.core import MissingProfileError, Msps, MspsError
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


@app.command()
def switch(profile: Annotated[str | None, typer.Argument()] = None) -> None:
    with _report_errors():
        Msps().switch_to(profile)


@app.command()
def list() -> None:
    with _report_errors():
        Msps().list()


if __name__ == "__main__":
    app()
