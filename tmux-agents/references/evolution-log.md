# `tmux-agents` Evolution Log

Chronological record of TUI edge cases, script fixes, and orchestration patterns distilled from production multi-agent workflows.

## v1.2.0 — 2026-12-07
- **Portable packaging & sibling script resolution**:
  - Updated `tmux-agent-registry.py` to resolve `tmux-agent-watch.py` relative to `Path(__file__).resolve()` instead of assuming a `~/.gemini/bin/` symlink, making the skill self-contained in any installation directory.
  - Added `TMUX_AGENTS_STATE_DIR` environment override (defaulting to `~/.gemini/state`) for isolated testing and custom environments.
  - Improved `--discover` worktree detection to inspect `.git` file links (`Path(cwd, ".git").is_file()`) rather than checking `/tmp/` path prefixes.
  - Unified documentation on persistent `~/.gemini/state/tmux-signals/` paths and added automated unit tests under `tests/`.

## v1.1.1 — 2026-12-04
- **Eliminate false `SESSION_IDLE` wakeups between Codex tool calls**:
  - When `codex` prints interim commentary between `exec_command` turns, the `• Working (...)` footer can disappear briefly for 3–5 seconds. `tmux-agent-watch.py` now raises the `SESSION_IDLE` debounce threshold to `max(idle_checks, 12)` (~24s at 2s interval) whenever explicit signal/handoff files are configured, while keeping `< 1s` wakeup latency on signal files and interactive prompts.

## v1.1.0 — 2026-12-04
- **Prevent WSL `tmpfs` OOM crashes & persist worktrees across restarts**:
  - Staging large test inputs or build caches in `/tmp` (`tmpfs` RAM disk) alongside memory-heavy local test suites can exhaust WSL memory during parallel runs. Migrated isolated worktrees to persistent Linux ext4 (`~/.cache/agent-worktrees/`) and signals/handoffs to `~/.gemini/state/tmux-signals/`, eliminating `tmpfs` pressure and preserving full recovery state across restarts (`codex resume` / `agy -r`).

## v1.0.1 — 2026-12-04
- **Codex folder-trust prompt detection & blank-line resilience**:
  - Added `Trust this folder? | 1. Trust and continue` detection to `INTERACTIVE_PATTERNS` for newly created Git worktrees, and stripped blank trailing lines before slicing the last 20 lines in `classify_codex`.

## v1.0.0 — 2026-12-04
- **Initial distillation**:
  - Standardized `codex` (backend/contracts/diagnostics) + `agy` (frontend/reports/docs) division of labor, four-rule zero-conflict worktree isolation, `agy` Braille spinner + `⎿` step-tree classification (`classify_agy`), two-step literal `tmux send-keys -l` submission, persistent session registry, and reactive wakeup watcher.
