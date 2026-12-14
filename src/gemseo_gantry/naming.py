"""Names of the files that gantry generates.

Every builder takes the snake_case ``module`` of a discipline or scenario (see
:func:`gemseo_gantry.parser.utils.module_name`), so ``BeamMass`` gets
``beam_mass_io.py`` and so on. Generation and validation both use these
builders, so the check for two names that map to the same file can't drift from
what gets written.
"""

from collections.abc import Iterable

DESIGN_SPACE_FILENAME = "design_space.py"
"""The lib module holding the problem's design space, shared by every scenario."""


def discipline_grammar_filename(module: str) -> str:
    """Build the lib grammar module filename of a discipline.

    Args:
        module: The discipline's module name (e.g. 'beam_mass').

    Returns:
        The module filename (e.g. 'beam_mass_grammar.py').
    """
    return f"{module}_grammar.py"


def discipline_io_filename(module: str) -> str:
    """Build the lib IO-dataclass module filename of a discipline.

    Args:
        module: The discipline's module name (e.g. 'beam_mass').

    Returns:
        The module filename (e.g. 'beam_mass_io.py').
    """
    return f"{module}_io.py"


def discipline_base_filename(module: str) -> str:
    """Build the lib base-class module filename of a discipline.

    Args:
        module: The discipline's module name (e.g. 'beam_mass').

    Returns:
        The module filename (e.g. 'beam_mass_base.py').
    """
    return f"{module}_base.py"


def scenario_filename(module: str) -> str:
    """Build the lib scenario-construction module filename of a scenario.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The module filename (e.g. 'my_scenario.py').
    """
    return f"{module}.py"


def discipline_filename(module: str) -> str:
    """Build the filename of a discipline's user-owned module.

    Args:
        module: The discipline's module name (e.g. 'beam_mass').

    Returns:
        The module filename (e.g. 'beam_mass.py').
    """
    return f"{module}.py"


def executor_filename(module: str) -> str:
    """Build the executor filename of a scenario.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The executor filename (e.g. 'execute_my_scenario.py').
    """
    return f"execute_{module}.py"


def postprocess_filename(module: str) -> str:
    """Build the post-processing script filename of a scenario.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The post-processing script filename (e.g. 'postprocess_my_scenario.py').
    """
    return f"postprocess_{module}.py"


def results_filename(module: str) -> str:
    """Build the filename the executor saves a scenario's results to.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The HDF5 filename (e.g. 'my_scenario.h5').
    """
    return f"{module}.h5"


def xdsm_filename(module: str) -> str:
    """Build the XDSM filename of a top-level scenario.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The HTML filename (e.g. 'xdsm_my_scenario.html').
    """
    return f"xdsm_{module}.html"


def constructor_name(module: str) -> str:
    """Build the name of the function in lib that constructs a scenario.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The function name (e.g. 'construct_my_scenario').
    """
    return f"construct_{module}"


def executor_variables(module: str) -> list[str]:
    """List the local variables the executor defines for a scenario.

    These must match the names that ``execute_scaffold.jinja`` assigns.

    Args:
        module: The scenario's module name (e.g. 'my_scenario').

    Returns:
        The variable names (e.g. 'my_scenario', 'my_scenario_formulation').
    """
    return [module, f"{module}_formulation", f"{module}_algorithm"]


def lib_modules(
    disciplines: Iterable[tuple[str, str]], scenarios: Iterable[tuple[str, str]]
) -> list[tuple[str, str]]:
    """List the modules the lib package holds, with what each is generated for.

    Args:
        disciplines: ``(name, module)`` pairs of the disciplines.
        scenarios: ``(name, module)`` pairs of the scenarios.

    Returns:
        ``(module, origin)`` pairs, the module without its ``.py`` suffix and the
        origin a description such as ``"discipline 'Drag'"``. Duplicate modules
        are kept, so that a caller can find two names that map to the same file.
    """
    pairs = [
        ("variables.py", "gantry's variables enum"),
        (DESIGN_SPACE_FILENAME, "gantry's design space"),
    ]
    for name, module in disciplines:
        pairs += [
            (builder(module), f"discipline {name!r}")
            for builder in (
                discipline_grammar_filename,
                discipline_io_filename,
                discipline_base_filename,
            )
        ]
    pairs += [
        (scenario_filename(module), f"scenario {name!r}") for name, module in scenarios
    ]
    return [(filename.removesuffix(".py"), origin) for filename, origin in pairs]
