---
type: Component
title: "Aeion Packs"
description: "Declarative local bundles (aeion-pack/v1) unifying profile skills, sign-off mode, execution formulas (aeion-formula/v1), agent role guardrails and required repository checks."
status: stable
generated:
  by: aeion-template/4.6.7
  at: 2026-12-15
sources:
  - id: loader
    resource: ../../.claude/hooks/aeion_packs.py
    title: "Fail-closed stdlib pack and formula loader"
  - id: cli
    resource: ../../tools/aeion-pack
    title: "Pack inspection and validation CLI"
  - id: human-pack
    resource: ../../packs/human-dev/pack.toml
    title: "Canonical human-dev pack manifest"
  - id: factory-pack
    resource: ../../packs/autonomous-factory/pack.toml
    title: "Canonical autonomous-factory pack manifest"
  - id: tests
    resource: ../../tools/framework/tests/test_packs.py
    title: "Pack validation and fail-closed security tests"
---

# Aeion Packs (`aeion-pack/v1`)

## Intent

Replace scattered hardcoded profile lists, role contracts and workflow definitions with versioned,
declarative local bundles under `packs/<pack-id>/pack.toml`. Every pack is loaded purely from
local committed files (no remote registry, no runtime downloads) and fingerprinted with a stable
`pack_sha256` so orchestrators and CI can detect drift immediately.

## Data sources

| Source | Purpose |
| --- | --- |
| `packs/human-dev/pack.toml` | Canonical interactive development pack (`profile_alias = "human"`). |
| `packs/autonomous-factory/pack.toml` | Headless autonomous delivery pack (`profile_alias = "factory"`), bundling skills, role invariants and canonical `aeion-formula/v1` DAGs under `packs/autonomous-factory/formulas/`. |
| `.agents/skills/` | Native skills cross-checked against `skills.include` and `skills.exclude` during validation. |

## Inputs

- `tools/aeion-pack list [--json]`: list all valid packs under `packs/` with versions and `pack_sha256`.
- `tools/aeion-pack show <pack|human|factory> [--json]`: inspect a pack or profile alias in full.
- `tools/aeion-pack validate [--json]`: fail-closed validation of every pack, referenced formula DAG, native skill reference and required check path.
- `tools/aeion-pack status [--json]`: show active execution profile, resolved pack and `.aeion-template` marker.

## Outputs

- `aeion_packs.load_pack(root, pack_id)` returns the validated manifest, compiled formula metadata and deterministic `pack_sha256`, or raises `PackError`.
- `aeion_settings.skill_set(root, profile_name)` resolves `human`/`factory` to `human-dev`/`autonomous-factory` when `packs/` exists, falling back cleanly on legacy clones without `packs/` and failing closed to `human` if a pack is corrupted.

## Invariants

1. **Local-only & symlink-safe:** every pack and formula read walks directory components with `O_NOFOLLOW`, refuses `..` traversal, non-regular files and files larger than `64 KiB`.
2. **Fail-closed schema & DAG validation:** unknown `schema`, overlapping `skills.include`/`skills.exclude`, missing referenced formulas, dependency cycles or missing required gates reject the whole pack.
3. **Non-weakening security guardrails:** `roles.author` must enforce `can_push_main = false` and `can_merge = false`; `roles.reviewer` must enforce `read_only = true`; `roles.secops_sentinel` must enforce `read_only = true` and `tools = "none"`; `CRITICAL` formulas must require `wait_ci_green`, `check_sensitive_files`, read-only `codex:gpt-6.2-sol`, and zero-tool `secops-sentinel`.
4. **Backward compatibility:** `.aeion/settings.json` (`profile: "human" | "factory"`) and `AEION_PROFILE` keep identical behavior.

## Determinism

Pure stdlib Python (`tomllib`, `hashlib`, `os`). Identical committed bytes under `packs/<id>/` always produce the same validation verdict and `pack_sha256`.

## Acceptance checks

- `python3 tools/framework/tests/test_packs.py` passes all positive and negative security cases.
- `tools/aeion-pack validate` exits `0` in `tools/template-tests` and CI.

## Out of scope

- Fetching packs from remote registries or cloning external repositories at runtime.
- Allowing a repository pack to override host orchestrator security tiers or bypass passkey/TOTP gates.
