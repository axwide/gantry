# Changelog

## [0.2.0](https://github.com/axwide/gantry/compare/v0.1.2...v0.2.0) (2026-12-07)


### ⚠ BREAKING CHANGES

* scenarios take an objectives list to optimize several objectives at once, and generated constructors take one formulation_settings model ([#72](https://github.com/axwide/gantry/issues/72))
* generate the design space as a Python class instead of design_space.csv, and recognise every GEMSEO 7 variable type in the TOML, reporting the ones gantry cannot generate yet as unsupported ([#73](https://github.com/axwide/gantry/issues/73))
* make variable data_type and dimension optional, defaulting to a real scalar, and rename the float type to real ([#71](https://github.com/axwide/gantry/issues/71))
* rename the scaffolded loader script to postprocess_<scenario>.py and remove scaffold --executor-into ([#59](https://github.com/axwide/gantry/issues/59))
* make validate build the problem in GEMSEO and drop gantry's duplicate checks ([#54](https://github.com/axwide/gantry/issues/54))
* give CLI diagnostics stable error codes and always report failures, even with --quiet ([#60](https://github.com/axwide/gantry/issues/60))
* remove scaffold --only, since a rerun already writes only the missing files ([#63](https://github.com/axwide/gantry/issues/63))
* remove scaffold --runnable, so discipline stubs always raise NotImplementedError until filled in ([#57](https://github.com/axwide/gantry/issues/57))
* remove scenario_type from the problem definition ([#53](https://github.com/axwide/gantry/issues/53))
* derive scaffold's import root from __init__.py files and remove --import-root and --flat ([#51](https://github.com/axwide/gantry/issues/51))
* name generated files in snake_case and never overwrite scaffolds ([#50](https://github.com/axwide/gantry/issues/50))
* port to GEMSEO 7.0.0rc0 and remove gantry example ([#35](https://github.com/axwide/gantry/issues/35))

### Features

* add --dry-run to build and scaffold ([#61](https://github.com/axwide/gantry/issues/61)) ([5cdd7df](https://github.com/axwide/gantry/commit/5cdd7dfe5e42deb13c8dfccb98082c4898896cc4))
* add a _compute_jacobian stub to every scaffolded discipline ([#66](https://github.com/axwide/gantry/issues/66)) ([c3f5092](https://github.com/axwide/gantry/commit/c3f509225e32cdec7a65f42736886e2e15f1c406))
* add a --version option that prints the installed gantry version ([#58](https://github.com/axwide/gantry/issues/58)) ([50ca35c](https://github.com/axwide/gantry/commit/50ca35c4a2e80e57a784bafffa31a1ad6e7a81a1))
* derive scaffold's import root from __init__.py files and remove --import-root and --flat ([#51](https://github.com/axwide/gantry/issues/51)) ([0ba6edf](https://github.com/axwide/gantry/commit/0ba6edf07e420074eee726e4a0e9e7227ffcd307))
* generate the design space as a Python class instead of design_space.csv, and recognise every GEMSEO 7 variable type in the TOML, reporting the ones gantry cannot generate yet as unsupported ([#73](https://github.com/axwide/gantry/issues/73)) ([7942e04](https://github.com/axwide/gantry/commit/7942e0420a8feebd47bed2d6fd4793190c7bba7b))
* give CLI diagnostics stable error codes and always report failures, even with --quiet ([#60](https://github.com/axwide/gantry/issues/60)) ([c78beca](https://github.com/axwide/gantry/commit/c78beca317c35d87d0247b1e8458d00b7e59025a))
* make the scaffolded post-processing script plot the optimization history ([#64](https://github.com/axwide/gantry/issues/64)) ([1530d2d](https://github.com/axwide/gantry/commit/1530d2db337075d833173fea71cba0b70fd22011))
* make validate build the problem in GEMSEO and drop gantry's duplicate checks ([#54](https://github.com/axwide/gantry/issues/54)) ([5529b3f](https://github.com/axwide/gantry/commit/5529b3f0b4b58c123779000af9403c5efe8287f2))
* make variable data_type and dimension optional, defaulting to a real scalar, and rename the float type to real ([#71](https://github.com/axwide/gantry/issues/71)) ([87a836b](https://github.com/axwide/gantry/commit/87a836bfd2b4884d50c4230d71f5f3ee73c2b3e9))
* name generated files in snake_case and never overwrite scaffolds ([#50](https://github.com/axwide/gantry/issues/50)) ([018264e](https://github.com/axwide/gantry/commit/018264e746f443177bf053273fe37655dd24c0b5))
* port to GEMSEO 7.0.0rc0 and remove gantry example ([#35](https://github.com/axwide/gantry/issues/35)) ([f8705c8](https://github.com/axwide/gantry/commit/f8705c89ca3417e28c67e8ff324a9f1a15a1b7c0))
* remove scaffold --only, since a rerun already writes only the missing files ([#63](https://github.com/axwide/gantry/issues/63)) ([f356575](https://github.com/axwide/gantry/commit/f35657530a19e835ad408ddf24eaa0f5184c9726))
* remove scaffold --runnable, so discipline stubs always raise NotImplementedError until filled in ([#57](https://github.com/axwide/gantry/issues/57)) ([1639781](https://github.com/axwide/gantry/commit/16397815839d9f01aab87d47fcc78ab3b70a0cd9))
* remove scenario_type from the problem definition ([#53](https://github.com/axwide/gantry/issues/53)) ([8d648f2](https://github.com/axwide/gantry/commit/8d648f2c08d592d95c0c4538227b53627015f720))
* rename the scaffolded loader script to postprocess_&lt;scenario&gt;.py and remove scaffold --executor-into ([#59](https://github.com/axwide/gantry/issues/59)) ([5041a05](https://github.com/axwide/gantry/commit/5041a05ec6368dbc422aff6b6192b8c603501111))
* scenarios take an objectives list to optimize several objectives at once, and generated constructors take one formulation_settings model ([#72](https://github.com/axwide/gantry/issues/72)) ([39caa98](https://github.com/axwide/gantry/commit/39caa982e3d999317d2ee3e8a7cdbe5e8e8b2e02))
* tag user-editable spots in scaffolds with TODO(gantry) ([#47](https://github.com/axwide/gantry/issues/47)) ([026adc7](https://github.com/axwide/gantry/commit/026adc7d8624fafcf0e3e427f45bd3bf73542c4d))


### Bug Fixes

* reject variable names that break the generated grammar and IO classes ([#52](https://github.com/axwide/gantry/issues/52)) ([b70d4b7](https://github.com/axwide/gantry/commit/b70d4b710981b18d13400aa354d65cd43f28e47b))
* stop adding top-level-only constraints to bilevel sub-scenarios ([#56](https://github.com/axwide/gantry/issues/56)) ([399e182](https://github.com/axwide/gantry/commit/399e182cd98cbb2d7cd4b1ce31b34fa353189b31))


### Documentation

* Claude session guidance, branch names and a PR template ([#40](https://github.com/axwide/gantry/issues/40)) ([8c2bb97](https://github.com/axwide/gantry/commit/8c2bb9797261487f6d5d3f3ca2e02cfb11037219))
* link a PR that solves an issue with "Closes", so merging closes the issue ([#74](https://github.com/axwide/gantry/issues/74)) ([42ae799](https://github.com/axwide/gantry/commit/42ae799c65cfd63e43aceaedd550b353136571cb))
* require PR titles that read as changelog lines and have CodeRabbit check them ([#68](https://github.com/axwide/gantry/issues/68)) ([5c5d838](https://github.com/axwide/gantry/commit/5c5d838e2bc43d2932dd7b1f7b4e35498f4a3046))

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
