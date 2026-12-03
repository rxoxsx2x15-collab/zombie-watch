# zombie-watch

Detect Claude Code sessions that were stopped by the usage limit and left
open — before they auto-resume and burn your fresh window.

## Why

Claude Code has a setting, **"Continue automatically at usage limit"**
(added in v2.1.234, **on by default**). When a session hits the claude.ai
usage limit and you leave the window open, the session sends itself
"continue" the moment the limit resets and resumes **unattended**.

That is handy for sessions you meant to keep running — and a trap for the
ones you already handed off or forgot. In
[anthropics/claude-code#109455](https://github.com/anthropics/claude-code/issues/109455),
an abandoned session resumed at the reset, used ~6.5M tokens (about 28% of
the new 5-hour window), and overwrote a file the user's active session was
restoring. The only built-in workaround is turning auto-continue off for
*every* session. zombie-watch is the selective version: keep the sessions
you intend to resume, catch the abandoned ones.

## Usage

```sh
python3 zombie_watch.py           # list zombies, then ask before killing
python3 zombie_watch.py --check   # list only (for cron / scripts)
```

Example output:

```
1 zombie session(s) — stopped at the usage limit and left open:
  PID 6825 · /home/you/project · idle 2h13m · resets 9pm · transcript ends at a usage-limit stop, no user reply after it
Kill these sessions? [y/N]
```

Nothing is killed unless you answer `y`. Kills are SIGTERM.

Exit codes: `0` = scan completed (zombies or not). `2` = the scan could not
fully verify your sessions (see "Fail loud" below); no kill is offered.

## How it decides

A live session (PID alive, listed in `~/.claude/sessions/<pid>.json`) is a
zombie candidate when **all** of these hold:

- its transcript (`~/.claude/projects/*/<sessionId>.jsonl`) contains a
  usage-limit stop near the end,
- no user prompt and no assistant reply comes after that stop,
- the registry does not report the session as `busy`.

## Honest limitations

- Detection is a **heuristic over undocumented local file formats**
  (the session registry and transcript JSONL). Claude Code changes these
  without notice, and a future version may break detection.
- That is why zombie-watch **fails loud**: if the registry is missing, a
  session file lacks expected keys, or a transcript cannot be read, it
  prints loud warnings and exits `2` instead of claiming "no zombies".
  An empty registry directory is fine (sessions remove their file when
  they exit) and reports a normal all-clear.
- The limit-stop wording it matches is the current English wording
  ("usage limit", "You've hit your 5-hour limit", ...). Different wording
  in a future version can cause a miss — again, watch for the exit code
  and for changes after upgrades.
- It does not read the auto-continue setting itself; if you turned the
  setting off in `/config`, listed sessions will not actually resume —
  the list is then just a cleanup reminder.

## Tests

```sh
python3 -m unittest discover -s tests
```

Fixture-based; tests never kill real processes (the kill function is
replaced) and use `ZOMBIE_WATCH_HOME` to point at a fixture home directory.

## Requirements

Python 3, standard library only. macOS / Linux.
