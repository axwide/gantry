"""Structural and semantic validation of a problem-definition TOML."""

import lazy_loader as lazy

from .pipeline import SemanticValidationError, ValidationResult, validate_toml

# `gemseo_checks` imports GEMSEO, which is slow, so it loads on first use rather
# than whenever the CLI starts.
__getattr__, __dir__, _ = lazy.attach(__name__, submodules=["gemseo_checks"])

__all__ = ["SemanticValidationError", "ValidationResult", "validate_toml"]
