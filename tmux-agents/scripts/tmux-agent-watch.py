#!/usr/bin/env python3
"""Event-driven reactive wakeup watcher for tmux codex & tmux agy sessions.

Launch in the background (e.g., Antigravity `run_command` with
`WaitMsBeforeAsync=500, IsDaemon=false`). Exits 0 immediately when ANY watched
session:
  1. Creates or updates its signal/handoff file (.done / .blocked / HANDOFF-*.md),
  2. Hits an interactive trust or permission prompt in the TUI,
  3. Settles into an idle input prompt across consecutive checks, or
  4. Terminates / exits its tmux session.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

AGY_SPINNERS = set("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏⣯⣟⡿⢿⣻⣽⣾⣷◐◓◑◒")
INTERACTIVE_PATTERNS = (
    re.compile(r"Do you trust the contents of this project\?", re.I),
    re.compile(r"Yes,\s*I trust this folder", re.I),
    re.compile(r"Trust this folder\?|1\.\s*Trust and continue", re.I),
    re.compile(r"Would you like to run the following command\?", re.I),
    re.compile(r"Allow once|Allow for this session", re.I),
)


def capture_pane(session: str, lines: int = 45) -> str | None:
    res = subprocess.run(
        ["tmux", "capture-pane", "-pt", session, "-S", f"-{lines}"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return None
    return res.stdout


def classify_codex(pane: str) -> str:
    for pat in INTERACTIVE_PATTERNS:
        if pat.search(pane):
            return "prompt"
    non_empty = [ln for ln in pane.splitlines() if ln.strip()]
    tail = "\n".join(non_empty[-20:])
    if "• Working (" in tail or "• Waiting for background terminal (" in tail:
        return "busy"
    if "› " in tail or "Ask Codex to do anything" in tail:
        return "idle"
    return "busy"


def classify_agy(pane: str) -> str:
    for pat in INTERACTIVE_PATTERNS:
        if pat.search(pane):
            return "prompt"
    lines = [ln.rstrip() for ln in pane.splitlines() if ln.strip()]
    tail_lines = lines[-25:]
    rule_indices = [i for i, ln in enumerate(tail_lines) if ln.startswith("────────")]
    if len(rule_indices) >= 2:
        top_rule = rule_indices[-2]
        above = tail_lines[:top_rule]
        for ln in above[-16:]:
            stripped = ln.lstrip()
            if stripped and stripped[0] in AGY_SPINNERS:
                return "busy"
            if stripped.startswith("⎿"):
                return "busy"
        between = tail_lines[top_rule + 1 : rule_indices[-1]]
        if any(ln.strip() == ">" or ln.strip().startswith("> Auto mode:") for ln in between):
            return "idle"
    return "busy"


def parse_watch_spec(spec: str) -> dict:
    parts = spec.split(":", 2)
    if len(parts) < 2 or parts[1] not in ("codex", "agy"):
        raise ValueError(f"Invalid --watch spec '{spec}' (expected <session>:<codex|agy>[:<path1,path2>])")
    paths = [Path(p) for p in parts[2].split(",") if p.strip()] if len(parts) == 3 and parts[2] else []
    mtimes = {p: (p.stat().st_mtime if p.exists() else None) for p in paths}
    return {
        "session": parts[0],
        "kind": parts[1],
        "paths": paths,
        "initial_mtimes": mtimes,
        "idle_streak": 0,
        "seen_busy": False,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--watch",
        action="append",
        default=[],
        help="Watch target as <session>:<codex|agy>[:<comma_separated_signal_paths>]",
    )
    ap.add_argument(
        "--from-registry",
        action="store_true",
        help="Load active running watch targets from sibling tmux-agent-registry.py",
    )
    ap.add_argument("--interval", type=float, default=2.0, help="Poll interval in seconds (default: 2.0)")
    ap.add_argument("--idle-checks", type=int, default=4, help="Consecutive idle checks before firing (default: 4)")
    ap.add_argument("--timeout", type=float, default=7200.0, help="Safety max wait seconds (default: 7200)")
    args = ap.parse_args()

    watch_specs = list(args.watch)
    if args.from_registry:
        reg_cli = Path(__file__).resolve().with_name("tmux-agent-registry.py")
        out = subprocess.check_output([sys.executable, str(reg_cli), "watch-specs"], text=True)
        for ln in out.splitlines():
            if ln.strip() and ln.strip() not in watch_specs:
                watch_specs.append(ln.strip())
    if not watch_specs:
        print(json.dumps({"event": "NO_ACTIVE_SESSIONS_TO_WATCH"}), flush=True)
        return 0

    targets = [parse_watch_spec(s) for s in watch_specs]
    started = time.monotonic()

    while True:
        for t in targets:
            sess = t["session"]
            # 1. Explicit signal / handoff file check (instant trigger)
            for p in t["paths"]:
                cur_mtime = p.stat().st_mtime if p.exists() else None
                if cur_mtime is not None and cur_mtime != t["initial_mtimes"][p]:
                    pane = capture_pane(sess, 35) or "(session exited)"
                    emit_wakeup("SIGNAL_FILE", t, str(p), pane, targets)
                    return 0

            # 2. tmux session liveness + TUI state check
            pane = capture_pane(sess, 45)
            if pane is None:
                emit_wakeup("SESSION_EXITED", t, None, "(tmux session no longer exists)", targets)
                return 0

            state = classify_codex(pane) if t["kind"] == "codex" else classify_agy(pane)
            if state == "prompt":
                emit_wakeup("INTERACTIVE_PROMPT", t, None, pane, targets)
                return 0
            if state == "busy":
                t["seen_busy"] = True
                t["idle_streak"] = 0
            elif state == "idle":
                t["idle_streak"] += 1
                required_idle = max(args.idle_checks, 12) if t["paths"] else args.idle_checks
                if t["idle_streak"] >= required_idle:
                    emit_wakeup("SESSION_IDLE", t, None, pane, targets)
                    return 0

        if time.monotonic() - started >= args.timeout:
            print(json.dumps({"event": "TIMEOUT", "elapsed_s": round(time.monotonic() - started, 1)}), flush=True)
            return 0

        time.sleep(args.interval)


def emit_wakeup(reason: str, triggered: dict, signal_path: str | None, pane: str, all_targets: list[dict]) -> None:
    summary = {
        "event": reason,
        "session": triggered["session"],
        "kind": triggered["kind"],
        "signal_path": signal_path,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    print("=== TMUX_AGENT_WAKEUP ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if signal_path and Path(signal_path).is_file():
        print(f"--- Signal/Handoff Preview ({signal_path}) ---", flush=True)
        print(Path(signal_path).read_text(errors="replace")[:1500], flush=True)
    print(f"--- Pane Tail ({triggered['session']}) ---", flush=True)
    print("\n".join(pane.splitlines()[-30:]), flush=True)
    others = [x["session"] for x in all_targets if x["session"] != triggered["session"]]
    if others:
        print("--- Remaining Watched Sessions ---", flush=True)
        for o in others:
            op = capture_pane(o, 6)
            last_ln = op.splitlines()[-1] if op and op.splitlines() else "(exited)"
            print(f"  {o}: {last_ln[:140]}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
