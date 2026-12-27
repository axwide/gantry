# Problem definition

A problem is defined in a single TOML file with three kinds of table: `[disciplines.*]`, `[scenarios.*]`, and `[[variables]]`. Run `gantry init` for an annotated starter file.

Variable roles are **inferred**, not declared: a variable is a coupling if one discipline outputs it and another consumes it, and a design variable if a scenario lists it under `design_variables`.

```toml
[disciplines.sellar_1]
inputs  = ["x_1", "z", "y_2"]
outputs = ["y_1"]

[scenarios.sellar]
design_variables = ["x_1", "z"]
disciplines      = ["sellar_1", "sellar_2", "sellar_system"]

[[scenarios.sellar.objectives]]
variable = "obj"
maximize = false

[[scenarios.sellar.constraints]]
variable = "c_1"
operator = "<"
value    = 0.0

[[variables]]
name          = "x_1"
unit          = "-"
description   = "Local design variable"
lower_bound   = 0.0
upper_bound   = 10.0
default_value = 1.0
```

Discipline and scenario names become Python identifiers. Words are split at spaces, punctuation and case changes, so `beam_mass`, `beam mass` and `BeamMass` all generate a `BeamMass` class in a `beam_mass.py` module. Acronyms count as one word: `MDAThing` gives `MdaThing` and `mda_thing.py`.

Variable names become fields of the generated pydantic grammars and IO classes, lowercased, with spaces and punctuation turned into underscores. So a variable name must start with a letter, can't be a name the generated grammars read, such as `np` or `str`, and can't reuse a pydantic `BaseModel` attribute such as `copy`, `model_config` or anything starting with `model_dump` or `model_validate`. `gantry validate` reports any name that breaks these rules.

## Disciplines

| Key | Required | Description |
|---|---|---|
| `inputs` | yes | Names of the variables the discipline consumes. |
| `outputs` | no | Names of the variables the discipline produces. A discipline without any gives a warning. |

## Scenarios

| Key | Required | Description |
|---|---|---|
| `design_variables` | yes | Variables the scenario optimizes over, or samples when it has no objective. |
| `disciplines` | yes | Disciplines in the scenario. List other scenarios here to nest them (see below). |
| `objectives` | no | Array of tables with `variable` and optional `maximize` (default `false`), like `constraints`. Several entries make a multi-objective scenario, and a scenario without any is sampled instead of optimized (see below). |
| `formulation` | no | `MDF`, `IDF`, `BiLevel`, or `BiLevelBCD`. Defaults to `MDF`, or `BiLevelBCD` for a scenario with sub-scenarios. |
| `constraints` | no | Array of tables with `variable`, `operator` (`"<"`, `">"`, or `"="`; default `"<"`), and `value` (default `0.0`). Only for a scenario with an objective. |
| `observables` | without `objectives` | Discipline outputs to record during the run for post-processing. |

### Multiple objectives

List more than one objective to optimize them together. GEMSEO stacks them into one vector objective, in the order you list them, and each entry can be minimized or maximized on its own:

```toml
[scenarios.binhkorn]
design_variables = ["x", "y"]
disciplines      = ["f1", "f2", "g1", "g2"]
objectives       = [
    { variable = "f1" },
    { variable = "f2", maximize = true },
]
```

A multi-objective scenario needs a multi-objective algorithm, such as GEMSEO's `MNBI`. The scaffolded executor sets one up as a placeholder whenever the root's objectives add up to more than one component, which includes a single objective with `dimension` above 1. A single-objective algorithm like `SLSQP` fails on it. Only the root scenario can have more than one objective, or an objective with more than one component: a sub-scenario has to hand one design point up to its parent.

### Sampling without an objective

Leave out `objectives` to sample the disciplines instead of optimizing them, for example to explore a design space, prepare a sensitivity analysis or check a model before optimizing it. List the outputs you want to record under `observables`:

```toml
[scenarios.sellar_sweep]
design_variables = ["x_1", "z"]
disciplines      = ["sellar_1", "sellar_2", "sellar_system"]
observables      = ["y_1", "y_2", "obj"]
```

gantry generates a GEMSEO `EvaluationScenario` for it, which only takes design of experiments (DOE) algorithms, such as `LHS`, `Sobol` or `CustomDOE` for your own list of points. The scaffolded executor uses LHS as a placeholder, which needs a lower and an upper bound on every real and integer design variable. The scaffolded post-processing script loads the samples into a dataset, with the design variables as inputs and the observables as outputs, and draws a pair plot.

Such a scenario takes no constraints: list the constrained outputs as observables instead. It can nest sub-scenarios, which are then optimized at every sample, but a sub-scenario always needs an objective of its own. `gantry validate`, `build` and `scaffold` warn about a scenario without an objective, in case you forgot it.

### Nested scenarios

A scenario can list other scenarios in its `disciplines` to build a multi-level (bilevel) problem. A scenario with sub-scenarios must use a bilevel formulation:

```toml
[scenarios.system]
design_variables = ["x"]
disciplines      = ["aero", "structure"]   # both are scenarios
formulation      = "BiLevelBCD"
# ...objectives and constraints as usual
```

### Several top-level scenarios

A problem can hold several independent scenarios, for instance to compare formulations or design-variable choices over the same disciplines. Every scenario that no other scenario lists in its `disciplines` is a top-level scenario, and each one gets its own executor, post-processing script, results file and XDSM:

```toml
[scenarios.sellar]
design_variables = ["x_1", "z"]
disciplines      = ["sellar_1", "sellar_2", "sellar_system"]
# ...objectives and constraints as usual

[scenarios.sellar_z_only]                  # x_1 stays at its default_value
design_variables = ["z"]
disciplines      = ["sellar_1", "sellar_2", "sellar_system"]
# ...objectives and constraints as usual
```

Top-level scenarios can share disciplines and sub-scenarios, since each executor builds its own instances. Within one top-level scenario, including its sub-scenarios, a discipline can only be used once for now. `gantry validate` names the top-level scenarios when there are several, so a sub-scenario you forgot to list in its parent shows up there.

What differs between the scenarios of a suite beyond the TOML, such as algorithm and formulation settings, goes in each executor. To change bounds for one scenario, pass its constructor your own `design_space`.

## Variables

Every variable referenced by a discipline or scenario must be declared. A `name` is enough, unless the variable is a design variable or categorical (see the table).

| Key | Required | Description |
|---|---|---|
| `name` | yes | Variable name, used in grammars and the `Var` enum. |
| `data_type` | no | One of GEMSEO's variable types: `"real"` (default), `"integer"`, `"discrete"`, `"categorical"`, `"catalog"` or `"random"`. gantry generates code for `"real"`, `"integer"`, `"discrete"` and `"categorical"` so far; validation rejects the others as not yet supported. |
| `categories` | for categorical | The labels a categorical variable takes, e.g. `["steel", "aluminium"]`. Only categorical variables take it. |
| `choices` | for discrete | The numbers a discrete variable takes, e.g. `[1.0, 2.0, 2.5, 4.0]`. Only discrete variables take it. |
| `dimension` | no | Number of components. Defaults to 1. |
| `unit` | no | Physical unit, shown next to the description in generated code. |
| `description` | no | Human-readable description, carried into generated docstrings. |
| `lower_bound`, `upper_bound` | no | Bounds, used when the variable is a design variable. Any variable may set them, so switching a variable to or from a design variable needs no other edit. Equal bounds give a warning, since they pin the variable to a constant. Omitted bounds mean -inf / +inf. |
| `default_value` | for numeric design variables | Starting point. Required for real, integer and discrete design variables of a scenario with an objective; optional for everything else. |

A categorical variable holds one label at a time: its `dimension` is 1, it has no bounds, and its `default_value` is one of its `categories`. A discipline gets the label as a plain `str`. It can be a design variable or a coupling, but not an objective, a constraint or an observable. A scenario with a categorical design variable takes a single scalar objective, since GEMSEO can't compute the Pareto front of such a problem and then can't load its results back. No GEMSEO optimizer handles a categorical design variable, so the generated executor samples such a scenario with a design of experiments (LHS) instead.

A discrete variable takes one number from its `choices`, such as a plate thickness that only comes in stock sizes:

```toml
[[variables]]
name = "thickness"
unit = "mm"
data_type = "discrete"
choices = [1.0, 2.0, 2.5, 4.0]
default_value = 2.0
```

Its `dimension` is 1, it has no bounds of its own (the smallest and largest choices act as bounds), and its `default_value` is one of its `choices`. It can be used anywhere a real variable can, and a discipline gets it as the same float array. Nothing checks at run time that the value is one of the choices, since some GEMSEO optimizers try values in between.

The generated executor samples a scenario with a discrete design variable with LHS as a starting point, since optimizers such as SLSQP refuse one. GEMSEO 7.0.0rc0 can't sample discrete variables: LHS fails there with "The components 0 of the design space are unbounded". Until the next GEMSEO release, install its development version in your project:

```bash
uv add "gemseo @ git+https://gitlab.com/gemseo/dev/gemseo.git@f583aefaffcd5055481827f65fff5c42dee30c50"
```

LHS is also the starting point for a scenario with a categorical or integer design variable, or without an objective. It needs a lower and an upper bound on every real and integer design variable of the scenario, and `gantry validate` warns when one is missing. To sample without bounds, replace LHS in the executor with `CustomDOE` and your own samples. Give a category as its position in `categories`, starting at 0.

Bounds and defaults of the real and integer types take a scalar, which is broadcast across the variable's `dimension`, or a list giving per-component values. A one-element `default_value` list is broadcast too, as GEMSEO does, but a bound list must have exactly `dimension` elements.

## Editor validation

`gantry init` writes a JSON Schema next to your problem TOML and adds a `#:schema ./schema/problem.schema.json` directive to the file's first line. Open the TOML in any [taplo](https://taplo.tamasfe.dev/)-backed editor (VS Code "Even Better TOML", Zed, Neovim, Helix, JetBrains, Emacs) to get live autocomplete and structural validation. That catches missing required fields, wrong value types, invalid `data_type` and operator values, and misspelled keys.

The schema is a **generated artifact**: regenerate it with `gantry schema` rather than editing it by hand. It only checks structure. Identifier rules and cross-table semantic checks (duplicate names, dangling references, ...) come from the full validation pipeline, so keep `gantry validate --watch` running in a terminal for live semantic feedback.
