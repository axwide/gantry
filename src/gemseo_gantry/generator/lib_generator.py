"""Generate the lib package.

lib holds everything gantry owns and rewrites on every build: IO dataclasses,
grammars, discipline base classes, the variables enum, the design space and
the scenario modules.
"""

import json
import math
import subprocess
from collections.abc import Iterable
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from gemseo_gantry.artifacts import ArtifactKind, GeneratedArtifact
from gemseo_gantry.model.data_model import (
    ADD_VARIABLE_METHODS,
    DataType,
    ProblemDefinition,
    Variable,
)
from gemseo_gantry.naming import (
    DESIGN_SPACE_FILENAME,
    constructor_name,
    discipline_base_filename,
    discipline_grammar_filename,
    discipline_io_filename,
    scenario_filename,
)
from gemseo_gantry.writer import DiskWriter, DryRunWriter, Writer

_DISK = DiskWriter()


def first_party_roots(package: str, modules: Iterable[str] = ()) -> set[str]:
    """Top-level names that generated imports of the user's own code start with.

    Args:
        package: Dotted package the modules are imported from (e.g.
            ``"myproject.lib"``), or ``""`` when they sit directly on the import root.
        modules: Module names imported directly from the import root. Only used
            when ``package`` is empty.

    Returns:
        The first dotted component of ``package``, or ``modules`` themselves when
        there is no package.
    """
    return {package.partition(".")[0]} if package else set(modules)


def _format_code(source: str, first_party: Iterable[str] = ()) -> str:
    """Drop unused imports, sort imports and format Python source code with ruff.

    Templates import everything a file might need and leave the pruning to ruff,
    instead of tracking which imports each variant uses.

    ruff normally decides what is first-party by looking for the module under
    its ``src`` directories, which default to the current working directory, so
    the output would depend on where gantry happens to be run from. Emptying
    ``src`` and naming the first-party packages explicitly keeps the output the
    same everywhere, with the user's own packages in their own block after the
    third-party one. ``--isolated`` keeps the user's own ruff configuration out
    of it for the same reason.

    Args:
        source: The Python source to format.
        first_party: Top-level names of the user's own packages or modules that
            ``source`` imports with absolute imports.

    Returns:
        The formatted source.
    """
    from ruff.__main__ import find_ruff_bin

    ruff = find_ruff_bin()
    settings = [
        "--isolated",
        "--config",
        "src = []",
        "--config",
        f"lint.isort.known-first-party = {json.dumps(sorted(first_party))}",
    ]
    fixed = subprocess.run(
        [ruff, "check", *settings, "--select", "F401,I", "--fix", "--exit-zero", "-"],
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout
    return subprocess.run(
        [ruff, "format", *settings, "-"],
        input=fixed,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout


def _display_description(description: str | None, unit: str | None) -> str:
    """Combine description and unit into a display string.

    Args:
        description: The description text, or None.
        unit: The unit text, or None.

    Returns:
        A formatted string like "Orbit altitude [km]" (with unit in brackets),
        or "Orbit altitude" (without unit), or "[km]" (unit only), or ""
        (empty string if both are missing). Whitespace is stripped.
    """
    desc = (description or "").strip()
    unit_str = (unit or "").strip()
    unit_formatted = f"[{unit_str}]" if unit_str else ""
    return f"{desc} {unit_formatted}".strip()


def generate_variables(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates the variables.py file with an enum of all problem variables.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated code should be saved.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("variables.jinja")

    variables_list = [
        {
            "name": var.name,
            "description": _display_description(var.description, var.unit),
        }
        for var in problem.variables
    ]

    content = template.render(variables=variables_list)
    content = _format_code(content)
    out = output_dir / "variables.py"
    writer.write(out, content)
    return [GeneratedArtifact(out, ArtifactKind.VARIABLES)]


def _number_literal(value: float, data_type: DataType) -> str:
    """Write a TOML number as Python source, as an int for an integer variable."""
    if math.isinf(value):
        # repr gives the bare name inf, which isn't defined in the generated code.
        return 'float("inf")' if value > 0 else 'float("-inf")'
    if data_type is DataType.INTEGER and float(value).is_integer():
        return str(int(value))
    return repr(float(value))


def _value_literal(value: float | list[float] | str, data_type: DataType) -> str:
    """Write a scalar, a list of numbers or a category label as Python source."""
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_number_literal(v, data_type) for v in value) + "]"
    return _number_literal(value, data_type)


def _add_variable_args(var: Variable) -> list[str]:
    """Return the arguments after the name of the ``add_*_variable`` call.

    Bounds and defaults are written as the TOML gives them, a scalar or a list,
    since GEMSEO broadcasts a scalar to every component itself. Absent ones are
    left out, so GEMSEO's own defaults apply: unbounded, and no current value.
    """
    if var.data_type in (DataType.CATEGORICAL, DataType.DISCRETE):
        args = [
            repr(tuple(var.categories or ()))
            if var.data_type is DataType.CATEGORICAL
            else _value_literal(var.choices or [], var.data_type)
        ]
        if var.default_value is not None:
            args.append(f"value={_value_literal(var.default_value, var.data_type)}")
        return args
    args = [f"size={var.dimension}"] if var.dimension > 1 else []
    for name, value in (
        ("lower_bound", var.lower_bound),
        ("upper_bound", var.upper_bound),
        ("value", var.default_value),
    ):
        if value is not None:
            args.append(f"{name}={_value_literal(value, var.data_type)}")
    return args


def generate_design_space(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates the design_space.py module with the problem's design space class.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated code should be saved.
        writer: Where the file goes. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("design_space.jinja")
    variables = [
        {
            "name": var.name,
            # One comment line per line, so a multi-line description stays a comment.
            "comment_lines": _display_description(
                var.description, var.unit
            ).splitlines(),
            "method": ADD_VARIABLE_METHODS[var.data_type],
            "args": _add_variable_args(var),
        }
        for var in problem.design_variables
    ]
    content = _format_code(template.render(variables=variables))
    out = output_dir / DESIGN_SPACE_FILENAME
    writer.write(out, content)
    return [GeneratedArtifact(out, ArtifactKind.DESIGN_SPACE)]


def _grammar_type(var: Variable) -> str:
    """Pydantic field annotation enforcing the value type for a grammar field.

    A categorical field is a plain ``str``: GEMSEO hands the discipline the label,
    and its Pydantic data converter only recognizes a bare ``str`` as a non-array
    type (axwide/gantry-internal#75), so ``Literal`` would get an array.
    """
    if var.data_type is DataType.CATEGORICAL:
        return "str"
    if var.data_type is DataType.INTEGER:
        return "NDArrayPydantic[np.int64]"
    return "NDArrayPydantic"


def _grammar_field_args(var: Variable, with_default: bool) -> list[str]:
    """Return the arguments of the grammar field's ``Field(...)``, as source."""
    args: list[str] = []
    description = _display_description(var.description, var.unit)
    if description:
        args.append(f"description={description!r}")
    if not with_default or var.default_value is None:
        return args
    if isinstance(var.default_value, str):
        args.append(f"default={var.default_value!r}")
    else:
        grammar_type = _grammar_type(var)
        values = _value_literal(var.default_values() or [], var.data_type)
        args.append(
            f'default_factory=lambda: cast("{grammar_type}", np.array({values}))'
        )
    return args


def generate_discipline_grammars(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates Pydantic grammar modules for discipline inputs and outputs.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated grammar modules should be saved.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("grammar.jinja")

    var_map = {var.name: var for var in problem.variables}
    written: list[GeneratedArtifact] = []

    for discipline in problem.disciplines:
        input_fields = [
            {
                "name": name,
                "grammar_type": _grammar_type(var_map[name]),
                "field_args": _grammar_field_args(var_map[name], with_default=True),
            }
            for name in sorted(discipline.inputs)
        ]
        output_fields = [
            {
                "name": name,
                "grammar_type": _grammar_type(var_map[name]),
                "field_args": _grammar_field_args(var_map[name], with_default=False),
            }
            for name in sorted(discipline.outputs)
        ]
        content = template.render(
            discipline_name=discipline.name,
            input_fields=input_fields,
            output_fields=output_fields,
        )
        content = _format_code(content)
        file_path = output_dir / discipline_grammar_filename(discipline.module)
        writer.write(file_path, content)
        written.append(GeneratedArtifact(file_path, ArtifactKind.DISCIPLINE_GRAMMAR))
    return written


def _io_type(var: Variable) -> str:
    """Return the annotation of a field of the generated IO classes.

    A categorical field is a ``Literal`` of its categories. Unlike the grammar,
    the IO classes aren't validated at run time, so they can be that precise and
    let a type checker catch a misspelled category.
    """
    if var.data_type is DataType.CATEGORICAL:
        labels = ", ".join(repr(label) for label in var.categories or [])
        return f"Literal[{labels}]"
    if var.data_type is DataType.INTEGER:
        return "NDArray[np.integer]"
    return "NDArray[np.floating]"


def generate_discipline_io(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates the <discipline>_io.py files with input/output dataclasses for each discipline.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated code should be saved.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("discipline_io.jinja")

    var_map = {var.name: var for var in problem.variables}
    written: list[GeneratedArtifact] = []

    for discipline in problem.disciplines:
        input_fields = [
            {"name": name, "type": _io_type(var_map[name])}
            for name in discipline.inputs
        ]
        output_fields = [
            {"name": name, "type": _io_type(var_map[name])}
            for name in discipline.outputs
        ]
        content = template.render(
            discipline_name=discipline.name,
            input_fields=input_fields,
            output_fields=output_fields,
            uses_literal=any(
                f["type"].startswith("Literal[") for f in input_fields + output_fields
            ),
            uses_array=any(
                f["type"].startswith("NDArray[") for f in input_fields + output_fields
            ),
        )
        content = _format_code(content)
        file_path = output_dir / discipline_io_filename(discipline.module)
        writer.write(file_path, content)
        written.append(GeneratedArtifact(file_path, ArtifactKind.DISCIPLINE_IO))
    return written


def generate_discipline_bases(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates the <discipline>_base.py files with grammar-wiring base classes for each discipline.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated code should be saved.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("discipline_base.jinja")
    written: list[GeneratedArtifact] = []

    for discipline in problem.disciplines:
        content = template.render(
            discipline_name=discipline.name,
            discipline_module=discipline.module,
        )
        content = _format_code(content)
        file_path = output_dir / discipline_base_filename(discipline.module)
        writer.write(file_path, content)
        written.append(GeneratedArtifact(file_path, ArtifactKind.DISCIPLINE_BASE))
    return written


def generate_scenario(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates one <ScenarioName>.py file per scenario in the problem definition.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated code should be saved.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("scenario.jinja")
    written: list[GeneratedArtifact] = []

    for scenario in problem.scenarios:
        sub_outputs = problem.sub_scenario_outputs_of(scenario)
        has_subs = bool(problem.sub_scenario_names_of(scenario))
        context = {
            "scenario_name": scenario.name,
            "constructor": constructor_name(scenario.module),
            "is_sampling_only": scenario.is_sampling_only,
            "design_variables": sorted(scenario.design_variables),
            "objectives": [
                {"var": objective.variable, "maximize": objective.maximize}
                for objective in scenario.objectives
            ],
            "plain_disciplines": sorted(problem.plain_discipline_names_of(scenario)),
            "sub_scenarios": sorted(problem.sub_scenario_names_of(scenario)),
            "constraints": [
                {
                    "var": constraint.variable,
                    "type": constraint.constraint_type,
                    "value": constraint.value,
                    "positive": constraint.positive,
                    "top_level_only": has_subs
                    and constraint.variable not in sub_outputs,
                }
                for constraint in scenario.constraints
            ],
            "observables": scenario.observables,
        }

        content = template.render(**context)
        content = _format_code(content)
        file_path = output_dir / scenario_filename(scenario.module)
        writer.write(file_path, content)
        written.append(GeneratedArtifact(file_path, ArtifactKind.SCENARIO))
    return written


def generate_lib(
    problem: ProblemDefinition,
    output_dir: Path,
    lib_name: str = "lib",
    dry_run: bool = False,
) -> list[GeneratedArtifact]:
    """Regenerates the lib package from the problem definition. Destructive and idempotent.

    Wipes and rebuilds output_dir/<lib_name>/. Never touches anything else in
    output_dir, and never writes an ``__init__.py`` outside lib: whether
    output_dir is a package is the user's call. Scaffold reads that choice back
    to work out how to import lib.

    Generated layout::

        output_dir/
            <lib_name>/
                __init__.py
                ...

    Args:
        problem: The parsed problem definition.
        output_dir: The directory to put the lib package in. Created if absent.
        lib_name: Name of the generated lib package directory. Defaults to ``"lib"``.
        dry_run: When True, render every file and return the same artifacts, but
            leave the disk untouched.

    Returns:
        List of generated artifacts under ``output_dir/lib_name/``, all with
        ``status=WRITTEN``.
    """
    writer: Writer = DryRunWriter() if dry_run else _DISK
    output_dir = Path(output_dir)
    writer.make_dir(output_dir)

    lib_dir = output_dir / lib_name
    writer.replace_dir(lib_dir)

    artifacts: list[GeneratedArtifact] = []
    init_path = lib_dir / "__init__.py"
    writer.write(init_path, "")
    artifacts.append(GeneratedArtifact(init_path, ArtifactKind.PACKAGE_INIT))

    artifacts += generate_variables(problem, lib_dir, writer)
    artifacts += generate_discipline_grammars(problem, lib_dir, writer)
    artifacts += generate_discipline_io(problem, lib_dir, writer)
    artifacts += generate_discipline_bases(problem, lib_dir, writer)
    artifacts += generate_design_space(problem, lib_dir, writer)
    artifacts += generate_scenario(problem, lib_dir, writer)
    return artifacts
