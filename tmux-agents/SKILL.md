---
name: tmux-agents
description: >-
  Orchestrate, monitor, resume, and merge parallel `tmux codex` and `tmux agy`
  worker sessions using isolated Git worktrees, a persistent session registry,
  and sub-second reactive wakeup. Activate this skill whenever dispatching,
  inspecting, resuming, or cleaning up `tmux codex` or `tmux agy` sessions, or
  when active `tmux` worker sessions exist in the registry.
license: MIT
compatibility: >-
  Requires Linux or WSL, Python 3.10+, git, tmux, and at least one supported
  worker CLI (`codex` or `agy`) on PATH. Reactive background wakeup integrates
  with agents that notify on background command exit (e.g., Antigravity).
metadata:
  platform: linux
  category: orchestration
---

# `tmux-agents` — Parallel `tmux codex` & `tmux agy` Orchestration

Coordinate parallel `tmux codex` and `tmux agy` worker sessions without merge conflicts or wasted polling turns. This skill standardizes **engine assignment, isolated Git worktrees, persistent session tracking, four-channel reactive wakeup, and gated branch integration**.

Read [references/pitfalls-and-patterns.md](./references/pitfalls-and-patterns.md) when troubleshooting TUI edge cases, worktree builds, or session recovery.

## Components

- **Scripts** (run from this skill directory or via `<skill-dir>/scripts/...`):
  - [tmux-agent-registry.py](./scripts/tmux-agent-registry.py) — Persistent session ledger and live TUI/Git inspector (`~/.gemini/state/tmux-sessions.json` and `tmux-sessions-history.jsonl`, overridable via `TMUX_AGENTS_STATE_DIR`).
  - [tmux-agent-watch.py](./scripts/tmux-agent-watch.py) — Event-driven watcher that exits `0` immediately on completion signals, interactive prompts, debounced idle transitions, or session exit.
- **Templates & References**:
  - [PROMPT_TEMPLATE.md](./resources/PROMPT_TEMPLATE.md) — Worker task prompt template with file whitelists, shared contracts, and signal conventions.
  - [pitfalls-and-patterns.md](./references/pitfalls-and-patterns.md) — Field-tested patterns for TUI prompts, literal key injection, native-disk worktrees, and lockfile reconciliation.
  - [evolution-log.md](./references/evolution-log.md) — Skill distillation history and regression notes.

---

## Five-Step Workflow

### Step 1: Audit Active Sessions & Select Engines

1. Inspect existing live and historical sessions before creating new ones to avoid duplicate workers or directory collisions:
   ```bash
   python3 <skill-dir>/scripts/tmux-agent-registry.py status --discover
   ```
2. Match each task to the stronger CLI engine (details in [pitfalls-and-patterns.md](./references/pitfalls-and-patterns.md)):
   - **`tmux codex`** (high reasoning effort): Backend core logic, algorithms, concurrency/state machines, strict Rust/Python data contracts, read-only diagnostics, and guarded cutovers.
   - **`tmux agy`**: Frontend UI/UX, HTML/CSS/SVG components, interactive dialogs, bilingual/theme polish, multi-file report layouts, and documentation site builds.

### Step 2: Create Isolated Worktrees & Mutually Exclusive Prompts

1. **Isolate concurrent code edits in persistent Linux Git worktrees** (place worktrees on native ext4 such as `~/.cache/agent-worktrees/` to avoid slow WSL `/mnt/*` mounts and volatile RAM-backed `/tmp` `tmpfs`):
   ```bash
   mkdir -p ~/.cache/agent-worktrees ~/.gemini/state/tmux-signals
   git worktree add ~/.cache/agent-worktrees/<repo>-<task> -b feat/<task> <base_commit>
   ```
   - Symlink untracked `node_modules` read-only (`ln -sfn`) for frontend tasks; set an isolated `CARGO_TARGET_DIR=~/.cache/cargo-<task>` for Rust builds.
   - **Local Memory Guardrail**: Never stage large datasets in `/tmp` (`tmpfs`) or run multi-GB compute workloads locally across parallel workers; offload heavy native jobs to a remote scheduler or CI runner.
2. Write the task specification to a file using [PROMPT_TEMPLATE.md](./resources/PROMPT_TEMPLATE.md) (never inline multi-line prompts directly inside double-quoted `tmux` shell strings):
   - Define an **exclusive file whitelist** and explicit **forbidden paths** (zero file overlap across concurrent workers; forbid nested subagent/tmux spawning).
   - When running backend and frontend workers in parallel, embed the shared JSON schema: **backend changes must be purely additive; frontend code must include standalone fallback logic** so both worktrees pass tests independently.
   - Instruct workers to **commit only to their local `feat/<task>` branch** without pushing to the remote main branch or regenerating global lockfiles/golden snapshots.
   - Direct handoff receipts and completion signals to `~/.gemini/state/tmux-signals/` (`HANDOFF-<task>.md`, `<task>.done`, `<task>.blocked`) so state survives terminal restarts.

### Step 3: Launch Workers, Clear Trust Prompts & Register

1. **Start detached sessions** (inject `PATH` explicitly and append `; exec bash` so panes stay inspectable if the CLI exits):
   - **`tmux codex`**:
     ```bash
     tmux new-session -d -s codex-<task> -c "<workdir>" \
       "bash -lc 'export PATH=\"\$HOME/.local/bin:\$PATH\"; codex -C \"<workdir>\" -c model_reasoning_effort=\"high\" --dangerously-bypass-approvals-and-sandbox \"Read <prompt_file> in full and execute the task.\"; exec bash'"
     ```
   - **`tmux agy`**:
     ```bash
     tmux new-session -d -s agy-<task> -c "<workdir>" \
       "bash -lc 'export PATH=\"\$HOME/.local/bin:\$PATH\"; agy --dangerously-skip-permissions -i \"\$(cat <prompt_file>)\"; exec bash'"
     ```
   - *Follow-up input to a running TUI*: Send literal text and `Enter` as **two separate commands separated by `sleep 1`** so paste mode does not swallow the newline:
     ```bash
     tmux send-keys -t <session> -l "Read <prompt_file> in full and execute the task." && sleep 1 && tmux send-keys -t <session> Enter
     ```
2. **Clear first-run workspace trust prompts**: Wait 3–5 seconds after launching in a new worktree and run `tmux capture-pane -pt <session> -S -20`. If `Do you trust the contents of this project?` or `Trust this folder?` appears, send `tmux send-keys -t <session> Enter` and verify execution starts.
3. **Register the session immediately**:
   ```bash
   python3 <skill-dir>/scripts/tmux-agent-registry.py register <session> \
     --kind <codex|agy> --role "<concise_role>" --repo "<repo_path>" \
     --workdir "<workdir>" --branch "feat/<task>" --worktree \
     --prompt-file "<prompt_md>" \
     --handoff-file "$HOME/.gemini/state/tmux-signals/HANDOFF-<task>.md" \
     --done-signal "$HOME/.gemini/state/tmux-signals/<task>.done" \
     --blocked-signal "$HOME/.gemini/state/tmux-signals/<task>.blocked" \
     --status running
   ```

### Step 4: Attach Reactive Wakeup Watcher in the Same Turn

Never dispatch a worker without attaching the watcher in the same turn (e.g., `WaitMsBeforeAsync=500, IsDaemon=false`):

```bash
python3 <skill-dir>/scripts/tmux-agent-watch.py --from-registry
```

- Exits `0` with a structured wakeup summary as soon as **any** watched session: (1) writes/updates its `.done`, `.blocked`, or `HANDOFF` file, (2) hits an interactive trust/permission prompt, (3) settles into an `idle` prompt after debounce checks, or (4) exits `tmux`.
- **Multi-session loop**: When one worker triggers a wakeup, inspect its handoff, update its status (`tmux-agent-registry.py mark <session> --status done --result-commit <sha>`), and immediately re-launch `tmux-agent-watch.py --from-registry` for the remaining `running` sessions.

### Step 5: Merge, Recompute Global Locks & Clean Up

1. Once parallel feature branches finish, merge them sequentially in the main repository, **recompute any global contract locks or golden snapshots once**, run the full test suite, and push if requested.
2. Remove temporary worktrees and merged branches (`git worktree remove <workdir>` and `git branch -d feat/<task>`), then record cleanup in the ledger:
   ```bash
   python3 <skill-dir>/scripts/tmux-agent-registry.py mark <session> --status cleaned
   ```

---

## Continuous Maintenance

When new TUI layouts, wakeup false positives, or merge edge cases emerge:
1. Keep `SKILL.md` concise; place detailed patterns and diagnostics in [pitfalls-and-patterns.md](./references/pitfalls-and-patterns.md).
2. Run unit tests (`python3 -m unittest discover -s <skill-dir>/tests -v`) and verify `tmux-agent-registry.py status` after any script change.
3. Record root causes and fixes in [evolution-log.md](./references/evolution-log.md).
