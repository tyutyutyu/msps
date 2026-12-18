from typing import Annotated

import typer

from msps.core import Msps

app = typer.Typer()


@app.command()
def switch(profile: Annotated[str | None, typer.Argument()] = None) -> None:
    Msps().switch_to(profile)


@app.command()
def list() -> None:
    Msps().list()


if __name__ == "__main__":
    app()
