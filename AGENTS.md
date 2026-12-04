# Feature Dev Kit

This repository publishes Spec Kit presets and the bundle that pins them. Read
[README.md](README.md) for the package list, versioning rules, and release flow.

## Layout

- `presets/<id>/`: one directory per preset; the directory name equals the
  preset id. Everything except `tests/` ships in the release archive.
- `bundle/`: `bundle.yml` pins every preset by exact version.
- `catalogs/`: generated preset and bundle catalogs. Never edit them by hand.
- `scripts/release.py`: builds reproducible archives and writes the catalogs.
- `docs/architecture.md`: architecture of the `tg-feature-delivery` workflow.

## Rules

- Every pull request that changes shipped preset files bumps that preset, its
  pin, and the bundle version, then runs `uv run scripts/release.py catalogs`.
  Pull requests that change nothing shipped keep all versions unchanged.
- Choose the bump size by the change: breaking, feature, or fix. The bundle bump
  is at least the largest preset bump.
- Installed presets reference their own files through
  `.specify/presets/<id>/...`. Keep those paths in sync with the preset id.
- Never rewrite a published tag, release asset, or catalog entry. Fix forward
  with a new version.

## Checks

```sh
uv run scripts/release.py check --base origin/main
python3 presets/tg-agents-md-constitution/tests/test_harness.py
```

Try unreleased preset changes in a scratch project with
`specify preset add --dev <clone>/presets/<id>`.
