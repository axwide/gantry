# ADR-0003: No backward compatibility before 1.0

- Status: Accepted
- Date: 2026-12-05

## Context

gantry is young, its TOML format and generated layout are still moving, and it
has no users who depend on a stable interface. Compatibility code (deprecated
aliases, shims for older generated output, migration errors) would freeze
early mistakes and make each change slower.

## Decision

Until 1.0, gantry makes breaking changes freely. A breaking change is marked
with `feat!` or a `BREAKING CHANGE` footer, which release-please turns into a
version bump and a changelog entry. That is the only announcement.

We don't add deprecation periods, compatibility paths, special errors for
older gantry output, or guards against a `lib/` that `gantry build` didn't
write. Reviews shouldn't ask for them.

## Options considered

- **Deprecate before removing.** The usual practice for a library with users,
  but it doubles the code for every rename while there's nobody to protect.

## Consequences

- Renames and redesigns are cheap, so the format can settle on what works.
- Anyone using a pre-1.0 release must regenerate after upgrading and read the
  changelog.
- This ADR is to be superseded at 1.0 by a compatibility policy.

## References

- `.coderabbit.yaml` repeats this rule for reviews.
