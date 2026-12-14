"""Generate the scaffold: the user-owned files that import lib.

Scaffold files are written once and then left alone. Each one is created in
exclusive mode, so scaffolding never overwrites or deletes a file, and a file
that already exists is reported as skipped.
"""

import sys
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.machinery import PathFinder
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus, GeneratedArtifact
from gemseo_gantry.generator.import_paths import dotted_name, find_import_root
from gemseo_gantry.generator.lib_generator import _format_code, first_party_roots
from gemseo_gantry.model.data_model import (
    DataType,
    FormulationType,
    ProblemDefinition,
    Scenario,
    Variable,
)
from gemseo_gantry.naming import (
    constructor_name,
    discipline_base_filename,
    discipline_filename,
    discipline_io_filename,
    executor_filename,
    lib_modules,
    postprocess_filename,
    results_filename,
    scenario_filename,
)
from gemseo_gantry.writer import DiskWriter, DryRunWriter, Writer

_DISK = DiskWriter()


# Settings classes of the formulations, all importable from `gemseo.formulation`.
_FORMULATION_SETTINGS: dict[FormulationType, str] = {
    FormulationType.MDF: "MDF_Settings",
    FormulationType.BILEVEL: "BiLevel_Settings",
    FormulationType.BILEVEL_BCD: "BiLevelBCD_Settings",
}


def _objective_dimension(problem: ProblemDefinition, scenario: Scenario) -> int:
    """Return the number of components of a scenario's (vector) objective.

    GEMSEO stacks every objective into one vector, so this is the sum of their
    dimensions. More than one component needs a multi-objective algorithm.
    """
    dimensions = {v.name: v.dimension for v in problem.variables}
    return sum(dimensions[o.variable] for o in scenario.objectives)


class ScaffoldPathConflictError(ValueError):
    """Raised when two scaffold files, or a scaffold file and lib, share a path."""


def required_lib_modules(problem: ProblemDefinition) -> list[str]:
    """List the lib modules that the scaffold files import.

    Args:
        problem: The parsed problem definition.

    Returns:
        Module filenames relative to the lib directory, deduplicated, in order of
        first use. The post-processing script imports nothing from lib, so it
        contributes none.
    """
    names: list[str] = []
    for discipline in problem.disciplines:
        names.append(discipline_base_filename(discipline.module))
        names.append(discipline_io_filename(discipline.module))
    for root in problem.root_scenarios:
        names.extend(
            scenario_filename(scenario.module)
            for scenario in problem.construction_order(root)
        )
    return list(dict.fromkeys(names))


def _check_lib_built(problem: ProblemDefinition, lib_dir: Path) -> None:
    """Raise ``FileNotFoundError`` unless ``lib_dir`` has every required module."""
    required = required_lib_modules(problem)
    missing = sorted(name for name in required if not (lib_dir / name).is_file())
    if not missing:
        return
    if not lib_dir.is_dir():
        raise FileNotFoundError(f"No generated lib found at {lib_dir}/.")
    raise FileNotFoundError(
        f"The lib at {lib_dir}/ is missing {', '.join(missing)}; it is out of date "
        "or was built from a different problem definition."
    )


def _check_paths_distinct(
    problem: ProblemDefinition,
    disciplines_into: Path,
    scripts_dir: Path,
    lib_dir: Path,
    import_root: Path,
) -> None:
    """Raise unless every scaffold file gets a path and a module name of its own.

    Output directories can coincide (``--disciplines-into`` and
    the TOML's directory, or either and the lib directory), so a discipline
    ``ExecuteRoot`` could take the path of scenario ``Root``'s executor. Since an
    existing file is skipped rather than overwritten, the clash would go unseen.

    Raises:
        ScaffoldPathConflictError: If two files share a path, a file would land on
            one of lib's own files, or a file would hide another module. Checked
            before anything is written.
    """
    planned: list[tuple[Path, str]] = [
        (disciplines_into / discipline_filename(d.module), f"discipline {d.name!r}")
        for d in problem.disciplines
    ]
    planned += [
        (scripts_dir / executor_filename(s.module), f"executor of {s.name!r}")
        for s in problem.root_scenarios
    ]
    planned += [
        (
            scripts_dir / postprocess_filename(s.module),
            f"post-processing script of {s.name!r}",
        )
        for s in problem.root_scenarios
    ]
    modules = lib_modules(
        [(d.name, d.module) for d in problem.disciplines],
        [(s.name, s.module) for s in problem.scenarios],
    )
    lib_files = {(lib_dir / f"{module}.py").resolve() for module, _ in modules}
    owners: dict[Path, str] = {}
    for path, owner in planned:
        resolved = path.resolve()
        if resolved in lib_files:
            raise ScaffoldPathConflictError(
                f"The {owner} would be written to {path}, which is a file of the "
                "generated lib. Scaffold into a directory other than lib's."
            )
        if resolved in owners:
            raise ScaffoldPathConflictError(
                f"The {owners[resolved]} and the {owner} would both be written to "
                f"{path}. Rename one, or point --disciplines-into elsewhere."
            )
        owners[resolved] = owner
    _check_no_shadowing(planned, lib_dir, {import_root, scripts_dir})


def _check_no_shadowing(
    planned: list[tuple[Path, str]], lib_dir: Path, top_level_dirs: set[Path]
) -> None:
    """Raise if a scaffold file would hide a module of the same name.

    A file in the import root, or next to the executor (the script's directory
    is first on ``sys.path``), is a top-level module. Named like the lib package
    beside it, a standard-library module or an installed package, it would be
    imported in their place, e.g. a discipline ``Pathlib`` or ``Numpy``.
    """
    top_level = {d.resolve() for d in top_level_dirs}
    other_paths = [p for p in sys.path if p and Path(p).resolve() not in top_level]
    for path, owner in planned:
        if path.parent.resolve() not in top_level:
            continue
        module = path.stem
        if lib_dir.parent.resolve() == path.parent.resolve() and module == lib_dir.name:
            hidden = f"the generated lib package {lib_dir}"
        elif module in sys.stdlib_module_names:
            hidden = f"the standard-library module {module}"
        elif PathFinder.find_spec(module, other_paths) is not None:
            hidden = f"the installed module {module}"
        else:
            continue
        raise ScaffoldPathConflictError(
            f"The {owner} would be written to {path}, where it would hide {hidden}. "
            "Rename it, or scaffold it into a package directory."
        )


def _template_variable(name: str, var_map: Mapping[str, Variable]) -> dict[str, Any]:
    """Describe a variable for the discipline template.

    A name missing from the problem's variable table is a real scalar. A
    categorical variable has no derivative, so the Jacobian stub leaves it out,
    and its placeholder value is its first category.
    """
    var = var_map.get(name)
    dimension = var.dimension if var is not None else 1
    categorical = var is not None and var.data_type is DataType.CATEGORICAL
    placeholder = (
        repr((var.categories or [""])[0])
        if var is not None and categorical
        else f"np.zeros({dimension})"
    )
    return {
        "name": name,
        "dimension": dimension,
        "differentiable": not categorical,
        "placeholder": placeholder,
    }


def generate_disciplines(
    problem: ProblemDefinition,
    target_dir: Path,
    lib_dir: Path,
    writer: Writer = _DISK,
) -> list[GeneratedArtifact]:
    """Write-once discipline scaffold into target_dir.

    For each discipline in `problem`, writes ``<discipline_name>.py`` into
    `target_dir`. Skips files that already exist. `target_dir` is created
    if absent.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write scaffold files into. Created if absent.
        lib_dir: Path to the generated lib/ directory. Imports of it are measured
            from its import root (see :func:`find_import_root`).
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``DISCIPLINE_SCAFFOLD`` and status ``WRITTEN`` or ``SKIPPED`` per file.

    Raises:
        ImportPathError: If lib can't be imported from its import root.
    """
    lib_package = dotted_name(lib_dir, find_import_root(lib_dir))
    target_dir = Path(target_dir)
    writer.make_dir(target_dir)

    var_map = {var.name: var for var in problem.variables}

    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("discipline_scaffold.jinja")

    out: list[GeneratedArtifact] = []

    for discipline in problem.disciplines:
        file_path = target_dir / discipline_filename(discipline.module)
        # Skip rendering what can't be written; `writer.write_new` is what guarantees
        # that an existing file is left alone.
        if file_path.exists():
            out.append(
                GeneratedArtifact(
                    file_path, ArtifactKind.DISCIPLINE_SCAFFOLD, ArtifactStatus.SKIPPED
                )
            )
            continue

        content = template.render(
            discipline_name=discipline.name,
            discipline_module=discipline.module,
            inputs=[
                _template_variable(name, var_map) for name in sorted(discipline.inputs)
            ],
            outputs=[
                _template_variable(name, var_map) for name in sorted(discipline.outputs)
            ],
            lib_package=lib_package,
        )
        content = _format_code(content, first_party_roots(lib_package))
        out.append(
            GeneratedArtifact(
                file_path,
                ArtifactKind.DISCIPLINE_SCAFFOLD,
                writer.write_new(file_path, content),
            )
        )

    return out


@dataclass(frozen=True)
class _Algorithm:
    """A placeholder driver for one scenario of the executor scaffold."""

    settings_cls: str
    """The GEMSEO settings class, which ships with core GEMSEO."""
    is_doe: bool
    """Whether it's a design of experiments, which needs no gradients."""
    sub_optim: "_Algorithm | None" = None
    """The single-objective algorithm a multi-objective one runs, if any."""
    n_sub_optim: int = 0
    """How many sub-optimizations the multi-objective algorithm runs."""

    @property
    def call(self) -> str:
        """The settings constructor call, as source."""
        if self.sub_optim is not None:
            # The trailing comma keeps one argument per line once formatted.
            return (
                f"{self.settings_cls}(n_sub_optim={self.n_sub_optim}, "
                f"sub_optim_algo_settings={self.sub_optim.call},)"
            )
        option = "n_samples" if self.is_doe else "max_iter"
        return f"{self.settings_cls}({option}=3)"

    @property
    def all(self) -> list["_Algorithm"]:
        """This algorithm and the one it runs, for the imports."""
        return [self] if self.sub_optim is None else [self, *self.sub_optim.all]


def _placeholder_algorithm(
    problem: ProblemDefinition, scenario: Scenario, *, is_root: bool
) -> _Algorithm:
    """Pick a driver that can run the scenario's design space and objectives.

    No GEMSEO optimizer handles a categorical design variable, so a scenario
    with one gets a design of experiments, which samples any number of
    objectives. Otherwise a root scenario nesting sub-scenarios gets a
    gradient-free optimizer, since the bilevel formulations give it no
    gradients, and the others get SLSQP. A root scenario whose objectives have
    more than one component runs that optimizer inside MNBI, which traces the
    Pareto front with one single-objective sub-optimization per point and
    needs more of them than the objective has components.
    """
    var_map = {var.name: var for var in problem.variables}
    if any(
        var_map[name].data_type is DataType.CATEGORICAL
        for name in scenario.design_variables
        if name in var_map
    ):
        return _Algorithm("LHS_Settings", is_doe=True)
    if is_root and problem.sub_scenario_names_of(scenario):
        single = _Algorithm("COBYQA_Settings", is_doe=False)
    else:
        single = _Algorithm("SLSQP_Settings", is_doe=False)
    dimension = _objective_dimension(problem, scenario)
    if is_root and dimension > 1:
        return _Algorithm(
            "MNBI_Settings", is_doe=False, sub_optim=single, n_sub_optim=dimension + 1
        )
    return single


def generate_scenario_executor(
    problem: ProblemDefinition,
    target_dir: Path,
    lib_dir: Path,
    disciplines_dir: Path,
    writer: Writer = _DISK,
) -> list[GeneratedArtifact]:
    """Write-once scenario executor into target_dir.

    For the problem's scenario(s), writes ``execute_<scenario_name>.py`` into
    ``target_dir``. Skips files that already exist. ``target_dir`` is
    created if absent. No ``__init__.py`` is written: whether it's a package is
    the user's call.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write executor file(s) into. Created if absent.
        lib_dir: Path to the generated lib/ directory. Imports of it, and of
            the disciplines, are measured from its import root (see
            :func:`find_import_root`).
        disciplines_dir: Path to the discipline stubs directory.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``EXECUTOR`` and status ``WRITTEN`` or ``SKIPPED`` per scenario file.

    Raises:
        ImportPathError: If lib or the disciplines can't be imported from lib's
            import root.
    """
    import_root = find_import_root(lib_dir)
    lib_package = dotted_name(lib_dir, import_root)
    discipline_package = dotted_name(disciplines_dir, import_root)
    target_dir = Path(target_dir)
    writer.make_dir(target_dir)

    out: list[GeneratedArtifact] = []

    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("execute_scaffold.jinja")
    disciplines_by_name = {d.name: d for d in problem.disciplines}
    scenarios_by_name = {s.name: s for s in problem.scenarios}

    for root in problem.root_scenarios:
        file_path = target_dir / executor_filename(root.module)
        if file_path.exists():
            out.append(
                GeneratedArtifact(
                    file_path, ArtifactKind.EXECUTOR, ArtifactStatus.SKIPPED
                )
            )
            continue

        # Build the template context for this root's executor. Walk the
        # scenarios in construction order (sub-scenarios before parents) and,
        # for each, collect: its per-scenario render block (`scenarios_ctx`),
        # the union of plain discipline names across all scenarios (for the
        # import block, deduplicated but order-preserving), and the set of
        # formulation-settings classes to import (`formulation_imports`).
        ordered = problem.construction_order(root)
        scenarios_ctx = []
        plain_disc_names: list[str] = []
        formulation_imports: list[str] = []
        for scenario in ordered:
            formulation = problem.resolve_formulation(scenario)
            cls = _FORMULATION_SETTINGS[formulation]
            if cls not in formulation_imports:
                formulation_imports.append(cls)
            plain = sorted(problem.plain_discipline_names_of(scenario))
            for name in plain:
                if name not in plain_disc_names:
                    plain_disc_names.append(name)
            scenarios_ctx.append(
                {
                    "name": scenario.name,
                    "module": scenario.module,
                    "constructor": constructor_name(scenario.module),
                    "var": scenario.module,
                    "is_root": scenario.name == root.name,
                    "plain_disciplines": plain,
                    "sub_scenarios": [
                        {"field": sub, "var": scenarios_by_name[sub].module}
                        for sub in sorted(problem.sub_scenario_names_of(scenario))
                    ],
                    "settings_cls": cls,
                    "algorithm": _placeholder_algorithm(
                        problem, scenario, is_root=scenario.name == root.name
                    ),
                }
            )
        algorithms = {a for ctx in scenarios_ctx for a in ctx["algorithm"].all}

        content = template.render(
            root_var=root.module,
            root_has_sub_scenarios=bool(problem.sub_scenario_names_of(root)),
            root_is_doe=scenarios_ctx[-1]["algorithm"].is_doe,
            scenarios=scenarios_ctx,
            disciplines=[
                {"name": d, "module": disciplines_by_name[d].module}
                for d in sorted(plain_disc_names)
            ],
            results_filename=results_filename(root.module),
            lib_package=lib_package,
            discipline_package=discipline_package,
            formulation_imports=formulation_imports,
            optimization_imports=sorted(
                a.settings_cls for a in algorithms if not a.is_doe
            ),
            doe_imports=sorted(a.settings_cls for a in algorithms if a.is_doe),
        )
        first_party = first_party_roots(lib_package) | first_party_roots(
            discipline_package,
            (disciplines_by_name[d].module for d in plain_disc_names),
        )
        content = _format_code(content, first_party)
        out.append(
            GeneratedArtifact(
                file_path, ArtifactKind.EXECUTOR, writer.write_new(file_path, content)
            )
        )

    return out


def generate_postprocess_script(
    problem: ProblemDefinition,
    target_dir: Path,
    writer: Writer = _DISK,
) -> list[GeneratedArtifact]:
    """Write-once scenario post-processing script into target_dir.

    For each root scenario in `problem`, writes ``postprocess_<scenario>.py`` into
    ``target_dir``. Skips files that already exist. ``target_dir`` is
    created if absent.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write the script(s) into. Created if absent.
        writer: Where the files go. Defaults to the disk.

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``POSTPROCESSOR`` and status ``WRITTEN`` or ``SKIPPED`` per file.
    """
    target_dir = Path(target_dir)
    writer.make_dir(target_dir)

    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("postprocess_scenario.jinja")

    out: list[GeneratedArtifact] = []

    for scenario in problem.root_scenarios:
        file_path = target_dir / postprocess_filename(scenario.module)
        if file_path.exists():
            out.append(
                GeneratedArtifact(
                    file_path, ArtifactKind.POSTPROCESSOR, ArtifactStatus.SKIPPED
                )
            )
            continue

        # GEMSEO's history plots need numeric design variables, so a sampled
        # categorical design space gets a scatter plot matrix instead. It plots
        # only the design variables by default and can't plot a label, so it's
        # given the numeric design variables and the objectives.
        is_doe = _placeholder_algorithm(problem, scenario, is_root=True).is_doe
        plotted: list[str] | None = None
        if is_doe:
            var_map = {var.name: var for var in problem.variables}
            plotted = [
                name
                for name in scenario.design_variables
                if var_map[name].data_type is not DataType.CATEGORICAL
            ] + [objective.variable for objective in scenario.objectives]
        content = template.render(
            scenario_module=scenario.module,
            results_filename=results_filename(scenario.module),
            post_settings="ScatterPlotMatrix_Settings"
            if is_doe
            else "OptHistoryView_Settings",
            plotted=plotted,
        )
        content = _format_code(content)
        out.append(
            GeneratedArtifact(
                file_path,
                ArtifactKind.POSTPROCESSOR,
                writer.write_new(file_path, content),
            )
        )

    return out


def generate_scaffold(
    problem: ProblemDefinition,
    *,
    disciplines_into: Path,
    lib_dir: Path,
    scripts_dir: Path | None = None,
    dry_run: bool = False,
) -> list[GeneratedArtifact]:
    """Generate discipline stubs, scenario executors and post-processing scripts.

    Args:
        problem: Parsed problem definition.
        disciplines_into: Directory for discipline stub files. Created if absent.
        lib_dir: Path to the generated lib/ directory (output of :func:`generate_lib`).
        scripts_dir: Directory for the executor and post-processing scripts.
            Defaults to ``disciplines_into.parent`` when ``None``.
        dry_run: When True, run every check and return the same artifacts, with
            the same written or skipped status, but leave the disk untouched.

    Returns:
        Flat list of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` in order:
        disciplines, executor, post-processing script.

    Raises:
        FileNotFoundError: If ``lib_dir`` lacks a module the scaffold files
            import. Checked before anything is written.
        ScaffoldPathConflictError: If two files would share a path, a file would
            land on one of lib's, or a file would hide another module. Checked
            before anything is written.
        ImportPathError: If lib or the disciplines can't be imported from lib's
            import root. Checked before anything is written.
    """
    lib_dir = Path(lib_dir)
    _check_lib_built(problem, lib_dir)
    resolved_scripts_dir = (
        scripts_dir if scripts_dir is not None else disciplines_into.parent
    )
    import_root = find_import_root(lib_dir)
    dotted_name(lib_dir, import_root)
    dotted_name(disciplines_into, import_root)
    _check_paths_distinct(
        problem,
        Path(disciplines_into),
        Path(resolved_scripts_dir),
        lib_dir,
        import_root,
    )

    writer: Writer = DryRunWriter() if dry_run else _DISK
    return [
        *generate_disciplines(problem, disciplines_into, lib_dir, writer=writer),
        *generate_scenario_executor(
            problem,
            resolved_scripts_dir,
            lib_dir,
            disciplines_into,
            writer=writer,
        ),
        *generate_postprocess_script(problem, resolved_scripts_dir, writer=writer),
    ]
