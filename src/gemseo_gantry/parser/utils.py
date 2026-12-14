"""Name normalization shared by the parser and the validation checks."""

import keyword
import re

from slugify import slugify


def sanitize_identifier(name: str) -> str:
    """Ensure a string is a valid Python identifier.

    Args:
        name: The candidate identifier string.

    Returns:
        A valid Python identifier derived from *name*.

    Raises:
        ValueError: If *name* is empty.
    """
    if not name:
        raise ValueError("Name cannot be empty")
    if name[0].isdigit():
        name = f"_{name}"
    if keyword.iskeyword(name):
        name = f"{name}_"
    return name


# Word boundaries inside a camelCase or PascalCase key, which slugify would lose
# when it lowercases. A run of capitals is one word, but its last capital starts
# the next word when a lowercase letter follows ("MDAThing" -> "MDA Thing"), as in
# Rails' inflector and the Python `inflection` package.
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def name_words(s: str) -> list[str]:
    """Split a discipline or scenario key into lowercase ASCII words.

    Case changes, spaces and punctuation all separate words, so ``"BeamMass"``,
    ``"beam_mass"`` and ``"beam mass"`` all give ``["beam", "mass"]``. Acronyms
    are one word (``"MDAThing"`` gives ``["mda", "thing"]``).

    Args:
        s: The key as written in the TOML.

    Returns:
        The words, in order.
    """
    return slugify(_CAMEL_BOUNDARY.sub(" ", s)).split("-")


def pascalify(s: str) -> str:
    """Convert a discipline or scenario key to PascalCase, for class names.

    Args:
        s: The key as written in the TOML (e.g. ``"beam mass"``).

    Returns:
        The PascalCase name (e.g. ``"BeamMass"``).
    """
    return "".join(word.capitalize() for word in name_words(s))


def snakify(s: str) -> str:
    """Convert a discipline or scenario key to snake_case, for module names.

    Args:
        s: The key as written in the TOML (e.g. ``"BeamMass"``).

    Returns:
        The snake_case name (e.g. ``"beam_mass"``).
    """
    return "_".join(name_words(s))


def class_name(key: str) -> str:
    """Return the class name gantry generates for a discipline or scenario key.

    Args:
        key: The key as written in the TOML (e.g. ``"beam mass"``).

    Returns:
        The PascalCase identifier (e.g. ``"BeamMass"``).
    """
    return sanitize_identifier(pascalify(key))


def module_name(key: str) -> str:
    """Return the module name gantry generates for a discipline or scenario key.

    Args:
        key: The key as written in the TOML (e.g. ``"BeamMass"``).

    Returns:
        The snake_case identifier (e.g. ``"beam_mass"``).
    """
    return sanitize_identifier(snakify(key))


def variable_name(name: str) -> str:
    """Return the identifier gantry generates for a variable.

    Unlike discipline and scenario keys, variable names aren't split at case
    changes, so a symbol such as ``AoA`` keeps its capitals.

    Args:
        name: The variable name as written in the TOML (e.g. ``"wing area"``).

    Returns:
        The identifier (e.g. ``"wing_area"``).
    """
    return sanitize_identifier(slugify(name, separator="_"))
