# ADR-0001: Record design decisions as ADRs

- Status: Accepted
- Date: 2026-12-14

## Context

gantry has settled a number of design questions that keep resurfacing: what it
is allowed to generate, how much of GEMSEO it hides, what happens to files a
user has edited. The reasoning for each lived in an issue thread, a pull
request discussion or a review bot's configuration. None of those are places a
new contributor reads before proposing a change, and several of those threads
are in a private tracker. So the same proposals came back, and each time the
reasoning had to be dug up again.

## Decision

We record each lasting design decision as an Architecture Decision Record in
`docs/adr/`, one Markdown file per decision, named `NNNN-short-title.md` with a
four-digit number. Numbers go up in order and are never reused.
[`README.md`](README.md) lists every ADR with its status, and a test fails if
one is missing from the list. New ADRs start from [`template.md`](template.md).

An ADR is written when a choice constrains future features or is likely to be
proposed for undoing. It lands in the same pull request as the change it
records. Choices about tool configuration, such as an ignored lint rule, stay
as a comment next to that configuration instead.

A decision that changes gets a new ADR. The old one keeps its text, and its
status becomes "Superseded by ADR-NNNN".

ADRs record what was decided and why. The discussion stays in issues and pull
requests, user-facing explanations stay in the rest of `docs/`, and code
comments keep explaining the local why.

## Options considered

- **Keep decisions in issues and pull requests.** They hold the discussion,
  but they close, get long, and the conclusion is hard to find. Several are in
  a private tracker that outside contributors can't open.
- **One design document.** Easier to read start to finish, but it invites
  rewriting history when a decision changes, and it grows without bound.
- **A tool such as adr-tools.** Adds a dependency for what a template and a
  test already cover.

## Consequences

- Reviewers, human or not, can point to an ADR instead of re-arguing a case.
  CodeRabbit reads `docs/adr/` as part of its code guidelines.
- Writing an ADR is one more step in pull requests that settle a design
  question.
- Earlier decisions need to be backfilled to be useful, which is a one-off
  cost.

## References

- axwide/gantry-internal#81
