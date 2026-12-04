# Feature Dev Kit

`tg-feature-dev-kit` installs two Spec Kit presets together:

- `tg-feature-delivery`: the feature delivery lifecycle (`specify`, `clarify`,
  `plan`, `tasks`, `implement`).
- `tg-agents-md-constitution`: a fixed constitution that defers project
  governance to the repository's `AGENTS.md` files.

Install and update it from a project root:

```sh
specify bundle install tg-feature-dev-kit
specify bundle update tg-feature-dev-kit
```

Both commands need the preset and bundle catalogs from
<https://github.com/MrPointer/feature-dev-kit> to be registered.
