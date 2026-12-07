import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
REGISTRY_CLI = SCRIPTS_DIR / "tmux-agent-registry.py"
WATCH_CLI = SCRIPTS_DIR / "tmux-agent-watch.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TmuxAgentsClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.watch = load_module("tmux_agent_watch", WATCH_CLI)
        cls.reg = load_module("tmux_agent_registry", REGISTRY_CLI)

    def test_codex_classification_states(self):
        self.assertEqual(
            self.watch.classify_codex("Trust this folder?\n1. Trust and continue\n\n\n"),
            "prompt",
        )
        self.assertEqual(
            self.watch.classify_codex("Running tests...\n• Working (14s • esc to interrupt)\n\n\n"),
            "busy",
        )
        self.assertEqual(
            self.watch.classify_codex("Done.\n› Ask Codex to do anything\n\n\n"),
            "idle",
        )

    def test_agy_classification_states(self):
        self.assertEqual(
            self.watch.classify_agy("Do you trust the contents of this project?\n"),
            "prompt",
        )
        busy_spinner_pane = "\n".join(
            [
                "⠋ Thinking...",
                "  ⎿  Read file src/app.ts",
                "────────────────────────",
                ">",
                "────────────────────────",
            ]
        )
        self.assertEqual(self.watch.classify_agy(busy_spinner_pane), "busy")

        idle_pane = "\n".join(
            [
                "Completed UI update.",
                "────────────────────────",
                "> Auto mode: enabled",
                "────────────────────────",
            ]
        )
        self.assertEqual(self.watch.classify_agy(idle_pane), "idle")

    def test_parse_watch_spec_and_worktree_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            sig = Path(tmp) / "task.done"
            sig.write_text("ok\n", encoding="utf-8")
            parsed = self.watch.parse_watch_spec(f"codex-demo:codex:{sig}")
            self.assertEqual(parsed["session"], "codex-demo")
            self.assertEqual(parsed["kind"], "codex")
            self.assertIsNotNone(parsed["initial_mtimes"][sig])

            wt_dir = Path(tmp) / "linked-wt"
            wt_dir.mkdir()
            (wt_dir / ".git").write_text("gitdir: /repo/.git/worktrees/linked-wt\n", encoding="utf-8")
            self.assertTrue(self.reg.is_linked_worktree(str(wt_dir)))
            self.assertFalse(self.reg.is_linked_worktree(tmp))

    def test_registry_cli_lifecycle_isolated_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "TMUX_AGENTS_STATE_DIR": tmp}
            done_sig = str(Path(tmp) / "api.done")

            res_reg = subprocess.run(
                [
                    sys.executable,
                    str(REGISTRY_CLI),
                    "register",
                    "codex-unit-test-nonexistent",
                    "--kind",
                    "codex",
                    "--role",
                    "API contract worker",
                    "--workdir",
                    tmp,
                    "--done-signal",
                    done_sig,
                    "--status",
                    "running",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("REGISTERED codex-unit-test-nonexistent", res_reg.stdout)

            Path(done_sig).write_text("", encoding="utf-8")
            res_st = subprocess.run(
                [sys.executable, str(REGISTRY_CLI), "status", "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            rows = json.loads(res_st.stdout)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["session"], "codex-unit-test-nonexistent")
            self.assertTrue(rows[0]["live"]["done_exists"])

            subprocess.run(
                [
                    sys.executable,
                    str(REGISTRY_CLI),
                    "mark",
                    "codex-unit-test-nonexistent",
                    "--status",
                    "cleaned",
                    "--result-commit",
                    "abc1234",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )

            # Cleaned dead sessions are hidden by default and visible with --all
            res_default = subprocess.run(
                [sys.executable, str(REGISTRY_CLI), "status", "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(res_default.stdout), [])

            res_all = subprocess.run(
                [sys.executable, str(REGISTRY_CLI), "status", "--all", "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            all_rows = json.loads(res_all.stdout)
            self.assertEqual(all_rows[0]["status"], "cleaned")
            self.assertEqual(all_rows[0]["result_commit"], "abc1234")


if __name__ == "__main__":
    unittest.main()
