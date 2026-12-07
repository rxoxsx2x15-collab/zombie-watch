import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import graveyard_shift as zw


def dead_pid() -> int:
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


def user_entry(text="do the thing"):
    return {"type": "user", "message": {"role": "user", "content": text}}


def assistant_entry(text="working on it"):
    return {"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "text", "text": text}]}}


LIMIT_ENTRY = assistant_entry("You've hit your 5-hour limit · resets 9pm (Asia/Tokyo)")


class ZombieWatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / ".claude" / "sessions").mkdir(parents=True)
        (self.home / ".claude" / "projects" / "proj").mkdir(parents=True)
        self.env = mock.patch.dict(os.environ, {"GRAVEYARD_SHIFT_HOME": str(self.home)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def add_session(self, pid, sid, entries, status="idle"):
        now_ms = int(time.time() * 1000)
        data = {"pid": pid, "sessionId": sid, "cwd": "/tmp/work", "status": status,
                "startedAt": now_ms, "statusUpdatedAt": now_ms, "updatedAt": now_ms,
                "version": "2.1.333", "kind": "interactive"}
        (self.home / ".claude" / "sessions" / f"{pid}.json").write_text(json.dumps(data))
        lines = "\n".join(json.dumps(e) for e in entries)
        (self.home / ".claude" / "projects" / "proj" / f"{sid}.jsonl").write_text(lines + "\n")

    # (a) live + limit-stopped tail -> detected
    def test_detects_zombie(self):
        self.add_session(os.getpid(), "s-zombie", [user_entry(), assistant_entry(), LIMIT_ENTRY])
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(len(zombies), 1)
        self.assertEqual(zombies[0]["sessionId"], "s-zombie")
        self.assertEqual(zombies[0]["resets"], "9pm")

    # (b) live + normal working transcript -> not detected
    def test_normal_session_not_detected(self):
        self.add_session(os.getpid(), "s-normal", [user_entry(), assistant_entry(), user_entry("thanks")])
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(zombies, [])

    # user replied after the limit stop -> not a zombie
    def test_user_reply_after_limit_not_detected(self):
        self.add_session(os.getpid(), "s-replied", [user_entry(), LIMIT_ENTRY, user_entry("continue please")])
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(zombies, [])

    # busy status -> not a zombie even with a limit entry in the tail
    def test_busy_session_not_detected(self):
        self.add_session(os.getpid(), "s-busy", [user_entry(), LIMIT_ENTRY], status="busy")
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(zombies, [])

    # (c) dead pid + limit tail -> ignored entirely
    def test_dead_pid_ignored(self):
        self.add_session(dead_pid(), "s-dead", [user_entry(), LIMIT_ENTRY])
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(zombies, [])

    # (d) malformed session file -> loud problem, main() exits 2
    def test_malformed_session_fails_loud(self):
        (self.home / ".claude" / "sessions" / "broken.json").write_text(json.dumps({"pid": 123}))
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertTrue(problems)
        self.assertEqual(zw.main(["--check"]), 2)

    # missing registry dir -> problem, exit 2 (never a false all-clear)
    def test_missing_registry_fails_loud(self):
        with mock.patch.dict(os.environ, {"GRAVEYARD_SHIFT_HOME": str(self.home / "nowhere") }):
            self.assertEqual(zw.main(["--check"]), 2)

    # empty registry dir -> verified "no live sessions", exit 0
    def test_empty_registry_is_all_clear(self):
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertEqual(problems, [])
        self.assertEqual(zombies, [])
        self.assertEqual(zw.main(["--check"]), 0)

    # registry with only unexpected files -> fail loud (format may have changed)
    def test_unexpected_files_fail_loud(self):
        (self.home / ".claude" / "sessions" / "6825.txt").write_text("surprise")
        zombies, problems = zw.scan(zw.claude_dir())
        self.assertTrue(problems)
        self.assertEqual(zw.main(["--check"]), 2)

    # kill flow: only on explicit "y", and only via the replaceable terminate()
    def test_kill_only_with_yes(self):
        self.add_session(os.getpid(), "s-zombie", [user_entry(), LIMIT_ENTRY])
        calls = []
        with mock.patch.object(zw, "terminate", side_effect=lambda pid: calls.append(pid)):
            with mock.patch("builtins.input", return_value="y"):
                self.assertEqual(zw.main([]), 0)
            self.assertEqual(calls, [os.getpid()])
            calls.clear()
            with mock.patch("builtins.input", return_value="n"):
                self.assertEqual(zw.main([]), 0)
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
