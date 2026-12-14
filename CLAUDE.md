# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**gemseo-gantry** is Python tooling that parses a problem-definition TOML file into an internal MDAO problem model and generates discipline glue code (stubs, IO dataclasses, grammars, design space, scenario scripts) for GEMSEO. TOML is the sole canonical input format.

- **Package manager:** `uv`
- **Git hosting CLI:** `gh` (GitHub)
- **Type checker:** `basedpyright`
- **Linter:** `ruff`

## Contributing conventions

Follow the contributor guide. All of it applies, including the docstring, lazy-import and idiomatic-by-default conventions and the branch/commit/PR workflow:

@CONTRIBUTING.md

When following "Idiomatic by default", apply minor divergences silently; flag the ones that touch intent or a requirement to the user.

## Design decisions

Settled design decisions are recorded as ADRs in `docs/adr/`. Read the relevant ones before changing behaviour they cover or proposing an alternative they already rejected. When work settles a new lasting decision, add an ADR in the same PR, as the contributor guide describes.

## Issues and planning

Issues, milestones and planning live in the private repository `axwide/gantry-internal`, not here. This repository's issue tracker is for outside reports. Read the issue there before starting on a task, and refer to it as `axwide/gantry-internal#<n>` from this repository, since a bare `#<n>` links to an unrelated number here.

## Branches for Claude sessions

Do new work on the `claude/...` branch the session gives you. It's exempt from the Conventional Branch naming rule in the contributor guide. If a task names an existing branch, such as an open PR's head, commit and push there instead. Never force-push, and never push to `main`.

Since the branch name doesn't carry the issue number, put the reference in the PR body: `Closes axwide/gantry-internal#<n>` when the PR solves the issue, so merging closes it, and `Refs axwide/gantry-internal#<n>` only for partial work that leaves the issue open.

## Pull request titles

Each PR is squash-merged with its title as the commit message, and release-please turns that commit into a line in the changelog. So write the title as that changelog line, and judge titles by it when reviewing a PR.

- Use a Conventional Commit, e.g. `feat!: remove scaffold --only, since a rerun already writes only the missing files`.
- Say what changed, matter-of-fact, for someone reading the changelog: the user-facing behaviour, not how it was built.
- No internal shorthand, issue numbers or branch names. A reader who never saw the PR should understand it.

Retitle a PR when its scope changes, so the title still describes the whole diff when it merges.

## CodeRabbit

CodeRabbit reviews PRs here, configured in `.coderabbit.yaml`. It doesn't review automatically (the repo is under its star threshold), so trigger a review with an `@coderabbitai review` PR comment. When its feedback shows a pattern that better instructions would fix, such as repeated noise on something that's intentional or a miss on one of our conventions, propose a change to `.coderabbit.yaml` (path instructions, path filters) instead of only answering the comment.

## Writing style

Write in a natural, direct human voice. Lead with the point. Use plain words,
varied sentence length, and contractions where natural. Avoid corporate jargon,
hype, filler, and formulaic transitions. Do not use em dashes, "delve,"
"in today's world," "it's important to note," or neat three-item lists.
Never invent facts, anecdotes, or personal experiences. Ask me for missing
information instead of guessing.

## CLI JSON Output

All `gantry` subcommands support `--json`, which emits a single-line JSON envelope (`CliResult` in `src/gemseo_gantry/cli/_result.py`) instead of Rich output. Always use `--json` when invoking gantry programmatically. Leave it off only when the goal is human-readable output.

## GEMSEO docs lookup

If the Context7 MCP is available, use it (`resolve-library-id` / `query-docs`) to check GEMSEO's documented API and idioms. It's indexed as `/gemseo/gemseo`. Otherwise use the GEMSEO docs site or the installed source, as described in the contributor guide.
