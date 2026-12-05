# CLI reference

Every command that reads a problem definition takes an optional path to the TOML file; without one, it auto-detects a problem TOML in the current directory. Run `gantry <command> --help` for the full, current option list.

## Common options

| Option | Description |
|---|---|
| `--quiet`, `-q` | Suppress output when the command succeeds. Failures are still reported. |
| `--json`, `-j` | Emit a single-line, machine-readable JSON result envelope on stdout instead of rich output. Mutually exclusive with `--quiet`. |
| `--force`, `-f` | On write-once commands: overwrite existing files. |

## Errors in JSON output

A failed command exits with status 1, and its envelope has `"success": false` and one entry per problem in `errors`. Each entry has a stable `code` to branch on, a coarse `type`, and a human-readable `message` that may change wording between releases. Warnings use the same shape.

| `code` | `type` | When |
|---|---|---|
| `not_a_toml_file` | `usage` | The path given isn't a `.toml` file. |
| `no_toml_found` | `usage` | No path given and no TOML in the current directory. |
| `ambiguous_toml` | `usage` | No path given and several TOMLs in the current directory. |
| `toml_not_found` | `file_not_found` | The TOML path doesn't exist. |
| `toml_syntax` | `syntax` | The file isn't valid TOML. |
| `toml_structure` | `structural` | The TOML doesn't match the problem-definition schema. |
| `toml_semantic` | `semantic` | The problem is inconsistent, for example two disciplines computing the same output. |
| `validation_warning` | `validation` | A validation warning (in `warnings`, never `errors`). |
| `invalid_lib_name` | `usage` | `build --lib-name` isn't a valid Python package name. |
| `target_exists` | `usage` | A write-once command would overwrite a file; pass `--force`. |
| `unknown_artifact` | `usage` | `scaffold --only` names an unknown artifact. |
| `runnable_without_disciplines` | `usage` | `scaffold --runnable` without disciplines in `--only`. |
| `lib_not_found` | `usage` | `scaffold` can't find the built `lib/` package. |
| `scaffold_path_conflict` | `usage` | `scaffold` output paths clash. |
| `n2_too_few_disciplines` | `usage` | `diagram n2` on a problem with fewer than two disciplines. |
| `xdsm_no_scenarios` | `usage` | `diagram xdsm` on a problem with no scenarios. |
| `internal` | `internal` | Anything unexpected. Please report it. |

Structural and semantic errors currently arrive as one entry each, with every problem in the message.

## Commands

| Command | Overwrite semantics | What it does |
|---|---|---|
| [`init`](#init) | write-once | Create a starter problem definition and its JSON Schema. |
| [`validate`](#validate) | read-only | Parse and cross-validate the problem. |
| [`build`](#build) | **destructive** | Validate, then (re)build the disposable `lib/` package. |
| [`scaffold`](#scaffold) | **write-once** | Write user-owned discipline, executor, and loader seeds. |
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

Runs structural and semantic validation and reports any errors and warnings. `--watch`/`-w` re-validates on every save (q/Esc to stop).

### `build`

```bash
gantry build [TOML] [--out DIR] [--lib-name NAME] [--flat]
```

Validates, then rebuilds the generated package. Only the generated package directory is ever wiped.

| Option | Description |
|---|---|
| `--out`, `-o` | Directory to generate into (default: the TOML's directory). |
| `--lib-name` | Name of the generated lib package directory (default: `lib`). |
| `--flat` | Use when generating directly into a source root (e.g. `src/`). Prevents a spurious `__init__.py` that breaks type-checker import resolution. |

### `scaffold`

```bash
gantry scaffold [TOML] [--disciplines-into DIR] [--executor-into DIR] [--lib-dir DIR] [--import-root DIR] [--only ARTIFACTS] [--runnable]
```

Writes seed files that you own. Existing files are skipped unless `--force` is given.

| Option | Description |
|---|---|
| `--disciplines-into` | Directory for discipline stubs (default: `<toml-dir>/disciplines`). |
| `--executor-into` | Directory for the scenario executor (default: the TOML's directory). |
| `--lib-dir` | The `lib` directory produced by `gantry build` (default: `<toml-dir>/lib`). Set this when you built with `--out` or `--lib-name`. Scaffold fails without writing anything if this directory lacks a module the seeds import, e.g. because `build` hasn't been run or is out of date. |
| `--import-root` | The `sys.path` root used to compute the absolute import paths baked into the seeds (default: the current directory). |
| `--only` | Generate only some artifacts: `d`/`disciplines`, `e`/`executor`, `l`/`loader`. Repeat or comma-separate, e.g. `--only d,e`. |
| `--runnable` | Generate discipline stubs that return placeholder outputs, so the executor runs end to end before any physics is written. |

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

Draws the coupling topology without touching your scaffold files. `n2` writes an interactive `n2.html` alongside a static file in the chosen format (default `pdf`) and requires at least two disciplines. Output goes to `<toml-dir>/diagrams` by default.
