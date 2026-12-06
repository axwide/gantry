"""The ``gantry`` Typer app and its subcommands."""

from importlib.metadata import version
from typing import Annotated

import typer

from ._command import GantryCommand
from .build import build
from .diagram import diagram_app
from .init import init
from .scaffold import scaffold
from .schema import schema
from .validate import validate

app = typer.Typer(
    no_args_is_help=True,
    help="Generate GEMSEO glue code for MDAO problems from a TOML problem definition.",
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _print_version(value: bool) -> None:
    """Print the installed gantry version and exit, when ``--version`` is given.

    Args:
        value: Whether ``--version`` was passed.

    Raises:
        typer.Exit: When ``value`` is true, after printing the version.
    """
    if value:
        typer.echo(f"gantry {version('gemseo-gantry')}")
        raise typer.Exit


@app.callback()
def main(
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Show the installed gantry version and exit.",
        ),
    ] = False,
) -> None:
    """Handle the options that apply to ``gantry`` itself rather than a subcommand."""


app.command("init", cls=GantryCommand)(init)
app.command("build", cls=GantryCommand)(build)
app.command("scaffold", cls=GantryCommand)(scaffold)
app.command("schema", cls=GantryCommand)(schema)
app.command("validate", cls=GantryCommand)(validate)
app.add_typer(
    diagram_app,
    name="diagram",
    no_args_is_help=True,
    help="Generate N2 or XDSM diagrams from a problem definition TOML.",
)
