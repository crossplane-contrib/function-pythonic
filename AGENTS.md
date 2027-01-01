# AGENTS.md

This file provides guidance to AI coding agents working with code in this repository.

## Commands

Managed with `uv`; tasks are defined with poethepoet in `pyproject.toml`.

- `uv run poe generate-protoc` — **required before tests or builds on a fresh checkout.** `src/crossplane/pythonic/proto/v1/run_function_pb2*` are generated from `run_function.proto` and gitignored.
- `uv run poe test` — full suite, stops on first failure, coverage to `reports/`.
- Single test: `uv run pytest tests/test_fn.py -k <case-stem>` (parametrized ids are the YAML file stems, e.g. `-k conditions`).
- `uv run ruff format` / `uv run ruff check` — CI runs `ruff format --diff` and `ruff check`; both must pass.
- Local render: `uv run function-pythonic render xr.yaml composition.yaml` (the second arg may instead be a `module.Class` path; `--kube-context` pulls required resources/connections from a live cluster). Each `examples/*/render.sh` runs this; `examples/run-all.sh` runs them all.

- `uv run --group docs poe docs-build` — build the documentation site into `site/`; fails on broken links. `docs-serve` previews it.

## Commits

Sign off every commit with `git commit -s`. To sign off a commit you already made, run `git commit --amend -s --no-edit`. The DCO check fails a pull request when a commit has no `Signed-off-by` line with the name and email of its author or committer.

## Documentation site

`docs/` is the only source of user documentation; `README.md` is a short introduction that links to it. `zensical.toml` holds the navigation. `.github/workflows/ci.yaml` builds the site on every run and deploys it to GitHub Pages only on a release, when it runs with a `version`. In `docs/` and `README.md`, the function package is `xpkg.crossplane.io/crossplane-contrib/function-pythonic:LOCAL`, and a release replaces `LOCAL` with the version it releases. Embed code and output from `examples/` and `tests/examples-cli/` with `--8<--` instead of copying it, so the tests check what the site shows. `tests/test_docs.py` checks the remaining code blocks and the embedded command line help.

## Test layout

- `tests/test_fn.py` — each `tests/fn_cases/*.yaml` holds a `request` and the expected `response` delta; the harness merges them over a default request/response and calls `FunctionRunner.RunFunction` directly.
- `tests/test_examples.py` — renders every `examples/**/xr.yaml` (with sibling `composition.yaml`, `observed.yaml`, `resources.yaml`) and compares against `tests/examples/<path>.yaml`. Regenerate expected output with `PYTEST_GENERATE_EXPECTED=true uv run pytest tests/test_examples.py`, then review the diff. A `tests/examples/<name>.python-path` file adds example dirs to `sys.path` for that render.
- `tests/test_protobuf_messages.py` compiles `tests/protobuf/pytest.proto` at test time.
- `verification/test_value_model.py` — Hypothesis model check of `protobuf.Value` list/map bookkeeping (unknowns, cached children, `len`, `append`); runs in `poe test` with fixed sequences and alone via `uv run poe verify-value-model`; `.github/workflows/value-model.yaml` runs it daily with `VALUE_MODEL_RANDOM=true` and 20000 random sequences. See `.claude/skills/protobuf-value-model/SKILL.md`.

## Architecture

The function is a gRPC server (`grpc.py`) wrapping `function.FunctionRunner`. CLI entry is `main.py`, which registers subcommands `grpc`, `render`, and `version`.

Request flow in `FunctionRunner.run_function`:
1. The step input `composite` is either an inline script (contains a newline → `exec`'d, must define exactly one `BaseComposite` subclass) or a dotted `module.Class` path imported via `importlib`. Classes are cached in `self.clazzes` keyed by that string; `invalidate_module` clears entries when package sources change. `inlined` input instead reads the script from the XR's `spec.<inlined>`. No observed composite means it runs as a Crossplane Operation.
2. Per-step iteration state is kept in the response context under `_pythonic[<step>]` (step defaults to a hash of the script).
3. `compose()` runs (sync or async). If it requested required resources/schemas, the function returns early so Crossplane can supply them; otherwise it processes Usages, then unknowns, then auto-ready.

Key modules:
- `protobuf.py` — the "pythonic" layer: `Message`/`MapMessage`/`RepeatedMessage`/`Value` wrap protobuf messages and `google.protobuf.Struct` so attribute access auto-creates paths. `Value` lives in `_protobuf_value.py`, and `FieldMessage`, `TypeProtobuf`, `ProtobufValue`, `append` and the unknown sentinel live in `_protobuf_base.py`. Neither imports `protobuf.py` at load time (`Value.__format__` imports `_formatObject` when called), so `protobuf.py` can import and re-export them; import them from `protobuf`. Reading a field that does not exist yet yields an *unknown* value rather than raising; this is the basis of automatic dependency ordering. Wrapper truthiness means *present*, not *true* (a stored `false`/`0`/`""` is truthy), and converting a wrapper with `bool()`/`int()`/`float()`/`str()` or an f-string erases unknowns (e.g. `int(unknown)` is `0`), which silently bypasses dependency tracking: assign wrappers directly, and test flags with `== True`/`== False`. See "Truthiness and conversions" in `docs/protobuf.md`.
- `composite.py` — the user-facing API (`BaseComposite`, `Resources`/`Resource`, `Requireds`, `Schemas`, `Conditions`, `Results`, connections, TTL, ready). See `docs/composite.md` and `docs/protobuf.md`. The `__bool__` of `RequiredResources`, `Schema`, `Credential`, `Credentials`, `Resources`, `Conditions` and the connection returns the truthiness of the wrapper it holds, so it means *present*. `get_requireds` and `get_schemas` rely on this to tell a requirement that Crossplane supplied empty from one it has not supplied. Do not change any of them to a `len()` test. `test_truthiness_means_present` in `tests/test_composite.py` checks each class.
- `function.py` `process_unknowns` — composed resources containing unknown values are withheld from desired state until their inputs exist; if an already-created resource becomes unknown, behavior follows `unknownsFatal` (per-resource `None` inherits the composite's; the composite defaults to `False`, i.e. fall back to observed values). `process_usages` generates Crossplane Usage resources; their `replayDeletion` follows `usagesReplayDeletion` (per-resource `None` inherits the composite's, which defaults to the `--usages-replay-deletion` option, `True`).
- `auto_ready.py` — readiness heuristics used when a resource's `ready` isn't set explicitly.
- `packages.py` — optional kopf operator (`packages` extra) that watches labelled ConfigMaps/Secrets/EnvironmentConfigs/Compositions (`function-pythonic.package` label), writes their python sources into a packages dir on `sys.path`, and invalidates cached classes.
- `render.py` — local equivalent of `crossplane render`. Per pipeline step it re-runs the function (up to 5 rounds) while it keeps requesting new required resources/schemas, mirroring Crossplane's requirements loop; live lookups go through `kr8s`.

`--crossplane-v1` switches behaviors for Crossplane v1 (e.g. connection details handling); tests opt in via `v1: true` in fn_case YAML.

## Upstream auto-ready parity

`auto_ready.py` mirrors the checks in [function-auto-ready](https://github.com/crossplane-contrib/function-auto-ready). When you change `auto_ready.py`, or are asked to check it against upstream, compare it with the current upstream `main`:

1. Clone upstream outside this repository. `init()` in `healthchecks/registry.go` lists the kinds it registers; each needs a `Check` subclass with the same `apiVersion` and kind.
2. Compare each kind's logic with its `healthchecks/<kind>.go`, including missing fields, empty lists and zero values. A wrapper's truthiness means *present*, so test a list with `len()`.
3. Add a case to `tests/test_auto_ready.yaml` for each difference you fix.

Known differences, which are not bugs to fix unless asked:

- The RBAC kinds (`Role`, `RoleBinding`, `ClusterRole`, `ClusterRoleBinding`) are always ready here; upstream has no check for them.
- When a kind's own check fails, upstream still marks the resource ready if it has a `Ready: True` condition; here the kind's check is final. This affects running Pods with `restartPolicy` `OnFailure` or `Never`.
- For `HorizontalPodAutoscaler` and `Job`, a failure condition always wins here; upstream uses whichever deciding condition is listed first.
- Upstream's alpha CEL health check customizations are not implemented; set `ready` on the resource instead.

## Packaging

`package/crossplane.yaml` and `package/input-definition.yaml` define the xpkg; `Dockerfile` installs the dependencies, with the `packages` and `pip-install` extras, at the versions in `uv.lock`, then installs `dist/*.whl` without dependencies (so run `uv build` first); the entrypoint is `function-pythonic grpc` on port 9443. CI rewrites the `pyproject.toml` version at build time — leave it at `0.0.0`.
