"""Generate the scaffold: the user-owned files that import lib.

Scaffold files are written once and then left alone. Each one is created in
exclusive mode, so scaffolding never overwrites or deletes a file, and a file
that already exists is reported as skipped.
"""

import sys
from importlib.machinery import PathFinder
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus, GeneratedArtifact
from gemseo_gantry.generator.lib_generator import (
    _format_code,
    first_party_roots,
    lib_import_root,
)
from gemseo_gantry.model.data_model import FormulationType, ProblemDefinition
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


def _write_new(path: Path, content: str) -> bool:
    """Write a file only if it doesn't exist yet.

    Opening in exclusive mode makes the check and the write one step, so an
    existing file is never truncated.

    Args:
        path: The file to create.
        content: The text to write.

    Returns:
        Whether the file was written. ``False`` means it already existed and was
        left untouched.
    """
    try:
        with path.open("x", encoding="utf-8") as f:
            f.write(content)
    except FileExistsError:
        return False
    return True


def _status(path: Path, content: str) -> ArtifactStatus:
    """Write a new file and report whether it was written or skipped."""
    return (
        ArtifactStatus.WRITTEN if _write_new(path, content) else ArtifactStatus.SKIPPED
    )


# Settings classes of the formulations, all importable from `gemseo.formulation`.
_FORMULATION_SETTINGS: dict[FormulationType, str] = {
    FormulationType.MDF: "MDF_Settings",
    FormulationType.BILEVEL: "BiLevel_Settings",
    FormulationType.BILEVEL_BCD: "BiLevelBCD_Settings",
}


ALL_ARTIFACTS: frozenset[str] = frozenset({"disciplines", "executor", "postprocess"})


class ScaffoldPathConflictError(ValueError):
    """Raised when two scaffold files, or a scaffold file and lib, share a path."""


def required_lib_modules(
    problem: ProblemDefinition, artifacts: frozenset[str]
) -> list[str]:
    """List the lib modules that the requested seeds import.

    Args:
        problem: The parsed problem definition.
        artifacts: Which artifacts will be generated (see :data:`ALL_ARTIFACTS`).

    Returns:
        Module filenames relative to the lib directory, deduplicated, in order of
        first use. The post-processing script imports nothing from lib, so it
        contributes none.
    """
    names: list[str] = []
    if "disciplines" in artifacts:
        for discipline in problem.disciplines:
            names.append(discipline_base_filename(discipline.module))
            names.append(discipline_io_filename(discipline.module))
    if "executor" in artifacts:
        for root in problem.root_scenarios:
            names.extend(
                scenario_filename(scenario.module)
                for scenario in problem.construction_order(root)
            )
    return list(dict.fromkeys(names))


def _check_lib_built(
    problem: ProblemDefinition, lib_dir: Path, artifacts: frozenset[str]
) -> None:
    """Raise ``FileNotFoundError`` unless ``lib_dir`` has every required module."""
    required = required_lib_modules(problem, artifacts)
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
    artifacts: frozenset[str],
    disciplines_into: Path,
    scripts_dir: Path,
    lib_dir: Path,
    import_root: Path,
) -> None:
    """Raise unless every scaffold file gets a path and a module name of its own.

    Output directories can coincide (``--disciplines-into`` and the TOML's
    directory, or either and the lib directory), so a discipline
    ``ExecuteRoot`` could take the path of scenario ``Root``'s executor. Since an
    existing file is skipped rather than overwritten, the clash would go unseen.

    Raises:
        ScaffoldPathConflictError: If two files share a path, a file would land on
            one of lib's own files, or a file would hide another module. Checked
            before anything is written.
    """
    planned: list[tuple[Path, str]] = []
    if "disciplines" in artifacts:
        planned += [
            (disciplines_into / discipline_filename(d.module), f"discipline {d.name!r}")
            for d in problem.disciplines
        ]
    if "executor" in artifacts:
        planned += [
            (scripts_dir / executor_filename(s.module), f"executor of {s.name!r}")
            for s in problem.root_scenarios
        ]
    if "postprocess" in artifacts:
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
                f"{path}. Rename one, or scaffold them into different directories."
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


def generate_disciplines(
    problem: ProblemDefinition,
    target_dir: Path,
    lib_dir: Path,
    import_root: Path,
    runnable: bool = False,
) -> list[GeneratedArtifact]:
    """Write-once discipline scaffold into target_dir.

    For each discipline in `problem`, writes ``<discipline_name>.py`` into
    `target_dir`. Skips files that already exist. `target_dir` is created
    if absent.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write scaffold files into. Created if absent.
        lib_dir: Path to the generated lib/ directory.
        import_root: sys.path root for absolute imports (e.g. src/).
        runnable: When True, _run returns placeholder outputs instead of raising
            NotImplementedError. Default False.

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``DISCIPLINE_SCAFFOLD`` and status ``WRITTEN`` or ``SKIPPED`` per file.
    """
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    lib_package = lib_import_root(Path(lib_dir), Path(import_root))
    var_map = {var.name: var for var in problem.variables}

    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))
    template = env.get_template("discipline_scaffold.jinja")

    out: list[GeneratedArtifact] = []

    for discipline in problem.disciplines:
        file_path = target_dir / discipline_filename(discipline.module)
        # Skip rendering what can't be written; `_write_new` is what guarantees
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
            inputs=sorted(discipline.inputs),
            outputs=[
                {
                    "name": name,
                    "dimension": var_map[name].dimension if name in var_map else 1,
                }
                for name in sorted(discipline.outputs)
            ],
            lib_package=lib_package,
            runnable=runnable,
        )
        content = _format_code(content, first_party_roots(lib_package))
        out.append(
            GeneratedArtifact(
                file_path, ArtifactKind.DISCIPLINE_SCAFFOLD, _status(file_path, content)
            )
        )

    return out


def generate_scenario_executor(
    problem: ProblemDefinition,
    target_dir: Path,
    lib_dir: Path,
    disciplines_dir: Path,
    import_root: Path,
) -> list[GeneratedArtifact]:
    """Write-once scenario executor into target_dir.

    For the problem's scenario(s), writes ``execute_<scenario_name>.py`` into
    ``target_dir``. Skips files that already exist. ``target_dir`` is
    created (along with an ``__init__.py``) if absent.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write executor file(s) into. Created if absent.
        lib_dir: Path to the generated lib/ directory.
        disciplines_dir: Path to the discipline stubs directory.
        import_root: sys.path root for absolute imports (e.g. src/).

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``EXECUTOR`` per scenario file (and ``PACKAGE_INIT`` when ``__init__.py`` is
        newly created), each with status ``WRITTEN`` or ``SKIPPED``.
    """
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    out: list[GeneratedArtifact] = []

    init_file = target_dir / "__init__.py"
    if _write_new(init_file, ""):
        out.append(
            GeneratedArtifact(
                init_file, ArtifactKind.PACKAGE_INIT, ArtifactStatus.WRITTEN
            )
        )

    lib_package = lib_import_root(Path(lib_dir), Path(import_root))
    discipline_package = lib_import_root(Path(disciplines_dir), Path(import_root))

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
                }
            )

        content = template.render(
            root_var=root.module,
            root_is_doe=root.formulation_type == "DOE",
            root_has_sub_scenarios=bool(problem.sub_scenario_names_of(root)),
            scenarios=scenarios_ctx,
            disciplines=[
                {"name": d, "module": disciplines_by_name[d].module}
                for d in sorted(plain_disc_names)
            ],
            results_filename=results_filename(root.module),
            lib_package=lib_package,
            discipline_package=discipline_package,
            formulation_imports=formulation_imports,
        )
        first_party = first_party_roots(lib_package) | first_party_roots(
            discipline_package,
            (disciplines_by_name[d].module for d in plain_disc_names),
        )
        content = _format_code(content, first_party)
        out.append(
            GeneratedArtifact(
                file_path, ArtifactKind.EXECUTOR, _status(file_path, content)
            )
        )

    return out


def generate_postprocess_script(
    problem: ProblemDefinition,
    target_dir: Path,
) -> list[GeneratedArtifact]:
    """Write-once scenario post-processing script into target_dir.

    For each root scenario in `problem`, writes ``postprocess_<scenario>.py`` into
    ``target_dir``. Skips files that already exist. ``target_dir`` is
    created if absent.

    Args:
        problem: The parsed problem definition.
        target_dir: Directory to write the script(s) into. Created if absent.

    Returns:
        List of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` with kind
        ``POSTPROCESSOR`` and status ``WRITTEN`` or ``SKIPPED`` per file.
    """
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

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

        content = template.render(
            scenario_module=scenario.module,
            results_filename=results_filename(scenario.module),
        )
        content = _format_code(content)
        out.append(
            GeneratedArtifact(
                file_path, ArtifactKind.POSTPROCESSOR, _status(file_path, content)
            )
        )

    return out


def generate_scaffold(
    problem: ProblemDefinition,
    *,
    disciplines_into: Path,
    lib_dir: Path,
    scripts_dir: Path | None = None,
    import_root: Path | None = None,
    artifacts: frozenset[str] = ALL_ARTIFACTS,
    runnable: bool = False,
) -> list[GeneratedArtifact]:
    """Generate discipline stubs, scenario executors and post-processing scripts.

    Args:
        problem: Parsed problem definition.
        disciplines_into: Directory for discipline stub files. Created if absent.
        lib_dir: Path to the generated lib/ directory (output of :func:`generate_lib`).
        scripts_dir: Directory for the executor and post-processing scripts.
            Defaults to ``disciplines_into.parent`` when ``None``.
        import_root: sys.path root for absolute import-path computation. Defaults to
            ``Path.cwd()`` when ``None``.
        artifacts: Which artifacts to generate. Defaults to all three:
            ``frozenset({"disciplines", "executor", "postprocess"})``.
        runnable: When True, discipline stubs return placeholder outputs instead of
            raising ``NotImplementedError``. Default False.

    Returns:
        Flat list of :class:`~gemseo_gantry.artifacts.GeneratedArtifact` in order:
        disciplines, executor (including ``PACKAGE_INIT`` when newly created),
        post-processing script.

    Raises:
        FileNotFoundError: If ``lib_dir`` lacks a module the requested seeds
            import. Checked before anything is written.
        ScaffoldPathConflictError: If two files would share a path, a file would
            land on one of lib's, or a file would hide another module. Checked
            before anything is written.
    """
    lib_dir = Path(lib_dir)
    _check_lib_built(problem, lib_dir, artifacts)
    resolved_scripts_dir = (
        scripts_dir if scripts_dir is not None else disciplines_into.parent
    )
    resolved_import_root = import_root if import_root is not None else Path.cwd()
    _check_paths_distinct(
        problem,
        artifacts,
        Path(disciplines_into),
        Path(resolved_scripts_dir),
        lib_dir,
        Path(resolved_import_root),
    )

    out: list[GeneratedArtifact] = []

    if "disciplines" in artifacts:
        out += generate_disciplines(
            problem,
            disciplines_into,
            lib_dir,
            resolved_import_root,
            runnable=runnable,
        )
    if "executor" in artifacts:
        out += generate_scenario_executor(
            problem,
            resolved_scripts_dir,
            lib_dir,
            disciplines_into,
            resolved_import_root,
        )
    if "postprocess" in artifacts:
        out += generate_postprocess_script(
            problem,
            resolved_scripts_dir,
        )

    return out
