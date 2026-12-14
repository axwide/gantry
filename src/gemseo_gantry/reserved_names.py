"""Names a variable can't take, read from the code gantry generates.

A variable becomes a field of the generated grammar and IO classes. A field
clashes with what those classes already define or read (and, should a template
ever add one, with a function that takes every field as a parameter), so
rather than keeping a
list by hand, these names are collected from the templates themselves: render
them once with a placeholder field and walk the result with ``ast``.
"""

import ast
from functools import cache
from pathlib import Path
from typing import Any

import lazy_loader as lazy
from pydantic import BaseModel

# Validation imports this module on every CLI command, but only renders the
# templates when it runs, so jinja2 waits until then.
_jinja2: Any = lazy.load("jinja2")

# The placeholder variable. Any identifier works as long as the templates don't
# use it themselves.
_FIELD = "gantry_placeholder_field"
# The integer annotation, since it reads more names (``np``) than the float one.
# Another field's annotation reads them in the same class body, so a field with
# a default bound to one of them breaks every field after it.
_FIELD_TYPE = "NDArrayPydantic[np.int64]"

# A categorical field, rendered next to the placeholder so that the names its
# annotation reads (``str``, ``Literal``) count too.
_LABEL = "gantry_placeholder_label"

# Templates whose classes take the variables as fields, with what they need to
# render one field on each side through every branch.
_TEMPLATES = {
    "discipline_io.jinja": {
        "input_fields": [
            {"name": _FIELD, "type": "NDArray[np.integer]"},
            {"name": _LABEL, "type": "Literal['a']"},
        ],
        "output_fields": [
            {"name": _FIELD, "type": "NDArray[np.integer]"},
            {"name": _LABEL, "type": "Literal['a']"},
        ],
        "uses_literal": True,
        "uses_array": True,
    },
    "grammar.jinja": {
        "input_fields": [
            {
                "name": _FIELD,
                "grammar_type": _FIELD_TYPE,
                "field_args": [
                    'description="d"',
                    f'default_factory=lambda: cast("{_FIELD_TYPE}", np.array([0]))',
                ],
            },
            {"name": _LABEL, "grammar_type": "str", "field_args": ["default='a'"]},
        ],
        "output_fields": [
            {"name": _FIELD, "grammar_type": _FIELD_TYPE, "field_args": []},
            {"name": _LABEL, "grammar_type": "str", "field_args": []},
        ],
    },
}

# Pydantic's default ``protected_namespaces``. A field starting with one of these
# warns, or fails when it equals a BaseModel method. Pydantic only exposes the
# default through a private module, so it's spelled out here.
PYDANTIC_PROTECTED_PREFIXES = ("model_validate", "model_dump")


_NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def _own_scope(nodes: list[ast.stmt]) -> list[ast.AST]:
    """Walk ``nodes`` without entering the bodies of nested scopes.

    A nested function or class still counts as bound here, and its decorators,
    annotations, defaults and bases are read here, so those are walked.
    """
    found: list[ast.AST] = []
    stack: list[ast.AST] = list(nodes)
    while stack:
        node = stack.pop()
        found.append(node)
        if isinstance(node, _NESTED):
            stack.extend(_evaluated_outside(node))
        else:
            stack.extend(ast.iter_child_nodes(node))
    return found


def _evaluated_outside(node: ast.AST) -> list[ast.AST]:
    """The parts of a nested scope that the enclosing scope evaluates."""
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
        args = node.args
        parts: list[ast.AST] = [*args.defaults, *(d for d in args.kw_defaults if d)]
        if not isinstance(node, ast.Lambda):
            all_args = [*args.posonlyargs, *args.args, *args.kwonlyargs]
            parts += [
                *node.decorator_list,
                *(a.annotation for a in all_args if a.annotation),
            ]
            parts += [node.returns] if node.returns else []
        return parts
    return []


def _bound_and_read(nodes: list[ast.stmt]) -> tuple[set[str], set[str]]:
    """Names that a scope binds and names it reads, outside nested scopes."""
    bound: set[str] = set()
    read: set[str] = set()
    for node in _own_scope(nodes):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            bound.add(node.name)
        elif isinstance(node, ast.Name):
            (read if isinstance(node.ctx, ast.Load) else bound).add(node.id)
    return bound, read


def _clashing_names(tree: ast.Module) -> set[str]:
    """Names in ``tree`` that a field named ``_FIELD`` would clash with.

    In a class that declares the field, that's whatever else the class body
    binds, and what it reads when the field has a value. In a function that takes
    the field as a parameter, that's its other parameters and the names it reads
    from outside, like ``super``.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            fields = {
                stmt.target.id: stmt.value is not None
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
            }
            if _FIELD in fields:
                bound, read = _bound_and_read(node.body)
                names |= bound - fields.keys()
                # A field with a value binds its name in the class body, so it
                # hides whatever the body reads under that name.
                if fields[_FIELD]:
                    names |= read - fields.keys()
        elif isinstance(node, ast.FunctionDef):
            params = {
                arg.arg
                for arg in (
                    *node.args.posonlyargs,
                    *node.args.args,
                    *node.args.kwonlyargs,
                )
            }
            if _FIELD in params:
                bound, read = _bound_and_read(node.body)
                names |= (params - {_FIELD}) | (read - bound - params)
    return names


@cache
def template_reserved_names() -> frozenset[str]:
    """Return the names the generated grammar and IO classes already use.

    Returns:
        The names a variable can't take without breaking the generated code,
        e.g. ``np`` and ``str``, which the grammar field annotations read.
    """
    env = _jinja2.Environment(
        loader=_jinja2.FileSystemLoader(
            Path(__file__).parent / "generator" / "templates"
        )
    )
    names: set[str] = set()
    for template, fields in _TEMPLATES.items():
        source = env.get_template(template).render(
            discipline_name="GantryPlaceholder", **fields
        )
        names |= _clashing_names(ast.parse(source))
    return frozenset(names - {_LABEL})


@cache
def pydantic_reserved_names() -> frozenset[str]:
    """Return the public attributes of pydantic's ``BaseModel``.

    The generated grammars subclass ``BaseModel``, so a field with one of these
    names either fails or shadows the attribute. They're read from the installed
    pydantic, which is the one that will load the grammars.

    Returns:
        The attribute names, without the private and dunder ones.
    """
    return frozenset(name for name in dir(BaseModel) if not name.startswith("_"))
