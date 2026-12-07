# agent-skills

[English](README.md) | [简体中文](README.zh-CN.md)

A curated collection of self-contained, task-focused [Agent Skills](https://agentskills.io/specification) for coding agents (Codex, Antigravity, Claude Code, and compatible clients). Each skill pairs a concise `SKILL.md` entrypoint with on-demand references, executable helper scripts, and automated tests.

## Skills

| Skill | Platform | Description |
|---|---|---|
| [`termius-vault`](termius-vault/SKILL.md) | Windows + WSL | Migrate SSH hosts and linked keys bidirectionally between Termius Desktop and OpenSSH `.ssh` directories, export vault JSON, and inspect host-to-key bindings. |
| [`tmux-agents`](tmux-agents/SKILL.md) | Linux / WSL | Orchestrate parallel `tmux codex` and `tmux agy` worker sessions using isolated Git worktrees, a persistent session registry, and sub-second reactive wakeup. |

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/Binggo913/agent-skills.git "$HOME/agent-skills"
   ```
2. Register the skill directory you want in your agent's skills folder (symlink recommended so `git pull` updates it in place, or copy the directory if symlinks are unsupported):
   ```bash
   # Replace <skill> (e.g., tmux-agents or termius-vault) and pick your agent's skill path:
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.codex/skills/<skill>"          # Codex CLI
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.gemini/config/skills/<skill>"  # Antigravity CLI
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.claude/skills/<skill>"         # Claude Code
   ln -s "$HOME/agent-skills/<skill>" "<repo>/.agents/skills/<skill>"        # Project-scoped
   ```
3. Pull updates at any time:
   ```bash
   git -C "$HOME/agent-skills" pull --ff-only
   ```

Each skill manages its own runtime requirements—installing one skill does not impose dependencies on others. Check the chosen skill's `SKILL.md` before use.

## Repository Layout

Each top-level skill directory is independent and follows progressive disclosure:

- `SKILL.md` — Required entrypoint: scope, workflow routing, and safety boundaries.
- `scripts/` — Executable CLI helpers invoked by the agent or directly by the user.
- `references/` & `resources/` — Detailed manuals, schemas, and prompt templates loaded only when needed.
- `tests/` — Self-contained unit tests for the skill's scripts and parsers.

## License

MIT — see [LICENSE](LICENSE).
