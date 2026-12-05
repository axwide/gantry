# Changelog

## [0.2.0](https://github.com/axwide/gantry/compare/v0.1.2...v0.2.0) (2026-12-05)


### ⚠ BREAKING CHANGES

* name generated files in snake_case and never overwrite scaffolds ([#50](https://github.com/axwide/gantry/issues/50))
* port to GEMSEO 7.0.0rc0 and remove gantry example ([#35](https://github.com/axwide/gantry/issues/35))

### Features

* name generated files in snake_case and never overwrite scaffolds ([#50](https://github.com/axwide/gantry/issues/50)) ([018264e](https://github.com/axwide/gantry/commit/018264e746f443177bf053273fe37655dd24c0b5))
* port to GEMSEO 7.0.0rc0 and remove gantry example ([#35](https://github.com/axwide/gantry/issues/35)) ([f8705c8](https://github.com/axwide/gantry/commit/f8705c89ca3417e28c67e8ff324a9f1a15a1b7c0))
* tag user-editable spots in scaffolds with TODO(gantry) ([#47](https://github.com/axwide/gantry/issues/47)) ([026adc7](https://github.com/axwide/gantry/commit/026adc7d8624fafcf0e3e427f45bd3bf73542c4d))


### Documentation

* Claude session guidance, branch names and a PR template ([#40](https://github.com/axwide/gantry/issues/40)) ([8c2bb97](https://github.com/axwide/gantry/commit/8c2bb9797261487f6d5d3f3ca2e02cfb11037219))

## [0.1.2](https://github.com/axwide/gantry/compare/v0.1.1...v0.1.2) (2026-11-26)


### Bug Fixes

* lint-clean generated code, formatted with ruff instead of black and isort ([#34](https://github.com/axwide/gantry/issues/34)) ([058ebb5](https://github.com/axwide/gantry/commit/058ebb5651756e1419899b04a6148d7e2a4e62ee))
* type-clean from_dict and cwd-independent import sorting in generated code ([#31](https://github.com/axwide/gantry/issues/31)) ([28e0a53](https://github.com/axwide/gantry/commit/28e0a53830cda0d225ac31b74627dd5fb4d79475))

## [0.1.1](https://github.com/axwide/gantry/compare/v0.1.0...v0.1.1) (2026-11-18)


### Python support

* support Python 3.13 only. `uv tool install` downloads 3.13 if it isn't installed. ([4688d47](https://github.com/axwide/gantry/commit/4688d47d695fed42a7b5e023259711a7003e2de8))

### Bug Fixes

* bump locked dependencies with open security alerts ([e28b36c](https://github.com/axwide/gantry/commit/e28b36cdf20eb743351255801a1165af5edc02d7))
* default the scaffold to algorithms in core GEMSEO ([bc17792](https://github.com/axwide/gantry/commit/bc17792e0c690320deee0f51379b3cc0d1443a0b))
* depend on gemseo instead of gemseo[all] ([5188c7e](https://github.com/axwide/gantry/commit/5188c7ea6182703a1afa40d7f63747eb58ab4a4e))
* narrow the watch key-reader excepts and inline the BLE001 noqa ([46535ec](https://github.com/axwide/gantry/commit/46535ecc8764212c381b6080f2b1173faad8776f))
* raise the typer floor to 0.16.0 ([c172068](https://github.com/axwide/gantry/commit/c1720689d202d74bc5dab430aa7e221fb68a42a9))
* report diagram failures in the CLI result instead of a traceback ([1c93af2](https://github.com/axwide/gantry/commit/1c93af27c2c54bb109af92fcc3a17d5c68459d6e))
