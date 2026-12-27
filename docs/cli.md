# CLI reference

Every command that reads a problem definition takes an optional path to the TOML file; without one, it auto-detects a problem TOML in the current directory. Run `gantry <command> --help` for the full, current option list.

`gantry --version` prints `gantry <version>` and exits. It has no `--json` form.

## Common options

| Option | Description |
|---|---|
| `--quiet`, `-q` | Suppress output when the command succeeds. Failures are still reported. |
| `--json`, `-j` | Emit a single-line, machine-readable JSON result envelope on stdout instead of rich output. Mutually exclusive with `--quiet`. |
| `--force`, `-f` | On `init` and `schema`: overwrite existing files. `scaffold` has no such option. |

## Errors in JSON output

A failed command exits with status 1, and its envelope has `"success": false` and one entry per problem in `errors`. Each entry has a stable `code` to branch on and a human-readable `message` that may change wording between releases. When one TOML entry is at fault, `loc` gives its key path, such as `scenarios.sellar.constraints[0].variable` or `variables[2]`, with zero-based array indices in brackets (`variables[2]` is the third `[[variables]]` entry) and keys quoted as TOML would quote them. Warnings use the same shape. Without `--json`, each error and warning shows its code, and its `loc` when it has one, on a dimmed line under the message.

Validation reports every error it finds in a stage, one entry each. Structural errors stop validation before the semantic checks run, so the two never arrive together.

### The TOML argument

| `code` | When |
|---|---|
| `not_a_toml_file` | The path given isn't a `.toml` file. |
| `no_toml_found` | No path given and no TOML in the current directory. |
| `ambiguous_toml` | No path given and several TOMLs in the current directory. |
| `toml_not_found` | The TOML path doesn't exist. |
| `toml_syntax` | The file isn't valid TOML. |

### Structural errors

The TOML doesn't match the problem-definition schema. `loc` always points at the offending key. A value that fits none of a field's accepted types, such as a bound that's neither a number nor a list of numbers, is one error.

| `code` | When |
|---|---|
| `missing_field` | A required key is missing. |
| `unknown_field` | A key the schema doesn't know, often a typo. |
| `wrong_type` | A value has the wrong type, such as a string where a number goes, or a fraction where an integer goes. |
| `invalid_value` | A value has the right type but isn't allowed, such as a `dimension` below 1 or an unknown `operator`. |

### Semantic errors

The TOML is well-formed but the problem is inconsistent. Gantry's own checks run first; once they pass, gantry builds the problem in GEMSEO and reports what GEMSEO rejects (the `rejected_*` codes).

| `code` | When |
|---|---|
| `ungeneratable_name` | A name can't become a Python identifier, such as one with no letters or digits. |
| `reserved_name` | A variable name clashes with a name the generated grammar or IO classes already use. |
| `duplicate_variable` | A variable is declared twice. |
| `duplicate_output` | Several disciplines compute the same variable. No `loc`. |
| `unknown_variable` | A discipline or scenario references an undeclared variable. |
| `unknown_discipline` | A scenario lists a discipline or scenario that doesn't exist. |
| `design_variable_without_default` | A design variable of a scenario with an objective has no `default_value` to start the optimization from. |
| `name_collision` | Two names become the same identifier, such as `my disc` and `My_Disc`. |
| `module_name_collision` | Two names generate the same module file. No `loc`. |
| `executor_name_collision` | Two scenarios need the same name in the generated executor. |
| `formulation_mismatch` | A scenario nests scenarios without a bilevel formulation, or uses one without nesting any. |
| `no_root_scenario` | Every scenario is nested in another. No `loc`. |
| `multi_objective_sub_scenario` | A sub-scenario has several objectives or a vector one; only a root scenario can. |
| `sub_scenario_without_objective` | A sub-scenario has no objective; only a root scenario can leave it out. |
| `constraint_without_objective` | A scenario has constraints but no objective. |
| `no_objective_or_observable` | A scenario has neither an objective to optimize nor observables to sample. |
| `unused_variable` | A variable no discipline or scenario uses. |
| `discipline_without_inputs` | A discipline has no inputs. |
| `design_variable_is_output` | A design variable is computed by a discipline of its scenario. |
| `invalid_variable_settings` | A variable's settings don't fit its `data_type`, such as categories on a real variable, bounds on a discrete or categorical one, or a default outside the categories. |
| `categorical_not_allowed` | An objective, constraint or observable is categorical. |
| `categorical_multi_objective` | A scenario with a categorical design variable has several objectives or a vector one. |
| `rejected_variable` | GEMSEO rejects a variable's bounds, choices or default value. |
| `rejected_scenario` | GEMSEO can't build a scenario, for example because of its design variables. |
| `rejected_objective` | GEMSEO rejects an objective, for example because it isn't an output. |
| `rejected_constraint` | GEMSEO rejects a constraint. |
| `rejected_observable` | GEMSEO rejects an observable. |
| `empty_design_space` | A scenario has no design variable left once GEMSEO builds it, so it can't run. |

### Unsupported features

| `code` | When |
|---|---|
| `unsupported` | The problem is valid but uses a feature gantry doesn't support yet, such as IDF or a discipline used twice in one top-level scenario. Reported without other errors, one per use, at the TOML entry that uses it. |

### Validation warnings

These arrive in `warnings`, never `errors`.

| `code` | When |
|---|---|
| `discipline_without_outputs` | A discipline computes nothing. |
| `equal_bounds` | A variable's lower and upper bounds are equal for some component, or it has a single choice, which pins it. |
| `unbounded_doe_variable` | A scenario has a real or integer design variable without bounds, but the scaffolded executor samples it with LHS, which needs them. That happens when it has a categorical, discrete or integer design variable, or no objective. Add the bounds, or replace LHS with `CustomDOE` and your own samples. |
| `no_objective` | A top-level scenario has no objective, so it becomes an `EvaluationScenario` that is sampled with a DOE instead of optimized. |
| `dropped_design_variable` | GEMSEO drops a scenario's design variable when it builds the scenario, because no discipline takes it or a sub-scenario optimizes it. |

### Command options and output targets

| `code` | When |
|---|---|
| `invalid_lib_name` | `build --lib-name` isn't a valid Python package name. |
| `target_exists` | A write-once command would overwrite a file; pass `--force`. |
| `lib_not_found` | `scaffold` can't find the built `lib/` package. |
| `scaffold_path_conflict` | `scaffold` output paths clash. |
| `import_path` | `scaffold` can't import `lib` or the disciplines from the import root (an error), or an executor outside it can't import them however it's run (a warning). |
| `n2_too_few_disciplines` | `diagram n2` on a problem with fewer than two disciplines. |
| `xdsm_no_scenarios` | `diagram xdsm` on a problem with no scenarios. |
| `internal` | Anything unexpected. Please report it. |

## Commands

| Command | Overwrite semantics | What it does |
|---|---|---|
| [`init`](#init) | write-once | Create a starter problem definition and its JSON Schema. |
| [`validate`](#validate) | read-only | Parse and cross-validate the problem. |
| [`build`](#build) | **destructive** | Validate, then (re)build the disposable `lib/` package. |
| [`scaffold`](#scaffold) | **write-once** | Write user-owned discipline, executor, and post-processing seeds. |
| [`schema`](#schema) | write-once | Write the JSON Schema for problem-definition TOML files. |
| [`diagram`](#diagram) | read-only | Draw N2 or XDSM diagrams of the coupling topology. |

### `init`

```bash
gantry init [PATH]
```

Writes an annotated starter problem definition (default `./problem.toml`) with a `#:schema` directive for editor validation, plus `schema/problem.schema.json` next to it.

### `validate`

```bash
gantry validate [TOML] [--watch]
```

Runs structural and semantic validation and reports any errors and warnings. Once gantry's own checks pass, it also builds the problem in GEMSEO from placeholder disciplines, without running anything, and reports what GEMSEO rejects (bounds, default values, objectives and constraints that aren't outputs, and so on) with the TOML entry each error comes from. That build uses GEMSEO's default formulation settings, since yours live in your code, and builds each top-level scenario on its own, as its executor does. When the problem has several top-level scenarios, a successful run names them. `--watch`/`-w` re-validates on every save (q/Esc to stop).

### `build`

```bash
gantry build [TOML] [--out DIR] [--lib-name NAME] [--dry-run]
```

Validates, then rebuilds the generated package. Only the generated package directory is ever wiped, and `build` writes no `__init__.py` outside it: whether the folder holding `lib/` is a package is up to you.

| Option | Description |
|---|---|
| `--out`, `-o` | Directory to generate into (default: the TOML's directory). |
| `--lib-name` | Name of the generated lib package directory (default: `lib`). |
| `--dry-run` | Report what would be written, with the same `--json` result and the same failures as a real run, and write nothing. A failure only writing can reveal, such as a missing permission, still only shows in a real run. |

### `scaffold`

```bash
gantry scaffold [TOML] [--disciplines-into DIR] [--lib-dir DIR] [--dry-run]
```

Writes seed files that you own, then never touches them again. The executor and post-processing scripts go next to the TOML; move them afterwards if you want them elsewhere. A file that already exists is skipped and reported as such, never overwritten or deleted. To get a fresh copy of a seed, delete or rename yours and run `scaffold` again. Scaffold always writes every seed that is missing, so a seed you delete because you don't need it comes back on the next run.

| Option | Description |
|---|---|
| `--disciplines-into` | Directory for discipline stubs (default: `<toml-dir>/disciplines`). |
| `--lib-dir` | The `lib` directory produced by `gantry build` (default: `<toml-dir>/lib`). Set this when you built with `--out` or `--lib-name`. Scaffold fails without writing anything if this directory lacks a module the seeds import, e.g. because `build` hasn't been run or is out of date. |
| `--dry-run` | Report what would be written or skipped, with the same `--json` result and the same failures as a real run, and write nothing. A failure only writing can reveal, such as a missing permission, still only shows in a real run. In `--json` output, `status` says what a real run would do, and `invocation.params["dry-run"]` marks the run as a dry run. |

The seeds import `lib` and your disciplines by absolute paths, measured from the *import root*: going up from `lib/`, the first folder without an `__init__.py`. That's the same rule pytest and mypy use, and it doesn't depend on the directory you run `scaffold` from. The discipline stubs have to live under the import root, or `scaffold` stops before writing anything. An executor outside it is still written, but its imports only resolve when the import root is the `src/` folder of a project uv installs, so otherwise `scaffold` warns and suggests no command for it.

When it's done, `scaffold` prints the `uv run` command for each executor and post-processing script (`next_steps` in `--json` output), with paths relative to the directory you ran it from. Which one you get depends on your layout:

| Layout | Command |
|---|---|
| Executor directly in the import root, e.g. `mdo/` holding `lib/` and no `__init__.py` | `uv run mdo/execute_<scenario>.py`, by its path, so from any folder once you adjust the path |
| Executor deeper under the import root, with the import root at `src/` in a project uv installs (a `[build-system]` or `tool.uv.package = true` in `pyproject.toml`), e.g. `src/pkg/` | `uv run -m pkg.execute_<scenario>`, from any folder inside the project (`scaffold` adds `--project` when you ran it elsewhere) |
| Executor deeper under the import root anywhere else, e.g. `mdo/` holding an `__init__.py` | `uv run -m mdo.execute_<scenario>`, from the import root (`scaffold` adds a `cd` in a subshell when you ran it elsewhere) |

### `schema`

```bash
gantry schema [PATH]
```

Writes `schema/problem.schema.json` into `PATH` (default: the current directory). `init` and `build` already do this, so run it directly only to regenerate the schema alone.

### `diagram`

```bash
gantry diagram n2   [TOML] [--format pdf|png|svg] [--output-dir DIR]
gantry diagram xdsm [TOML] [--output-dir DIR]
```

Draws the coupling topology without touching your scaffold files. `n2` writes an interactive `n2.html` alongside a static file in the chosen format (default `pdf`) and requires at least two disciplines. `xdsm` writes `xdsm_<scenario>.html` for each top-level scenario. Output goes to `<toml-dir>/diagrams` by default.
