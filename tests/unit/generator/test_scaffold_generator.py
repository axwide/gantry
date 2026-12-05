from pathlib import Path

import pytest

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus

_TOML_PATH = Path(__file__).parent.parent.parent / "fixtures" / "sellar.toml"


def _discipline_modules():
    from gemseo_gantry.parser.toml_parser import parse_toml

    return [d.module for d in parse_toml(_TOML_PATH).disciplines]


DISCIPLINE_MODULES = _discipline_modules()


@pytest.fixture(scope="module")
def lib_setup(problem_def, tmp_path_factory):
    """Generate lib/ once; return (lib_dir, import_root) for use by scaffold fixtures."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    root = tmp_path_factory.mktemp("scaffold_gen_root")
    gen_dir = root / "generated"
    generate_lib(problem_def, gen_dir)
    # The user's own package, so lib imports as `generated.lib`.
    (gen_dir / "__init__.py").touch()
    return gen_dir / "lib", root


@pytest.fixture(scope="module")
def scaffold_dir(problem_def, lib_setup, tmp_path_factory):
    """Generate scaffold files once for the module."""
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir, _ = lib_setup
    out = tmp_path_factory.mktemp("scaffold_default")
    generate_disciplines(problem_def, out, lib_dir)
    return out


def test_generate_disciplines_complete(problem_def, scaffold_dir):
    """generate_disciplines() emits one <module>.py per discipline."""
    generated = {f.stem for f in scaffold_dir.glob("*.py")}
    assert generated == {d.module for d in problem_def.disciplines}


@pytest.mark.parametrize("module", DISCIPLINE_MODULES)
def test_generate_disciplines(scaffold_dir, snapshot, module):
    content = (scaffold_dir / f"{module}.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_disciplines_vector_output_uses_np_zeros(tmp_path):
    """generate_disciplines() sizes scaffold placeholders to each output's dimension."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(name="x", data_type="float", dimension=1),
            Variable(name="y", data_type="float", dimension=4),
        ],
        disciplines=[
            Discipline(name="Disc", module="disc", inputs=["x"], outputs=["y"])
        ],
    )

    import_root = tmp_path / "root"
    import_root.mkdir()
    gen_dir = import_root / "generated"
    generate_lib(problem, gen_dir)
    lib_dir = gen_dir / "lib"

    target_dir = import_root / "disciplines"
    generate_disciplines(problem, target_dir, lib_dir)

    content = (target_dir / "disc.py").read_text(encoding="utf-8")
    assert "np.zeros(4)" in content
    assert "np.array([0.0])" not in content


def test_generate_disciplines_import_order_ignores_cwd(
    problem_def, lib_setup, tmp_path, monkeypatch
):
    """Scaffold imports sort the same whether or not lib is findable from the cwd.

    The lib import always goes in its own first-party block after the third-party
    one, which is where ruff's isort puts it in a standalone user project.
    """
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir, import_root = lib_setup
    contents = []
    for cwd in (import_root, tmp_path):
        monkeypatch.chdir(cwd)
        out = tmp_path / f"out_{len(contents)}"
        generate_disciplines(problem_def, out, lib_dir)
        contents.append(sorted(p.read_text(encoding="utf-8") for p in out.iterdir()))

    assert contents[0] == contents[1]
    assert "StrKeyMapping\n\nfrom generated.lib." in contents[0][0]


# -- generate_scenario_executor ------------------------------------------------


@pytest.fixture(scope="module")
def executor_setup(problem_def, lib_setup, tmp_path_factory):
    """Generate scenario executor once for snapshot tests."""
    from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor

    lib_dir, import_root = lib_setup
    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir(exist_ok=True)
    out = tmp_path_factory.mktemp("executor_out")
    generate_scenario_executor(problem_def, out, lib_dir, disciplines_dir)
    return out


def test_generate_scenario_executor_snapshot(problem_def, executor_setup, snapshot):
    """Rendered executor content matches snapshot."""
    for scenario in problem_def.scenarios:
        content = (executor_setup / f"execute_{scenario.module}.py").read_text(
            encoding="utf-8"
        )
        assert content == snapshot


def test_generate_scenario_executor_write_once(problem_def, lib_setup, tmp_path):
    """Second call with same target_dir skips the file; content is unchanged."""
    from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor

    lib_dir, import_root = lib_setup
    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir(exist_ok=True)

    arts1 = generate_scenario_executor(problem_def, tmp_path, lib_dir, disciplines_dir)
    written1 = {
        a.path.stem.removeprefix("execute_")
        for a in arts1
        if a.kind is ArtifactKind.EXECUTOR and a.status is ArtifactStatus.WRITTEN
    }
    skipped1 = [
        a
        for a in arts1
        if a.kind is ArtifactKind.EXECUTOR and a.status is ArtifactStatus.SKIPPED
    ]
    assert written1 == {s.module for s in problem_def.scenarios}
    assert skipped1 == []

    first_contents = {
        s.name: (tmp_path / f"execute_{s.module}.py").read_bytes()
        for s in problem_def.scenarios
    }

    arts2 = generate_scenario_executor(problem_def, tmp_path, lib_dir, disciplines_dir)
    skipped2 = {
        a.path.stem.removeprefix("execute_")
        for a in arts2
        if a.kind is ArtifactKind.EXECUTOR and a.status is ArtifactStatus.SKIPPED
    }
    written2 = [
        a
        for a in arts2
        if a.kind is ArtifactKind.EXECUTOR and a.status is ArtifactStatus.WRITTEN
    ]
    assert skipped2 == {s.module for s in problem_def.scenarios}
    assert written2 == []
    for s in problem_def.scenarios:
        assert (tmp_path / f"execute_{s.module}.py").read_bytes() == first_contents[
            s.name
        ]


def test_generate_scenario_executor_never_overwrites(problem_def, lib_setup, tmp_path):
    """An edited executor is left alone and reported as SKIPPED."""
    from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor

    lib_dir, import_root = lib_setup
    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir(exist_ok=True)

    generate_scenario_executor(problem_def, tmp_path, lib_dir, disciplines_dir)

    first_scenario = problem_def.scenarios[0]
    executor_file = tmp_path / f"execute_{first_scenario.module}.py"
    executor_file.write_text("# edited", encoding="utf-8")

    arts = generate_scenario_executor(problem_def, tmp_path, lib_dir, disciplines_dir)
    statuses = {a.path: a.status for a in arts if a.kind is ArtifactKind.EXECUTOR}
    assert statuses[executor_file] is ArtifactStatus.SKIPPED
    assert executor_file.read_text(encoding="utf-8") == "# edited"


def test_generate_scenario_executor_writes_no_init(problem_def, lib_setup, tmp_path):
    """Whether the executor's folder is a package is the user's call."""
    from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor

    lib_dir, import_root = lib_setup
    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir(exist_ok=True)
    target_dir = tmp_path / "new_scenarios"

    generate_scenario_executor(problem_def, target_dir, lib_dir, disciplines_dir)

    assert not (target_dir / "__init__.py").exists()


def test_generate_scenario_executor_root_level_disciplines(
    problem_def, lib_setup, tmp_path
):
    """disciplines_dir == import_root generates unqualified imports (no package prefix)."""
    from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor

    lib_dir, import_root = lib_setup

    generate_scenario_executor(problem_def, tmp_path, lib_dir, import_root)

    for scenario in problem_def.scenarios:
        content = (tmp_path / f"execute_{scenario.module}.py").read_text(
            encoding="utf-8"
        )
        for disc in problem_def.disciplines:
            if disc.name not in scenario.disciplines:
                continue
            assert f"from {disc.module} import {disc.name}" in content
            assert f"from .{disc.module}" not in content


# -- generate_postprocess_script --------------------------------------------------


@pytest.fixture(scope="module")
def postprocess_setup(problem_def, tmp_path_factory):
    """Generate the post-processing scripts once for snapshot tests."""
    from gemseo_gantry.generator.scaffold_generator import generate_postprocess_script

    out = tmp_path_factory.mktemp("postprocess_out")
    generate_postprocess_script(problem_def, out)
    return out


def test_generate_postprocess_script_snapshot(problem_def, postprocess_setup, snapshot):
    """Rendered post-processing script matches snapshot."""
    for scenario in problem_def.scenarios:
        content = (postprocess_setup / f"postprocess_{scenario.module}.py").read_text(
            encoding="utf-8"
        )
        assert content == snapshot


def test_generate_postprocess_script_write_once(problem_def, tmp_path):
    """Second call with same target_dir skips the file; content is unchanged."""
    from gemseo_gantry.generator.scaffold_generator import generate_postprocess_script

    arts1 = generate_postprocess_script(problem_def, tmp_path)
    written1 = {
        a.path.stem.removeprefix("postprocess_")
        for a in arts1
        if a.status is ArtifactStatus.WRITTEN
    }
    skipped1 = [a for a in arts1 if a.status is ArtifactStatus.SKIPPED]
    assert written1 == {s.module for s in problem_def.scenarios}
    assert skipped1 == []

    first_contents = {
        s.name: (tmp_path / f"postprocess_{s.module}.py").read_bytes()
        for s in problem_def.scenarios
    }

    arts2 = generate_postprocess_script(problem_def, tmp_path)
    skipped2 = {
        a.path.stem.removeprefix("postprocess_")
        for a in arts2
        if a.status is ArtifactStatus.SKIPPED
    }
    written2 = [a for a in arts2 if a.status is ArtifactStatus.WRITTEN]
    assert skipped2 == {s.module for s in problem_def.scenarios}
    assert written2 == []
    for s in problem_def.scenarios:
        assert (tmp_path / f"postprocess_{s.module}.py").read_bytes() == first_contents[
            s.name
        ]


def test_generate_lib_writes_no_outer_init(problem_def, tmp_path):
    """Whether lib's parent folder is a package is the user's call."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path)

    assert not (tmp_path / "__init__.py").exists()
    assert (tmp_path / "lib" / "__init__.py").exists()


def test_generate_lib_does_not_overwrite_existing_outer_init(problem_def, tmp_path):
    """generate_lib must not overwrite an existing output_dir/__init__.py."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    init = tmp_path / "__init__.py"
    init.write_text("# user content", encoding="utf-8")

    generate_lib(problem_def, tmp_path)

    assert init.read_text(encoding="utf-8") == "# user content", (
        "generate_lib must not overwrite an existing output_dir/__init__.py"
    )


def test_generate_postprocess_script_never_overwrites(problem_def, tmp_path):
    """An edited post-processing script is left alone and reported as SKIPPED."""
    from gemseo_gantry.generator.scaffold_generator import generate_postprocess_script

    generate_postprocess_script(problem_def, tmp_path)

    first_scenario = problem_def.scenarios[0]
    script_file = tmp_path / f"postprocess_{first_scenario.module}.py"
    script_file.write_text("# edited", encoding="utf-8")

    arts = generate_postprocess_script(problem_def, tmp_path)
    statuses = {a.path: a.status for a in arts}
    assert statuses[script_file] is ArtifactStatus.SKIPPED
    assert script_file.read_text(encoding="utf-8") == "# edited"


# -- scaffold (public wrapper) -------------------------------------------------


def test_scaffold_all_artifacts(problem_def, tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold

    generate_lib(problem_def, tmp_path / "out")
    (tmp_path / "out" / "__init__.py").touch()
    arts = generate_scaffold(
        problem_def,
        disciplines_into=tmp_path / "disciplines",
        lib_dir=tmp_path / "out" / "lib",
    )

    assert isinstance(arts, list)
    kinds = {a.kind for a in arts}
    assert ArtifactKind.DISCIPLINE_SCAFFOLD in kinds
    assert ArtifactKind.EXECUTOR in kinds
    assert ArtifactKind.POSTPROCESSOR in kinds
    disc_written = [
        a
        for a in arts
        if a.kind is ArtifactKind.DISCIPLINE_SCAFFOLD
        and a.status is ArtifactStatus.WRITTEN
    ]
    assert len(disc_written) > 0


def test_scaffold_never_overwrites_edited_disciplines(problem_def, tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold

    generate_lib(problem_def, tmp_path / "out")
    (tmp_path / "out" / "__init__.py").touch()
    disciplines_into = tmp_path / "disciplines"
    lib_dir = tmp_path / "out" / "lib"
    generate_scaffold(
        problem_def,
        disciplines_into=disciplines_into,
        lib_dir=lib_dir,
    )
    edited = disciplines_into / f"{DISCIPLINE_MODULES[0]}.py"
    edited.write_text("# edited", encoding="utf-8")

    arts2 = generate_scaffold(
        problem_def,
        disciplines_into=disciplines_into,
        lib_dir=lib_dir,
    )

    disc_arts = [a for a in arts2 if a.kind is ArtifactKind.DISCIPLINE_SCAFFOLD]
    assert disc_arts
    assert all(a.status is ArtifactStatus.SKIPPED for a in disc_arts)
    assert edited.read_text(encoding="utf-8") == "# edited"


def test_scaffold_returns_flat_artifact_list(problem_def, tmp_path):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path)
    arts = generate_scaffold(
        problem_def,
        disciplines_into=tmp_path / "disciplines",
        lib_dir=tmp_path / "lib",
        scripts_dir=tmp_path / "scenarios",
    )
    kinds = {a.kind for a in arts}
    assert ArtifactKind.DISCIPLINE_SCAFFOLD in kinds
    assert all(
        a.status is ArtifactStatus.WRITTEN for a in arts
    )  # first run, nothing skipped
    # a second run skips the discipline stubs
    arts2 = generate_scaffold(
        problem_def,
        disciplines_into=tmp_path / "disciplines",
        lib_dir=tmp_path / "lib",
        scripts_dir=tmp_path / "scenarios",
    )
    disc = [a for a in arts2 if a.kind is ArtifactKind.DISCIPLINE_SCAFFOLD]
    assert disc
    assert all(a.status is ArtifactStatus.SKIPPED for a in disc)


# -- Filename builders -----------------------------------------------------


def test_scaffold_filename_builders():
    from gemseo_gantry.naming import (
        discipline_filename,
        executor_filename,
        postprocess_filename,
        results_filename,
    )

    assert discipline_filename("beam_mass") == "beam_mass.py"
    assert executor_filename("my_scenario") == "execute_my_scenario.py"
    assert postprocess_filename("my_scenario") == "postprocess_my_scenario.py"
    assert results_filename("my_scenario") == "my_scenario.h5"


# -- lib-dir check -------------------------------------------------------------


def test_scaffold_missing_lib_dir_raises_before_writing(problem_def, tmp_path):
    from gemseo_gantry.generator import generate_scaffold

    with pytest.raises(FileNotFoundError, match="No generated lib found"):
        generate_scaffold(
            problem_def,
            disciplines_into=tmp_path / "disciplines",
            lib_dir=tmp_path / "lib",
            scripts_dir=tmp_path,
        )

    assert list(tmp_path.iterdir()) == []  # nothing written


@pytest.mark.parametrize("kind", ["discipline_io", "scenario"])
def test_scaffold_stale_lib_lists_missing_modules(problem_def, tmp_path, kind):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path)
    name = (
        f"{DISCIPLINE_MODULES[0]}_io.py"
        if kind == "discipline_io"
        else f"{problem_def.scenarios[0].module}.py"
    )
    stale = tmp_path / "lib" / name
    stale.unlink()

    with pytest.raises(FileNotFoundError, match=f"is missing {stale.name};"):
        generate_scaffold(
            problem_def,
            disciplines_into=tmp_path / "disciplines",
            lib_dir=tmp_path / "lib",
        )

    assert not (tmp_path / "disciplines").exists()
    assert not list(tmp_path.glob("execute_*.py"))


def test_required_lib_modules_are_all_generated_by_build(problem_def, tmp_path):
    """Guards against drift between what build writes and what scaffold expects."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import required_lib_modules

    built = {a.path.name for a in generate_lib(problem_def, tmp_path)}

    required = required_lib_modules(problem_def)
    assert required
    assert set(required) <= built


# -- path conflicts --------------------------------------------------------------


def _conflict_problem(discipline: str, scenario: str):
    from gemseo_gantry.model.data_model import (
        Discipline,
        Objective,
        ProblemDefinition,
        Scenario,
        Variable,
    )
    from gemseo_gantry.parser.utils import snakify

    return ProblemDefinition(
        variables=[
            Variable(name="x", data_type="float", dimension=1),
            Variable(name="y", data_type="float", dimension=1),
        ],
        disciplines=[
            Discipline(
                name=discipline, module=snakify(discipline), inputs=["x"], outputs=["y"]
            )
        ],
        scenarios=[
            Scenario(
                name=scenario,
                module=snakify(scenario),
                design_variables=["x"],
                disciplines=[discipline],
                objective=Objective(variable="y"),
                constraints=[],
            )
        ],
    )


def test_scaffold_rejects_discipline_on_executor_path(tmp_path):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import ScaffoldPathConflictError

    problem = _conflict_problem("ExecuteRoot", "Root")
    generate_lib(problem, tmp_path)
    with pytest.raises(ScaffoldPathConflictError, match="execute_root.py"):
        generate_scaffold(
            problem,
            disciplines_into=tmp_path,
            lib_dir=tmp_path / "lib",
            scripts_dir=tmp_path,
        )
    assert not (tmp_path / "execute_root.py").exists()


def test_scaffold_rejects_discipline_on_lib_file(tmp_path):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import ScaffoldPathConflictError

    problem = _conflict_problem("Variables", "Root")
    generate_lib(problem, tmp_path)
    original = (tmp_path / "lib" / "variables.py").read_text(encoding="utf-8")
    with pytest.raises(ScaffoldPathConflictError, match="file of the generated lib"):
        generate_scaffold(
            problem,
            disciplines_into=tmp_path / "lib",
            lib_dir=tmp_path / "lib",
        )
    assert (tmp_path / "lib" / "variables.py").read_text(encoding="utf-8") == original


@pytest.mark.parametrize(
    ("discipline", "hidden"),
    [
        ("Lib", "generated lib package"),
        ("Pathlib", "standard-library module pathlib"),
        ("Numpy", "installed module numpy"),
    ],
)
def test_scaffold_rejects_top_level_stub_hiding_a_module(tmp_path, discipline, hidden):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import ScaffoldPathConflictError

    problem = _conflict_problem(discipline, "Root")
    generate_lib(problem, tmp_path)
    with pytest.raises(ScaffoldPathConflictError, match=hidden):
        generate_scaffold(
            problem,
            disciplines_into=tmp_path,
            lib_dir=tmp_path / "lib",
            scripts_dir=tmp_path,
        )
    assert not (tmp_path / "execute_root.py").exists()


def test_scaffold_allows_module_names_inside_a_package(tmp_path):
    from gemseo_gantry.generator import generate_scaffold
    from gemseo_gantry.generator.lib_generator import generate_lib

    # disciplines/pathlib.py is imported as disciplines.pathlib, so it hides nothing.
    problem = _conflict_problem("Pathlib", "Root")
    generate_lib(problem, tmp_path)
    generate_scaffold(
        problem,
        disciplines_into=tmp_path / "disciplines",
        lib_dir=tmp_path / "lib",
        scripts_dir=tmp_path,
    )
    assert (tmp_path / "disciplines" / "pathlib.py").exists()


def test_jacobian_stub_skips_integer_variables(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(Path(__file__).parents[2] / "fixtures" / "mixed_types.toml")
    generate_lib(problem, tmp_path)
    generate_disciplines(problem, tmp_path / "disciplines", tmp_path / "lib")
    stub = (tmp_path / "disciplines" / "discipline_1.py").read_text(encoding="utf-8")
    jacobian = stub.split("def _compute_jacobian")[1]

    assert "self.jac[Var.Y][Var.X]" in jacobian
    assert "Var.N]" not in jacobian
