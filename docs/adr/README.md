# Architecture decision records

Each file here records one design decision: the context, what we decided, the
alternatives we rejected and what follows from it. Read the relevant ones
before changing behaviour they cover. To change a decision, write a new ADR
that supersedes it rather than editing the old one.

[ADR-0001](0001-record-design-decisions-as-adrs.md) explains the format. Start
a new one from [`template.md`](template.md), taking the next free number.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-record-design-decisions-as-adrs.md) | Record design decisions as ADRs | Accepted |
| [0002](0002-generate-plumbing-not-projects.md) | gantry generates problem plumbing, never project scaffolding | Accepted |
| [0003](0003-no-backward-compatibility-before-1-0.md) | No backward compatibility before 1.0 | Accepted |
| [0004](0004-users-keep-gemseos-workflow.md) | Users write disciplines the plain GEMSEO way | Accepted |
| [0005](0005-the-toml-owns-discipline-io.md) | The TOML declares discipline inputs and outputs | Accepted |
| [0006](0006-gemseo-settings-stay-in-user-code.md) | GEMSEO settings stay in user code | Accepted |
| [0007](0007-build-is-disposable-scaffold-is-write-once.md) | `build` is disposable, `scaffold` is write-once | Accepted |
| [0008](0008-generated-names.md) | Generated names come from one word split | Accepted |
| [0009](0009-forbidden-names-come-from-the-templates.md) | Forbidden variable names come from the generated code | Accepted |
| [0010](0010-import-root-from-init-files.md) | The import root comes from the `__init__.py` chain | Accepted |
| [0011](0011-validation-leans-on-gemseo.md) | Validation leans on GEMSEO's own checks | Accepted |
| [0012](0012-cli-failures-and-diagnostic-codes.md) | CLI failures are always reported, with stable codes | Accepted |
| [0013](0013-multiple-objectives-via-native-add-objective.md) | Multiple objectives use GEMSEO's `add_objective` | Accepted |
| [0014](0014-finite-differences-by-default.md) | Gradients default to finite differences per discipline | Accepted |
| [0015](0015-several-top-level-scenarios.md) | A problem can hold several top-level scenarios, each with its own executor | Accepted |
| [0016](0016-variables-are-always-declared.md) | Every variable is declared, and a name is enough | Accepted |
| [0017](0017-sample-scenarios-without-an-objective.md) | A scenario without an objective is sampled | Accepted |
