import ast

from gemseo_gantry.reserved_names import (
    _FIELD,
    _clashing_names,
    pydantic_reserved_names,
    template_reserved_names,
)


def test_names_a_categorical_annotation_reads_are_reserved():
    # A ``str`` input with a default shadows the builtin for a later
    # categorical field's ``str`` annotation.
    assert "str" in template_reserved_names()


def test_template_names_leave_out_names_a_field_can_take():
    # The IO dataclasses have no methods of their own, and names read inside
    # nested scopes (the default factories' lambdas) are safe.
    assert not {"self", "super", "cls", "cast"} & template_reserved_names()


def test_names_integer_annotations_read_are_reserved():
    # An ``np`` input with a default shadows numpy for a later integer field's
    # ``NDArrayPydantic[np.int64]`` annotation.
    assert "np" in template_reserved_names()


def test_class_body_reads_count_only_when_the_field_has_a_value():
    bare = ast.parse(f"class A:\n    {_FIELD}: T\n    other: T\n")
    with_value = ast.parse(f"class A:\n    {_FIELD}: T = f()\n")
    assert _clashing_names(bare) == set()
    assert _clashing_names(with_value) == {"T", "f"}


def test_function_taking_the_field_reserves_its_other_parameters_and_free_names():
    tree = ast.parse(
        f"def g(self, {_FIELD}, *, k):\n    local = 1\n    return outer(local)\n"
    )
    assert _clashing_names(tree) == {"self", "k", "outer"}


def test_pydantic_names_are_base_model_public_attributes():
    names = pydantic_reserved_names()
    assert {"model_config", "model_dump", "copy"} <= names
    assert not any(name.startswith("_") for name in names)
