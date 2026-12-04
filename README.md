# Feature Dev Kit

[Spec Kit](https://github.com/github/spec-kit) presets for feature
development, published as one bundle. They add a workflow that follows how
engineers deliver a feature, with coding agents doing the work that does not
need a human.

## Why this exists

Spec Kit gives a flow of spec, plan, tasks, and implement. This kit builds on
that flow to mimic real-world engineering work:

- Define the feature.
- Ground a plan in the real repository, then design it.
- Review the plan.
- Break it into work packages (called packets) and review those too.
- Implement the packets and integrate the results.

Agents do whatever they can do in this process, and more of it can move to
agents over time. A human stays on top of the major decisions and handles only
the parts that need a human. These are product intent, accepting the design,
and authorizing implementation. The kit gates those parts because design
decisions and code changes that land without a human seeing them are the risky
moments when agents do most of the work.

In practice, this means:

- The human owns product intent and design decisions.
- Planning starts from the real repository. The plan is written only after
  the agent has recorded what the code actually looks like.
- Independent reviewers, each starting with a fresh context, check the plan and
  the task package.
- The human approves explicitly at two points:
  - Design Acceptance: the human accepts the reviewed plan (`plan.md`) before
    task planning starts.
  - Implementation Authorization: the human approves the reviewed task package
    (`tasks.md` and its packets) before any code changes.
- Implementation is delegated to workers. Each worker uses its own branch and
  worktree (a separate checkout of the repository), and its work is integrated
  as one commit per packet (one unit of work from the task package).

The kit is provider-neutral. Tracked files name model tiers and skills, not
concrete models or tools. Your coding integration decides which workers and
models fill those tiers.

A second, smaller need is covered by `tg-agents-md-constitution`. It lets a
project keep following its own `AGENTS.md` rules instead of a separate Spec Kit
constitution.

This is a personal workflow. It is also meant as a starting point that others
can copy and adapt.

## Packages

| Package | Kind | What it does |
|---------|------|--------------|
| `tg-feature-dev-kit` | Bundle | Installs and updates both presets below together. |
| `tg-feature-delivery` | Preset | Feature delivery lifecycle: `specify`, `clarify`, `plan`, `tasks`, `implement`. See [its README](presets/tg-feature-delivery/README.md) and [architecture](docs/architecture.md). |
| `tg-agents-md-constitution` | Preset | Fixed constitution that defers project governance to `AGENTS.md`. See [its README](presets/tg-agents-md-constitution/README.md). |

## Register the catalogs

Spec Kit finds the bundle and its presets through two catalogs published on
this repository's `main` branch. Register both once per machine.

`~/.specify/preset-catalogs.yml`:

```yaml
catalogs:
  - name: feature-dev-kit
    url: https://raw.githubusercontent.com/MrPointer/feature-dev-kit/main/catalogs/preset-catalog.json
    priority: 1
    install_allowed: true
```

`~/.specify/bundle-catalogs.yml`:

```yaml
catalogs:
  - id: feature-dev-kit
    url: https://raw.githubusercontent.com/MrPointer/feature-dev-kit/main/catalogs/bundle-catalog.json
    priority: 1
    install_policy: install-allowed
```

The user-level preset catalog file replaces Spec Kit's built-in preset catalogs.
Add them to the same file if you also install other presets. The bundle catalog
file adds to Spec Kit's built-in bundle catalogs.

## Install, update, and roll back

From a project root:

```sh
specify bundle install tg-feature-dev-kit
specify bundle update tg-feature-dev-kit
```

Commit the installed files under `.specify/` and the generated integration
commands. To roll back an update, revert the project commit that applied it.

To install an older release, point the catalog URLs at its tag instead of
`main`, for example `.../feature-dev-kit/v0.1.0/catalogs/...`.

## How the workflow runs

The lifecycle has five phases: `specify`, `clarify`, `plan`, `tasks`, and
`implement`. `clarify` runs only when the Feature Definition is still Draft.

```mermaid
flowchart TD
    specify["specify"] -->|Draft| clarify["clarify"]
    specify -->|Ready| plan["plan + independent reviews"]
    clarify --> plan
    plan --> gate1{{"Design Acceptance"}}
    gate1 --> tasks["tasks + independent reviews"]
    tasks --> gate2{{"Implementation Authorization"}}
    gate2 --> implement["implement"]
```

- `specify` writes `spec.md`, the Feature Definition. This is the description
  of what the feature should do, and the only source of product intent.
  `clarify` asks the human one question at a time until it is Ready.
- `plan` checks the repository first, then writes `plan.md`, the only
  normative plan. It also generates `plan-overview.md`, a shorter view for the
  human to read. Two reviewers check the plan, and a third checks that the
  overview matches it. The human then records Design Acceptance in `plan.md`.
- `tasks` writes `tasks.md`, an index, and a `subplans/` directory with one
  packet per unit of work. Two reviewers check the package. The human then
  records Implementation Authorization in `tasks.md`. No code changes happen
  before this.
- `implement` runs each packet in its own branch and worktree. The coordinator
  integrates the results in dependency order, one commit per packet. It keeps
  `progress.md`, a local file that records runtime evidence.

Review findings never change the design on their own. The phase applies
wording, formatting, and citation fixes directly. Every other finding is a
proposal that takes effect only after the human accepts it.

Creating `progress.md` locks the feature. After that, the planning artifacts
are immutable, with two narrow exceptions for approved amendments.

The human gates follow what still needs a human today. This set may shrink as
more of the work moves to agents. For more detail, see the
[architecture](docs/architecture.md) and the
[`tg-feature-delivery` README](presets/tg-feature-delivery/README.md).

## Versions and releases

Each preset keeps its own version. The bundle has its own version and pins one
version of each preset.

- A pull request that changes a preset's shipped files bumps that preset's
  version, updates its pin in `bundle/bundle.yml`, and bumps the bundle version
  at least as much as the largest preset bump.
- Files under a preset's `tests/` are not shipped and need no bump.
- After bumping, regenerate the catalogs with `uv run scripts/release.py catalogs`
  and commit them in the same pull request.

CI rejects a pull request whose catalogs are stale, whose pins disagree with the
presets, or whose versions did not move with a shipped change. Merging a version
bump publishes the release: a workflow tags `v<bundle version>`, rebuilds the
archives, verifies their checksums against the catalogs, and uploads them.

Archives are built reproducibly, so the checksums committed in a pull request
match the published files.
