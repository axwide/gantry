# Contributing to gemseo-gantry

Thanks for helping out. This guide explains how to set up a development environment, which checks a change has to pass, and the conventions the code follows.

## Development setup

The project uses [`uv`](https://docs.astral.sh/uv/) for environment and dependency management, and [`prek`](https://github.com/j178/prek) for git hooks.

```bash
uv sync                # create the virtual environment and install dev dependencies
uv run prek install    # install the pre-commit and commit-msg hooks
```

## Checks

Every change must pass the same checks CI runs:

```bash
uv run ruff check --extend-select I .   # lint (including import sorting)
uv run ruff format --check .            # formatting
uv run basedpyright src/                # type check
uv run pytest                           # tests (with a 90% coverage floor)
```

Add `-n auto --dist worksteal` to run the whole suite in parallel, as CI does. For a few quick tests, starting the workers costs more than it saves.

Tests are grouped by kind:

- `tests/unit/` mirrors `src/gemseo_gantry/` and holds fast, in-process tests: no subprocess and no optimization run. The pre-commit hook runs this folder.
- `tests/docs/` checks that `docs/` and the committed `schema/` match the code. Tests that read those files go here and nowhere else, because a PR that only changes docs runs just this folder in CI.
- `tests/integration/` drives the CLI through `CliRunner` and imports generated code in-process.
- `tests/e2e/` runs generated scripts in a subprocess and checks optimization results. These are the slow ones.
- `tests/property/` holds the Hypothesis property tests, and `tests/fixtures/` the problem TOMLs and solved examples they share.

The pre-commit hooks run file-hygiene checks (whitespace, TOML/YAML/JSON syntax, merge markers, large files, private keys), ruff, basedpyright and the unit and docs tests (`tests/unit/`, `tests/docs/`) on every commit. Generated-code output is covered by snapshot tests ([syrupy](https://github.com/syrupy-project/syrupy)); after an intentional change to a template, update the snapshots with `uv run pytest --snapshot-update` and review the diff.

## Conventions

### Docstrings

Use **Google style** docstrings for all Python modules, classes, and functions. ruff checks this (the `D` rules), except in tests, where a descriptive test name is enough.

### Lint and tool configuration

Every rule we select, ignore or exclude in a tool's config gets a comment saying why, right next to it. That goes for ruff rules, per-file ignores, hook excludes and the like. Months later nobody remembers why a rule is off, and an unexplained ignore is hard to remove safely. A rule we chose not to select is worth a comment too when someone is likely to wonder.

### Lazy imports

- **Internal modules:** use `lazy.attach` in the package's `__init__.py` (exposes submodules/symbols lazily via `__getattr__`).
- **External packages:** use `lazy.load("package")` at module level in the importing file.
- Never `lazy.load("pkg.subpkg")`. Loading a subpackage eagerly imports its parent.

### Idiomatic by default

Prefer a library's idiomatic, "with-the-grain" approach over a custom one, even if it slightly diverges from the original ask. Mention the divergence in the PR description when it touches intent or a requirement, or when our own idiom conflicts with the library's (we can change ours, not theirs).

For GEMSEO, check the [documented API](https://gemseo.readthedocs.io/) first, and fall back to the installed source (`uv run python -c "import gemseo; print(gemseo.__file__)"`) for version-exact or internal-API behaviour.

### Design decisions

Lasting design decisions are recorded as Architecture Decision Records in [`docs/adr/`](docs/adr/README.md). Read the ones that cover what you're changing first. Write a new ADR, in the same pull request, when your change settles a question that constrains later features or that someone is likely to propose undoing. To change a decision, add an ADR that supersedes the old one instead of editing it. Tool configuration choices don't need one; they get a comment next to the setting, as above.

### Code quality

Write for maintainability and refactorability. Assume some future change you can't predict yet will build on what you write now. Clear boundaries and well-named seams make that change cheap.

## Branches, commits and pull requests

- **Branches** follow the [Conventional Branch](https://conventional-branch.github.io/) naming convention, including the issue number when there is one, e.g. `feat/42-vector-objectives` or `fix/17-dry-run-output`. Branches made by Claude Code sessions keep their generated `claude/...` name instead, and reference the issue in the PR.
- **Commits** follow [Conventional Commits](https://www.conventionalcommits.org/) (enforced by the `commit-msg` hook), e.g. `feat: support vector objectives`.
- **Pull requests** are opened as **drafts** until the change is complete; CI runs once a PR is marked ready for review. It runs only `tests/docs/` when a PR changes nothing but docs and repository config; the list of those files is in `.github/workflows/ci.yml`. Issues and milestones are tracked in the private `axwide/gantry-internal` repository, so a PR can't join an issue's milestone. Reference the issue in the PR description instead: `Closes axwide/gantry-internal#<n>` when the PR solves it, so merging closes the issue, or `Refs axwide/gantry-internal#<n>` for partial work. The [PR template](.github/pull_request_template.md) has a line for it.

## Reporting bugs and vulnerabilities

Report bugs and feature requests as [GitHub issues](https://github.com/axwide/gantry/issues). Do **not** report security vulnerabilities in public issues; report them privately via the repository's [Security tab](https://github.com/axwide/gantry/security/advisories/new).
