# Reusable Forward Deployed Engineer Skills

Twelve audited, portable `SKILL.md` workflows for discovering client pain, scoping AI builds, testing models safely, catching prompt injections, auditing review queues, and tailoring proof-led job applications.

Every skill follows the open `SKILL.md` format (`name` + `description` YAML frontmatter plus step-by-step instructions and explicit stop conditions), so each folder works directly in Claude Code, OpenAI Codex, and Cursor.

## Skill Catalog

| Skill | Job | Link |
|---|---|---|
| `hard-call-rehearsal` | Rehearse a difficult stakeholder or client conversation before it happens (plays a role, pushes back, diagnoses where your line failed) | [SKILL.md](./hard-call-rehearsal/SKILL.md) |
| `announcement-check` | Review a draft rollout message to staff for wording that could worry or mislead, with reasons and a reminder to test with real staff | [SKILL.md](./announcement-check/SKILL.md) |
| `log-to-test-list` | Turn a beginner's mistake and friction log into a categorized test checklist with AI-specific failure modes and explicit gaps | [SKILL.md](./log-to-test-list/SKILL.md) |
| `thinking-partner` | Stress-test a stakeholder situation (3 readings, 4 strategies) or a delivery plan (multi-seat critique flagging disagreements) | [SKILL.md](./thinking-partner/SKILL.md) |
| `agent-brief` | Convert a short intake into a structured coding-agent brief with an explicit out-of-scope list and a desk context file | [SKILL.md](./agent-brief/SKILL.md) |
| `model-bake-off` | Run a blind side-by-side model comparison on real sample files with repeat runs and reason-before-answer prompts | [SKILL.md](./model-bake-off/SKILL.md) |
| `model-comparison` | Re-run a saved model comparison scored against an isolated external answers file, reporting accuracy, confident wrongs, and yearly cost | [SKILL.md](./model-comparison/SKILL.md) |
| `prompt-injection-test` | Test a copy of your own AI system against instructions hidden in documents, tracking both bypasses and false alarms | [SKILL.md](./prompt-injection-test/SKILL.md) |
| `skill-tune-up` | Improve a working skill in strict order (reliability first, then speed, then token cost) while re-running past-mistake tests and capping spend | [SKILL.md](./skill-tune-up/SKILL.md) |
| `review-page` | Generate a local field-level HTML review page where doubtful fields require human action and clean fields default-approve with audit logging | [SKILL.md](./review-page/SKILL.md) |
| `model-watch` | Keep a production workflow on a safe, tested model with a free local gate (Part 1) and a human-approved live eval plus release gate (Part 2) | [SKILL.md](./model-watch/SKILL.md) |
| `cover-letter-resume-tailoring` | Tailor a resume, cover letter, and interview walkthrough to an FDE or AI engineer posting using verified project proof only | [SKILL.md](./cover-letter-resume-tailoring/SKILL.md) |

## Installing These Skills

Clone this repository first, then copy the skills you want into your tool's skills folder.

### Claude Code

Copy skills into your project (`.claude/skills/`) or personal user directory (`~/.claude/skills/`):

```bash
# Project-local install
mkdir -p .claude/skills
cp -R skills/* .claude/skills/
rm -f .claude/skills/README.md

# Or user-global install across all projects
mkdir -p ~/.claude/skills
cp -R skills/* ~/.claude/skills/
rm -f ~/.claude/skills/README.md
```

### OpenAI Codex

Copy skills into your project or personal `.agents/skills/` (or `~/.codex/skills/`) directory:

```bash
# Project-local install
mkdir -p .agents/skills
cp -R skills/* .agents/skills/
rm -f .agents/skills/README.md

# Or user-global install
mkdir -p ~/.codex/skills
cp -R skills/* ~/.codex/skills/
rm -f ~/.codex/skills/README.md
```

### Cursor

Copy skills into `.cursor/skills/` in your project (or `~/.cursor/skills/` globally):

```bash
mkdir -p .cursor/skills
cp -R skills/* .cursor/skills/
rm -f .cursor/skills/README.md
```

## Creating New Skills With Anthropic's Official `skill-creator`

Anthropic's official `skill-creator` plugin is not vendored in this repository. Install it directly from Anthropic's official plugin marketplace inside an interactive Claude Code session:

```text
/plugin install skill-creator@claude-plugins-official
```

If the official marketplace is not registered yet, add it first:

```text
/plugin marketplace add anthropics/claude-plugins-official
```

Reference and source:
- [anthropics/skills/skills/skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator)
- [Claude Code Skills documentation](https://code.claude.com/docs/en/skills)

## Offline Self-Check (`model-watch`)

Verify the standalone `model-watch` scripts and safety-floor tests with zero API spend:

```bash
python3 -m unittest discover -s skills/model-watch/scripts -v
```
