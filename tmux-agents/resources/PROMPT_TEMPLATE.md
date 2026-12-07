# Task: <One-line summary>

## 1. Context & Strict Boundaries
- **Workdir & Branch**: `<workdir>` on branch `<feat/task-name>` (commit locally ONLY; **DO NOT** `git push`).
- **Allowed Files to Edit (Exclusive Whitelist)**:
  - `<path/to/file1>`
  - `<path/to/test_file1>`
- **Forbidden Paths & Operations**:
  - DO NOT edit any file outside the whitelist above (including global lockfiles or golden snapshots: `<list>`).
  - DO NOT invoke nested subagents, swarms, or additional `tmux` sessions.
  - **Local Memory & Compute Guardrail**: NEVER stage large datasets or build artifacts in `/tmp` (`tmpfs` RAM disk), and NEVER run multi-GB compute or full heavy integration benchmarks locally inside WSL/worker sessions. Offload heavy workloads to the designated remote scheduler or CI runner if required.
  - DO NOT touch production deployments, remote scheduler jobs, or shared datasets unless explicitly authorized in Scope below.

## 2. Shared Data Contract & Compatibility Rule
- **Contract Schema**:
  ```json
  {}
  ```
- **Compatibility**:
  - Backend: purely additive fields; preserve 100% of existing keys and semantics.
  - Frontend: consume new contract fields when present AND fall back gracefully to existing fields so standalone tests pass independently.

## 3. Implementation Requirements
1. ...
2. ...

## 4. Verification & Handoff Signals (Mandatory)
1. Run targeted automated tests and formatting/line-ending checks:
   - `<test_command_1>`
   - `<lint_or_line_ending_check>`
2. Stage ONLY whitelisted files and commit cleanly on `<feat/task-name>`.
3. Write a concise handoff receipt to `<handoff_md_path>` (commit SHA, changed files, test commands & pass counts, rollback notes).
4. Touch `<done_signal_path>` as the final step (or write `<blocked_signal_path>` with exact blocker details and STOP immediately if a hard gate fails).
