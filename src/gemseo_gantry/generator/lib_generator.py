"""Generate the lib package.

lib holds everything gantry owns and rewrites on every build: IO dataclasses,
grammars, discipline base classes, the variables enum, the design space and
the scenario modules.
"""

import json
import keyword
import subprocess
from collections.abc import Iterable
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader

from gemseo_gantry.artifacts import ArtifactKind, GeneratedArtifact
from gemseo_gantry.model.data_model import DataType, ProblemDefinition
from gemseo_gantry.naming import (
    constructor_name,
    discipline_base_filename,
    discipline_grammar_filename,
    discipline_io_filename,
    scenario_filename,
)
from gemseo_gantry.writer import DiskWriter, DryRunWriter, Writer

_DISK = DiskWriter()


def lib_import_root(lib_dest: Path, import_root: Path) -> str:
    """Dotted module path of `lib_dest`, measured from `import_root`.

    `import_root` is the directory on `sys.path` from which the user's project is
    importable - e.g. the `src/` directory in a src-layout project, or the project
    root if that is what is on the path. It is NOT necessarily the repo/project root;
    it is specifically the path entry that makes the user's packages importable.

    The returned dotted name is what scaffold files use to import lib by an absolute,
    relocation-proof path. lib's own internal imports stay relative and never use it.

    Example:
        import_root = <repo>/src
        lib_dest    = <repo>/src/myproject/generated/lib
        returns     "myproject.generated.lib"

    Raises:
        ValueError: if `import_root` is not an existing directory, if `lib_dest` is not
            located under `import_root`, or if any path segment between them is not a
            valid Python identifier (and thus not importable).
    """
    import_root = import_root.resolve()
    lib_dest = lib_dest.resolve()

    if not import_root.is_dir():
        raise ValueError(
            f"import_root does not exist or is not a directory: {import_root}"
        )

    try:
        relative = lib_dest.relative_to(import_root)
    except ValueError:
        raise ValueError(
            f"lib_dest ({lib_dest}) is not located under import_root ({import_root}). lib must live somewhere inside the importable source root."
        ) from None

    parts = relative.parts
    bad = [p for p in parts if not p.isidentifier() or keyword.iskeyword(p)]
    if bad:
        from slugify import slugify

        suggestions = [slugify(p, separator="_") for p in bad]
        raise ValueError(
            f"Path segment(s) {bad!r} between import_root and lib_dest are not valid Python identifiers "
            f"and cannot form an importable dotted name. "
            f"Rename using only letters, digits, and underscores (e.g. {suggestions!r})."
        )

    return ".".join(parts)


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


def generate_design_space(
    problem: ProblemDefinition, output_dir: Path, writer: Writer = _DISK
) -> list[GeneratedArtifact]:
    """Generates the design_space.csv file with design variables.

    Args:
        problem: The parsed problem definition.
        output_dir: The directory where the generated CSV should be saved.
        writer: Where the file goes. Defaults to the disk.

    Returns:
        List of generated artifacts.
    """
    out = output_dir / "design_space.csv"
    # "\n" because the text-mode write translates it to the platform's newline.
    content = pd.DataFrame(problem.design_space).to_csv(
        index=False, lineterminator="\n"
    )
    writer.write(out, content)
    return [GeneratedArtifact(out, ArtifactKind.DESIGN_SPACE)]


def _grammar_type(data_type: DataType) -> str:
    """Pydantic field annotation enforcing dtype for a grammar field."""
    if data_type is DataType.INTEGER:
        return "NDArrayPydantic[np.int64]"
    return "NDArrayPydantic"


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
                "name": var_name,
                "default_values": var_map[var_name].default_values()
                if var_name in var_map
                else None,
                "description": _display_description(
                    var_map[var_name].description, var_map[var_name].unit
                )
                if var_name in var_map
                else None,
                "grammar_type": _grammar_type(var_map[var_name].data_type)
                if var_name in var_map
                else _grammar_type(DataType.FLOAT),
            }
            for var_name in sorted(discipline.inputs)
        ]
        output_fields = [
            {
                "name": var_name,
                "description": _display_description(
                    var_map[var_name].description, var_map[var_name].unit
                )
                if var_name in var_map
                else None,
                "grammar_type": _grammar_type(var_map[var_name].data_type)
                if var_name in var_map
                else _grammar_type(DataType.FLOAT),
            }
            for var_name in sorted(discipline.outputs)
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


def _io_field_type(data_type: DataType) -> str:
    """Per-field numpy annotation for IO dataclasses."""
    if data_type is DataType.INTEGER:
        return "np.integer"
    return "np.floating"


def _io_common_type(data_types: list[DataType]) -> str:
    """Shared numpy base type for a discipline's fields.

    `np.number` is not a supertype dtype-checkers accept for narrower fields
    (e.g. `np.integer`), so mixed-type disciplines fall back to `Any`.
    """
    unique = set(data_types)
    if len(unique) == 1:
        return _io_field_type(unique.pop())
    return "Any"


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
            {
                "name": name,
                "np_type": _io_field_type(var_map[name].data_type)
                if name in var_map
                else _io_field_type(DataType.FLOAT),
            }
            for name in discipline.inputs
        ]
        output_fields = [
            {
                "name": name,
                "np_type": _io_field_type(var_map[name].data_type)
                if name in var_map
                else _io_field_type(DataType.FLOAT),
            }
            for name in discipline.outputs
        ]
        inputs_dict_type = _io_common_type(
            [
                var_map[name].data_type if name in var_map else DataType.FLOAT
                for name in discipline.inputs
            ]
        )
        outputs_dict_type = _io_common_type(
            [
                var_map[name].data_type if name in var_map else DataType.FLOAT
                for name in discipline.outputs
            ]
        )

        content = template.render(
            discipline_name=discipline.name,
            input_fields=input_fields,
            output_fields=output_fields,
            inputs_dict_type=inputs_dict_type,
            outputs_dict_type=outputs_dict_type,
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
        context = {
            "scenario_name": scenario.name,
            "constructor": constructor_name(scenario.module),
            "scenario_type": scenario.formulation_type,
            "maximize_objective": scenario.objective.maximize,
            "design_variables": sorted(scenario.design_variables),
            "objective": scenario.objective.variable,
            "plain_disciplines": sorted(problem.plain_discipline_names_of(scenario)),
            "sub_scenarios": sorted(problem.sub_scenario_names_of(scenario)),
            "constraints": [
                {
                    "var": constraint.variable,
                    "type": constraint.constraint_type,
                    "value": constraint.value,
                    "positive": constraint.positive,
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
    is_import_root: bool = False,
    dry_run: bool = False,
) -> list[GeneratedArtifact]:
    """Regenerates the lib package from the problem definition. Destructive and idempotent.

    Creates output_dir/ and (when not the import root) output_dir/__init__.py, then
    wipes and rebuilds output_dir/<lib_name>/. Never touches scaffold/ or any other directory.

    Generated layout (nested, default)::

        output_dir/
            __init__.py
            <lib_name>/
                __init__.py
                ...

    Generated layout (flat, ``is_import_root=True``)::

        output_dir/
            <lib_name>/
                __init__.py
                ...

    Args:
        problem: The parsed problem definition.
        output_dir: The root directory for generated lib files.
        lib_name: Name of the generated lib package directory. Defaults to ``"lib"``.
        is_import_root: When True, skip writing ``output_dir/__init__.py``. Use this
            when ``output_dir`` is directly on ``sys.path`` (flat layout); writing an
            ``__init__.py`` there would make the import root look like a package and
            break type-checker path resolution.
        dry_run: When True, render every file and return the same artifacts, but
            leave the disk untouched.

    Returns:
        List of generated artifacts under ``output_dir/lib_name/``, all with
        ``status=WRITTEN``. The outer ``output_dir/__init__.py`` is written as a
        packaging side effect but intentionally not included in the returned list.
    """
    writer: Writer = DryRunWriter() if dry_run else _DISK
    output_dir = Path(output_dir)
    writer.make_dir(output_dir)
    outer_init = output_dir / "__init__.py"
    if not is_import_root and not outer_init.exists():
        # packaging side effect; intentionally not reported as an artifact
        writer.write(outer_init, "")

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
