# Skills in this repository

- **`invoice-desk`**: Specific to this Harrowgate purchase-ledger demo repository (reading rules, hold/bank/note checks, routes, limits, and helper scripts).
- **Workflow skills (`agent-brief`, `model-bake-off`, `model-watch`, `prompt-injection-test`, `skill-tune-up`)**: Reusable Claude Code skills used across the build.
- **`skill-creator` (not vendored here)**: Anthropic's official skill-creator plugin is installed directly from Anthropic rather than kept in this repository. In an interactive Claude Code session, install it from Anthropic's official plugin marketplace:

  ```
  /plugin install skill-creator@claude-plugins-official
  ```

  If the official marketplace is not registered yet, add it first with `/plugin marketplace add anthropics/claude-plugins-official`.

  Source and documentation:
  - https://github.com/anthropics/skills/tree/main/skills/skill-creator
  - https://code.claude.com/docs/en/skills
