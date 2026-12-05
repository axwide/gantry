"""The ``gantry`` Typer app and its subcommands."""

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
