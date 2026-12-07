# `tmux codex` & `tmux agy` Patterns, Pitfalls, and Recovery Reference

Detailed operational reference for [SKILL.md](../SKILL.md). Read on demand when diagnosing TUI state detection, worktree build setups, or cross-session recovery.

---

## 1. Engine Strengths & Task Assignment

- **`tmux codex` (`model_reasoning_effort="high"`)**:
  - Best suited for **backend core logic, algorithms, concurrency/memory state machines, strict Rust/Python data contracts, read-only cluster diagnostics, and multi-stage guarded cutovers**.
  - Prompt tip: Explicitly distinguish **hard domain/safety gates** (write `.blocked` and stop immediately) from **minor test-harness syntax fixes** (bounded self-repair allowed).
- **`tmux agy` (Antigravity CLI)**:
  - Best suited for **frontend UI/UX refactoring (HTML/CSS/SVG, interactive `<dialog>` flows, bilingual/theme polish), multi-file report layouts, and static documentation builds/deployments**.
- **Parallel Full-Stack Pairing**: Inspect the codebase in the coordinator session first, freeze the shared JSON contract, then dispatch **`tmux codex` for backend projections/contracts + `tmux agy` for frontend rendering/interactions** simultaneously.

---

## 2. Four Rules for Zero-Conflict Parallelism

1. **Persistent Native-Disk Git Worktrees**:
   - Whenever multiple workers edit tracked files concurrently, create a dedicated worktree per worker on persistent native Linux storage (`~/.cache/agent-worktrees/`):
     ```bash
     git worktree add ~/.cache/agent-worktrees/<repo>-<task> -b feat/<task> <base_commit>
     ```
   - Why `~/.cache/agent-worktrees/` instead of `/mnt/*` or `/tmp`?
     - Avoids slow cross-OS filesystem I/O on WSL `/mnt/c` or `/mnt/d`.
     - Avoids consuming WSL `tmpfs` RAM in `/tmp` and preserves uncommitted state across unexpected terminal or WSL restarts.
   - Symlink untracked `node_modules` read-only (`ln -sfn <main>/node_modules <wt>/node_modules` — never `cp -r` or `git add`); isolate Rust build caches via `CARGO_TARGET_DIR=~/.cache/cargo-<task>`.
   - Tasks restricted strictly to `.gitignore`d directories may run in the main checkout only if the prompt explicitly forbids touching tracked files.
2. **Mutually Exclusive File Whitelists**:
   - Every worker prompt lists **exact allowed files** and **forbidden paths/operations**. Workers must never overlap on edited files or spawn nested subagents/`tmux` sessions.
3. **Contract-First + Standalone Fallback**:
   - Backend workers add fields purely incrementally while preserving existing semantics; frontend workers prefer new fields and compute graceful fallbacks from legacy fields so both worktrees pass unit tests independently.
4. **Centralized Lockfile Recomputation & Push**:
   - Workers commit **only** to their local `feat/<task>` branch and never push to `origin/main` or edit shared lockfiles/golden manifests (`*.lock.json`, `*golden.json`, `SOURCE.json`). The coordinator merges branches in order, regenerates global locks once, runs full regression gates, and pushes.

---

## 3. Prompt Files, Launch Templates & TUI Pitfalls

### 3.1 File-Backed Prompts & Persistent Signals
- Always write worker instructions to a file (e.g., `~/.gemini/state/tmux-signals/PROMPT-<task>.md` or scratch directory) rather than interpolating multi-line markdown into a `tmux new-session "..."` string, where backticks and `$VAR` tokens get expanded or truncated by the outer shell.
- Remove stale `.done` / `.blocked` files (`rm -f`) before dispatching or re-dispatching a task, and require three exit artifacts at the end of every prompt:
  1. Handoff summary `~/.gemini/state/tmux-signals/HANDOFF-<task>.md` (commit SHA, modified files, test results, rollback notes).
  2. `touch ~/.gemini/state/tmux-signals/<task>.done` on clean completion.
  3. Write `~/.gemini/state/tmux-signals/<task>.blocked` with diagnostics and stop immediately if a hard gate fails.

### 3.2 Launch Commands & High-Frequency TUI Pitfalls
- **New `tmux codex` session** (add `-m <model>` when pinning a specific model):
  ```bash
  tmux new-session -d -s codex-<task> -c "<workdir>" \
    "bash -lc 'export PATH=\"\$HOME/.local/bin:\$PATH\"; codex -C \"<workdir>\" -c model_reasoning_effort=\"high\" --dangerously-bypass-approvals-and-sandbox \"Read <prompt_file> in full and execute the task.\"; exec bash'"
  ```
- **New `tmux agy` session**:
  ```bash
  tmux new-session -d -s agy-<task> -c "<workdir>" \
    "bash -lc 'export PATH=\"\$HOME/.local/bin:\$PATH\"; agy --dangerously-skip-permissions -i \"\$(cat <prompt_file>)\"; exec bash'"
  ```
- **First-run folder trust dialogs (`agy` and `codex`)**:
  - Launching either CLI in a freshly created Git worktree often pauses at `Do you trust the contents of this project?` (`agy`) or `Trust this folder? / 1. Trust and continue` (`codex`).
  - Always inspect the first screen 3–5 seconds after launch (`tmux capture-pane -pt <session> -S -20`); if prompted, send `tmux send-keys -t <session> Enter` and confirm the worker transitions to `busy`. (`tmux-agent-watch.py` also detects these prompts and emits `INTERACTIVE_PROMPT` immediately.)
- **Sending follow-up prompts without swallowed newlines**:
  - Modern TUIs enable bracketed paste heuristics; sending text and `Enter` together often leaves the prompt unsubmitted in the input box. Always send literal text (`-l`), pause 1 second, then send `Enter`:
    ```bash
    tmux send-keys -t <session> -l "Read <prompt_file> in full and execute..." && sleep 1 && tmux send-keys -t <session> Enter
    ```

---

## 4. Persistent Session Registry & Recovery

Session metadata is stored in `~/.gemini/state/tmux-sessions.json` with append-only lifecycle events in `~/.gemini/state/tmux-sessions-history.jsonl` (override directory via `TMUX_AGENTS_STATE_DIR`):

1. **Register on dispatch or resume (`register`)**:
   ```bash
   python3 <skill-dir>/scripts/tmux-agent-registry.py register <session> \
     --kind <codex|agy> \
     --role "<concise_role>" \
     --repo "<repo_path>" \
     --workdir "<workdir>" \
     --branch "feat/<task>" \
     --worktree \
     --prompt-file "<prompt_md>" \
     --handoff-file "$HOME/.gemini/state/tmux-signals/HANDOFF-<task>.md" \
     --done-signal "$HOME/.gemini/state/tmux-signals/<task>.done" \
     --blocked-signal "$HOME/.gemini/state/tmux-signals/<task>.blocked" \
     --status running
   ```
2. **Recover context across compaction or new conversations (`status` & `capture`)**:
   ```bash
   # Live check of tmux liveness, TUI state (busy/idle/prompt/exited), signals, and branch@HEAD;
   # --discover imports any unregistered live codex-*/agy-* sessions automatically
   python3 <skill-dir>/scripts/tmux-agent-registry.py status --discover

   # Include merged/cleaned/archived sessions
   python3 <skill-dir>/scripts/tmux-agent-registry.py status --all

   # Inspect metadata + last 60 pane lines for one session
   python3 <skill-dir>/scripts/tmux-agent-registry.py capture <session> -n 60
   ```
3. **Update lifecycle transitions (`mark`)**:
   ```bash
   python3 <skill-dir>/scripts/tmux-agent-registry.py mark <session> \
     --status <done|blocked|merged|idle|cleaned|archived> \
     --result-commit "<sha>" \
     --notes "<summary>"
   ```
4. **Deep transcript recovery (when output scrolls past tmux history)**:
   - `agy`: Full JSONL transcripts live under `~/.gemini/antigravity-cli/brain/<conv-id>/.system_generated/logs/transcript.jsonl` (resume interactive context with `agy -r`).
   - `codex`: Session logs live under `~/.codex/sessions/` (resume in place with `codex resume <uuid>`).

---

## 5. Four-Channel Reactive Wakeup (`tmux-agent-watch.py`)

Attach the watcher in the same turn after every dispatch or resume (`WaitMsBeforeAsync=500, IsDaemon=false`):

```bash
# Watch all active running sessions in the registry (recommended)
python3 <skill-dir>/scripts/tmux-agent-watch.py --from-registry

# Or specify explicit targets
python3 <skill-dir>/scripts/tmux-agent-watch.py \
  --watch "codex-<task>:codex:$HOME/.gemini/state/tmux-signals/<task>.done,<handoff_md>"
```

- **Wakeup channels**:
  1. `SIGNAL_FILE`: `.done`, `.blocked`, or `HANDOFF` file created or modified (`< 1s` latency).
  2. `INTERACTIVE_PROMPT`: Trust or command-approval dialog detected in the TUI.
  3. `SESSION_IDLE`: Debounced transition to an idle input prompt (uses a higher 12-check threshold when explicit signal files are configured so brief commentary pauses between tool calls do not cause false wakeups).
  4. `SESSION_EXITED`: `tmux` session terminated.
- **Multi-worker continuation**: After handling a wakeup from one session, mark it `done`/`blocked` in the registry and re-run `tmux-agent-watch.py --from-registry` until no `running` sessions remain.
