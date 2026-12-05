# CLI reference

Every command that reads a problem definition takes an optional path to the TOML file; without one, it auto-detects a problem TOML in the current directory. Run `gantry <command> --help` for the full, current option list.

`gantry --version` prints `gantry <version>` and exits. It has no `--json` form.

## Common options

| Option | Description |
|---|---|
| `--quiet`, `-q` | Suppress output. |
| `--json`, `-j` | Emit a single-line, machine-readable JSON result envelope on stdout instead of rich output. Mutually exclusive with `--quiet`. |
| `--force`, `-f` | On `init` and `schema`: overwrite existing files. `scaffold` has no such option. |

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
gantry build [TOML] [--out DIR] [--lib-name NAME]
```

Validates, then rebuilds the generated package. Only the generated package directory is ever wiped, and `build` writes no `__init__.py` outside it: whether the folder holding `lib/` is a package is up to you.

| Option | Description |
|---|---|
| `--out`, `-o` | Directory to generate into (default: the TOML's directory). |
| `--lib-name` | Name of the generated lib package directory (default: `lib`). |

### `scaffold`

```bash
gantry scaffold [TOML] [--disciplines-into DIR] [--executor-into DIR] [--lib-dir DIR] [--only ARTIFACTS] [--runnable]
```

Writes seed files that you own, then never touches them again. A file that already exists is skipped and reported as such, never overwritten or deleted. To get a fresh copy of a seed, delete or rename yours and run `scaffold` again.

| Option | Description |
|---|---|
| `--disciplines-into` | Directory for discipline stubs (default: `<toml-dir>/disciplines`). |
| `--executor-into` | Directory for the scenario executor (default: the TOML's directory). |
| `--lib-dir` | The `lib` directory produced by `gantry build` (default: `<toml-dir>/lib`). Set this when you built with `--out` or `--lib-name`. Scaffold fails without writing anything if this directory lacks a module the seeds import, e.g. because `build` hasn't been run or is out of date. |
| `--only` | Generate only some artifacts: `d`/`disciplines`, `e`/`executor`, `l`/`loader`. Repeat or comma-separate, e.g. `--only d,e`. |
| `--runnable` | Generate discipline stubs that return placeholder outputs, so the executor runs end to end before any physics is written. |

The seeds import `lib` and your disciplines by absolute paths, measured from the *import root*: going up from `lib/`, the first folder without an `__init__.py`. That's the same rule pytest and mypy use, and it doesn't depend on the directory you run `scaffold` from. The discipline stubs have to live under the import root, or `scaffold` stops before writing anything. An executor outside it is still written, but its imports only resolve when the import root is the `src/` folder of a project uv installs, so otherwise `scaffold` warns and suggests no command for it.

When it's done, `scaffold` prints the `uv run` command for each executor and loader (`next_steps` in `--json` output), with paths relative to the directory you ran it from. Which one you get depends on your layout:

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

Draws the coupling topology without touching your scaffold files. `n2` writes an interactive `n2.html` alongside a static file in the chosen format (default `pdf`) and requires at least two disciplines. Output goes to `<toml-dir>/diagrams` by default.
