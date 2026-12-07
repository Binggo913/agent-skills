#!/usr/bin/env python3
"""Persistent registry, live status inspector, and history ledger for tmux codex/agy sessions.

State files (override directory via TMUX_AGENTS_STATE_DIR):
  - ~/.gemini/state/tmux-sessions.json          (current keyed registry of sessions)
  - ~/.gemini/state/tmux-sessions-history.jsonl (append-only lifecycle event log)
"""
from __future__ import annotations

import argparse
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

STATE_DIR = Path(os.environ.get("TMUX_AGENTS_STATE_DIR") or (Path.home() / ".gemini" / "state")).expanduser()
REGISTRY_FILE = STATE_DIR / "tmux-sessions.json"
HISTORY_FILE = STATE_DIR / "tmux-sessions-history.jsonl"
WATCHER_FILE = Path(__file__).resolve().with_name("tmux-agent-watch.py")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_watcher():
    spec = importlib.util.spec_from_file_location("tmux_agent_watch", str(WATCHER_FILE))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load sibling watcher module at {WATCHER_FILE}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_registry() -> dict:
    if not REGISTRY_FILE.is_file():
        return {"schema": "agy.tmux-session-registry.v1", "updated_at": now_iso(), "sessions": {}}
    return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))


def save_registry(data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = now_iso()
    tmp = REGISTRY_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(REGISTRY_FILE)


def append_history(event: str, session: str, payload: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    row = {"at": now_iso(), "event": event, "session": session, **payload}
    with HISTORY_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def live_tmux_sessions() -> dict[str, dict]:
    res = subprocess.run(
        ["tmux", "list-panes", "-a", "-F", "#{session_name}\t#{pane_pid}\t#{pane_current_path}\t#{session_created}"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return {}
    out = {}
    for ln in res.stdout.splitlines():
        parts = ln.split("\t")
        if len(parts) >= 3 and parts[0] not in out:
            out[parts[0]] = {
                "pane_pid": int(parts[1]) if parts[1].isdigit() else None,
                "pane_cwd": parts[2],
                "session_created": int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else None,
            }
    return out


def git_head_info(workdir: str | None) -> tuple[str | None, str | None]:
    if not workdir or not Path(workdir).is_dir():
        return None, None
    br = subprocess.run(["git", "-C", workdir, "branch", "--show-current"], capture_output=True, text=True)
    sha = subprocess.run(["git", "-C", workdir, "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return (
        br.stdout.strip() if br.returncode == 0 else None,
        sha.stdout.strip() if sha.returncode == 0 else None,
    )


def is_linked_worktree(workdir: str | None) -> bool:
    return bool(workdir and (Path(workdir) / ".git").is_file())


def inspect_live_state(entry: dict, live_map: dict, watcher) -> dict:
    sess = entry["session"]
    live_info = live_map.get(sess)
    tmux_alive = live_info is not None
    tui_state = "exited"
    if tmux_alive:
        pane = watcher.capture_pane(sess, 45)
        if pane is not None:
            fn = watcher.classify_codex if entry["kind"] == "codex" else watcher.classify_agy
            tui_state = fn(pane)
    done_sig = entry.get("done_signal")
    blocked_sig = entry.get("blocked_signal")
    handoff = entry.get("handoff_file")
    done_exists = bool(done_sig and Path(done_sig).exists())
    blocked_exists = bool(blocked_sig and Path(blocked_sig).exists())
    handoff_exists = bool(handoff and Path(handoff).is_file())
    branch, head_sha = git_head_info(entry.get("workdir") or (live_info or {}).get("pane_cwd"))
    return {
        "tmux_alive": tmux_alive,
        "tui_state": tui_state,
        "pane_pid": (live_info or {}).get("pane_pid"),
        "done_exists": done_exists,
        "blocked_exists": blocked_exists,
        "handoff_exists": handoff_exists,
        "live_branch": branch,
        "live_head": head_sha,
    }


def cmd_register(args: argparse.Namespace) -> int:
    reg = load_registry()
    sessions = reg.setdefault("sessions", {})
    prev = sessions.get(args.session, {})
    workdir = args.workdir or prev.get("workdir") or ""
    branch, head_sha = git_head_info(workdir)
    default_worktree = prev.get("is_worktree") if "is_worktree" in prev else is_linked_worktree(workdir)
    entry = {
        "session": args.session,
        "kind": args.kind,
        "role": args.role or prev.get("role") or "",
        "repo": args.repo or prev.get("repo") or "",
        "workdir": workdir,
        "branch": args.branch or branch or prev.get("branch") or "",
        "base_commit": args.base_commit or prev.get("base_commit") or head_sha or "",
        "is_worktree": bool(args.worktree if args.worktree is not None else default_worktree),
        "prompt_file": args.prompt_file or prev.get("prompt_file") or "",
        "handoff_file": args.handoff_file or prev.get("handoff_file") or "",
        "done_signal": args.done_signal or prev.get("done_signal") or "",
        "blocked_signal": args.blocked_signal or prev.get("blocked_signal") or "",
        "parent_conversation_id": args.parent_conversation
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        or prev.get("parent_conversation_id")
        or "",
        "status": args.status or prev.get("status") or "running",
        "result_commit": args.result_commit or prev.get("result_commit") or "",
        "notes": args.notes if args.notes is not None else prev.get("notes", ""),
        "created_at": prev.get("created_at") or now_iso(),
        "updated_at": now_iso(),
    }
    sessions[args.session] = entry
    save_registry(reg)
    append_history("register", args.session, entry)
    print(f"REGISTERED {args.session} ({entry['kind']}) status={entry['status']} workdir={entry['workdir']}")
    return 0


def cmd_mark(args: argparse.Namespace) -> int:
    reg = load_registry()
    sessions = reg.setdefault("sessions", {})
    if args.session not in sessions:
        print(f"Unknown session in registry: {args.session}", file=sys.stderr)
        return 1
    entry = sessions[args.session]
    entry["status"] = args.status
    if args.result_commit:
        entry["result_commit"] = args.result_commit
    if args.notes is not None:
        entry["notes"] = args.notes
    entry["updated_at"] = now_iso()
    save_registry(reg)
    append_history(
        "mark",
        args.session,
        {"status": args.status, "result_commit": entry.get("result_commit"), "notes": entry.get("notes")},
    )
    print(f"MARKED {args.session} -> status={args.status} commit={entry.get('result_commit') or '-'}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    reg = load_registry()
    sessions = reg.setdefault("sessions", {})
    live_map = live_tmux_sessions()
    watcher = load_watcher()

    if args.discover:
        discovered_any = False
        for sname, info in sorted(live_map.items()):
            if sname not in sessions and (sname.startswith("codex-") or sname.startswith("agy-")):
                kind = "codex" if sname.startswith("codex-") else "agy"
                cwd = info["pane_cwd"]
                br, sha = git_head_info(cwd)
                sessions[sname] = {
                    "session": sname,
                    "kind": kind,
                    "role": "(auto-discovered)",
                    "repo": cwd,
                    "workdir": cwd,
                    "branch": br or "",
                    "base_commit": sha or "",
                    "is_worktree": is_linked_worktree(cwd),
                    "prompt_file": "",
                    "handoff_file": "",
                    "done_signal": "",
                    "blocked_signal": "",
                    "parent_conversation_id": "",
                    "status": "discovered",
                    "result_commit": "",
                    "notes": "",
                    "created_at": now_iso(),
                    "updated_at": now_iso(),
                }
                discovered_any = True
        if discovered_any:
            save_registry(reg)

    rows = []
    for sname, entry in sorted(sessions.items()):
        live = inspect_live_state(entry, live_map, watcher)
        if not args.all and not live["tmux_alive"] and entry.get("status") in ("merged", "cleaned", "archived"):
            continue
        rows.append({**entry, "live": live})

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    if not rows:
        print("(no matching tmux sessions in registry)")
        return 0

    print(f"{'SESSION':24s} {'KIND':6s} {'REG_STATUS':11s} {'TUI':8s} {'SIGNALS':14s} {'BRANCH@HEAD':28s} {'ROLE'}")
    print("-" * 120)
    for r in rows:
        lv = r["live"]
        sigs = []
        if lv["done_exists"]:
            sigs.append("done")
        if lv["blocked_exists"]:
            sigs.append("BLOCKED")
        if lv["handoff_exists"]:
            sigs.append("handoff")
        sig_str = ",".join(sigs) if sigs else "-"
        br_head = f"{lv['live_branch'] or r.get('branch') or '-'}@{lv['live_head'] or '-'}"
        print(
            f"{r['session'][:24]:24s} {r['kind']:6s} {r.get('status','-'):11s} "
            f"{lv['tui_state']:8s} {sig_str:14s} {br_head[:28]:28s} {r.get('role','')}"
        )
    return 0


def cmd_watch_specs(args: argparse.Namespace) -> int:
    reg = load_registry()
    live_map = live_tmux_sessions()
    watcher = load_watcher()
    specs = []
    for sname, entry in sorted(reg.get("sessions", {}).items()):
        if entry.get("status") not in ("running", "busy"):
            continue
        live = inspect_live_state(entry, live_map, watcher)
        if not live["tmux_alive"]:
            continue
        paths = [p for p in (entry.get("done_signal"), entry.get("blocked_signal"), entry.get("handoff_file")) if p]
        spec = f"{sname}:{entry['kind']}" + (f":{','.join(paths)}" if paths else "")
        specs.append(spec)
    for sp in specs:
        print(sp)
    return 0


def cmd_capture(args: argparse.Namespace) -> int:
    reg = load_registry()
    entry = reg.get("sessions", {}).get(args.session)
    watcher = load_watcher()
    if entry:
        print(f"# Session: {args.session} ({entry['kind']}) | status={entry.get('status')} | workdir={entry.get('workdir')}")
        if entry.get("prompt_file"):
            print(f"# Prompt : {entry['prompt_file']}")
        if entry.get("handoff_file"):
            print(f"# Handoff: {entry['handoff_file']} (exists={Path(entry['handoff_file']).is_file()})")
    pane = watcher.capture_pane(args.session, args.lines)
    if pane is None:
        print("(tmux session not running)")
        return 1
    print(pane)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="Register or update a dispatched tmux session")
    p_reg.add_argument("session")
    p_reg.add_argument("--kind", choices=("codex", "agy"), required=True)
    p_reg.add_argument("--role", default="")
    p_reg.add_argument("--repo", default="")
    p_reg.add_argument("--workdir", default="")
    p_reg.add_argument("--branch", default="")
    p_reg.add_argument("--base-commit", default="")
    p_reg.add_argument("--worktree", action=argparse.BooleanOptionalAction, default=None)
    p_reg.add_argument("--prompt-file", default="")
    p_reg.add_argument("--handoff-file", default="")
    p_reg.add_argument("--done-signal", default="")
    p_reg.add_argument("--blocked-signal", default="")
    p_reg.add_argument("--parent-conversation", default="")
    p_reg.add_argument("--status", default="running")
    p_reg.add_argument("--result-commit", default="")
    p_reg.add_argument("--notes", default=None)
    p_reg.set_defaults(func=cmd_register)

    p_mark = sub.add_parser("mark", help="Update lifecycle status of a registered session")
    p_mark.add_argument("session")
    p_mark.add_argument("--status", choices=("running", "done", "blocked", "merged", "idle", "cleaned", "archived"), required=True)
    p_mark.add_argument("--result-commit", default="")
    p_mark.add_argument("--notes", default=None)
    p_mark.set_defaults(func=cmd_mark)

    p_st = sub.add_parser("status", help="List registered sessions with live tmux/signal status")
    p_st.add_argument("--discover", action="store_true", help="Auto-import live unregistered codex-*/agy-* sessions")
    p_st.add_argument("--all", action="store_true", help="Include merged/cleaned/archived sessions")
    p_st.add_argument("--json", action="store_true", help="Emit JSON")
    p_st.set_defaults(func=cmd_status)

    p_ws = sub.add_parser("watch-specs", help="Print --watch specs for all active running sessions")
    p_ws.set_defaults(func=cmd_watch_specs)

    p_cap = sub.add_parser("capture", help="Show metadata + recent tmux pane output for a session")
    p_cap.add_argument("session")
    p_cap.add_argument("-n", "--lines", type=int, default=50)
    p_cap.set_defaults(func=cmd_capture)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
