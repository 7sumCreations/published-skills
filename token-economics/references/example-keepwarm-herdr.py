#!/usr/bin/env python3
# Copyright (C) 2026 7sumcreations LLC
# SPDX-License-Identifier: GPL-3.0-only
"""EXAMPLE, not a tool to run as is: a working keep-warm timer for one setup (macOS, the Herdr terminal
app, Claude Code on the 1-hour cache), copied 2026-12-27. `hc` is that terminal's command. For another
setup keep decide(), usage(), the parking steps and the checks; replace hc(), look() and box_empty().
See keep-warm.md.

keepwarm: keep an idle Claude Code chat's prompt cache alive (Mac + Herdr only).

    keepwarm on [tab]     start for this chat, or for a Herdr terminal such as t18
    keepwarm off [tab]    stop it (off all = stop every one)
    keepwarm status       which chats are kept warm, and what each is doing
    keepwarm auto on      start by itself in every new chat, stop when the chat closes
    keepwarm auto off     undo that (both edit ~/.claude/settings.json; the user runs them)

The plan's cache lives 1 hour after the last request. While a chat sits idle this sends one tiny
message every 50 minutes, for up to 8 hours (9 messages). Then it stops, and about an hour later
Claude Code's own idle compaction shrinks the chat if it is over 200k tokens. Come back and
type: the count starts again.

A question left open for 50 minutes is PARKED: the dialog is closed with Esc, which answers nothing,
and the chat is told to ask it again when you are back. Half-filled answers in that dialog are lost.
A permission prompt is never touched.

It never sends when: the chat is working or waiting for a permission, the input box is not empty, the
cache is already cold (the Mac slept), the chat is on the 5-minute cache (over the plan limit), or
the chat is under 100k tokens. If a message finds the cache cold anyway, it stops for good.

It sleeps between checks: one short look every 50 minutes, no polling. It reads token counts and
times from the chat's transcript, and looks at the screen only to see if the input box is empty. It
keeps one small state file per chat (no chat text), removed when it ends.
"""
import calendar
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time

EVERY = 50 * 60          # seconds between messages; the cache lives 60 minutes
TOO_LATE = 58 * 60       # older than this: treat the cache as gone, never pay to rebuild it
MAX_DRIPS = 9            # about 8 hours
MIN_TOKENS = 100_000     # a smaller chat is cheap to reload
GIVE_UP = 3 * 24 * 3600  # an untouched chat is let go after 3 days
MESSAGE = ("[keep-warm] Automatic message that keeps this chat's cache warm. Do nothing, use no tools, "
           "continue no work; a parked question stays parked and unanswered. Reply with only: ok")
PARKED = ("[keep-warm] Automatic message. The user is away, so your open question was PARKED, not answered: "
          "nothing was chosen and nothing is approved. Do nothing now, use no tools, continue no work. When the "
          "user next writes, ask the same question again with the question tool before any other work, unless "
          "their message already answers it. Reply with only: PARKED QUESTION: <your question in one line>")
HOME = os.path.expanduser("~")
STATE = os.environ.get("KEEPWARM_STATE", os.path.join(HOME, ".local", "state", "keepwarm"))


def hc(*args, timeout=30):
    try:
        # Without the terminal id Herdr sends plain text, not "a message from chat tNN" (seen live 2026-12-27).
        env = {k: v for k, v in os.environ.items() if k != "HC_TERMINAL_ID"}
        return subprocess.run(["hc", *args], capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None


def usage(path):
    """(epoch of the last main reply, tokens in the chat, share read from cache, '1h' | '5m' | None)."""
    last, ttl = None, None
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if '"usage"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("type") != "assistant" or row.get("isSidechain"):
                continue
            use = (row.get("message") or {}).get("usage") or {}
            read = use.get("cache_read_input_tokens") or 0
            size = read + (use.get("cache_creation_input_tokens") or 0) + (use.get("input_tokens") or 0)
            if not size:
                continue
            made = use.get("cache_creation") or {}
            if made.get("ephemeral_1h_input_tokens"):
                ttl = "1h"
            elif made.get("ephemeral_5m_input_tokens"):
                ttl = "5m"
            try:
                when = calendar.timegm(time.strptime(row.get("timestamp", "")[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                continue
            last = (when, size, read / size)
    return (*last, ttl) if last else None


def look(tab):
    """What the chat is doing now, or None when it is closed or is not Claude Code."""
    got = hc("get", tab, "--json")
    if got is None or got.returncode:
        return None
    try:
        info = json.loads(got.stdout)
        pid = int(info["foreground"]["pid"])
        with open(os.path.join(HOME, ".claude", "sessions", f"{pid}.json")) as fh:
            session = json.load(fh)["sessionId"]
    except (ValueError, KeyError, TypeError, OSError):
        return None
    paths = glob.glob(os.path.join(HOME, ".claude", "projects", "*", glob.escape(session) + ".jsonl"))
    status = info.get("status") or {}
    since = (info.get("status_ms") or 0) / 1000
    when, size, hit, ttl = (usage(paths[0]) if paths else None) or (since or time.time(), 0, 0, None)
    question = status.get("state") == "blocked" and status.get("kind") == "question"
    if question:
        when = max(when, since)   # the reply that asked is not in the transcript until it is answered
    return {"state": status.get("state"), "question": question, "turn": info.get("turn"),
            "last": when, "size": size, "hit": hit, "ttl": ttl}


def box_empty(screen):
    """True only for Claude Code's empty input box: a rule, a lone prompt mark, a rule, near the bottom."""
    lines = [l.strip().replace("\xa0", "") for l in screen.rstrip("\n").split("\n")][-8:]
    top, bottom = re.compile(r"^─{10,}"), re.compile(r"^─{10,}$")  # a named tab prints its name on the top rule
    return any(top.match(lines[i - 1]) and lines[i] == "❯" and bottom.match(lines[i + 1])
               for i in range(1, len(lines) - 1))


def decide(chat, drips, now):
    """('send' | 'park' | 'wait' | 'hold', seconds to sleep, plain reason)."""
    age = now - chat["last"]
    if chat["state"] not in ("idle", "done") and not chat["question"]:
        return "hold", EVERY, "the chat is working or waiting for a permission"
    if age < EVERY:
        return "wait", EVERY - age, "waiting for the next message time"
    if age > TOO_LATE:
        return "hold", EVERY, "the cache has gone cold; nothing is sent until you use the chat"
    if chat["ttl"] == "5m":
        return "hold", EVERY, "the chat is on the 5-minute cache (over the plan limit)"
    if chat["size"] < MIN_TOKENS:
        return "hold", EVERY, "the chat is under 100k tokens, so it is cheap to reload"
    if drips >= MAX_DRIPS:
        return "hold", EVERY, "8 hours done; left for Claude Code to compact"
    return ("park", 0, "parking the open question") if chat["question"] else ("send", 0, "sending")


def state_path(tab):
    return os.path.join(STATE, re.sub(r"[^A-Za-z0-9_-]", "_", tab) + ".json")


def quiet_path(tab):
    return state_path(tab)[:-5] + ".quiet"


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def save(tab, drips, note):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    tmp = state_path(tab) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({"tab": tab, "pid": os.getpid(), "sent": drips, "note": note, "at": int(time.time())}, fh)
    os.replace(tmp, state_path(tab))


def run(tab, sleep=time.sleep, clock=time.time):
    drips, turn, parked, early = 0, None, False, 24
    try:
        while True:
            chat = look(tab)
            if chat is None and early:         # a chat that is just opening: allow it 2 minutes
                early -= 1
                save(tab, drips, "waiting for the chat to open")
                sleep(5)
                continue
            if chat is None or clock() - chat["last"] > GIVE_UP:
                return "ended"
            early = 0
            if turn is not None and chat["turn"] != turn:
                drips, parked = 0, False       # you came back
            turn = chat["turn"]
            what, pause, note = decide(chat, drips, clock())
            if what == "park":
                before = hc("read", tab, "--lines", "0")
                sleep(60)                      # someone reading or typing in the dialog changes the screen
                now, still = hc("read", tab, "--lines", "0"), look(tab)
                if still is None or not still["question"] or still["turn"] != turn:
                    continue
                if not before or not now or before.stdout != now.stdout:
                    save(tab, drips, "you seem to be using the open question")
                    sleep(120)
                    continue
                hc("keys", tab, "esc")
                parked = True
                sleep(5)
                continue
            if what == "send":
                screen = hc("read", tab, "--lines", "0")
                if screen is None or screen.returncode or not box_empty(screen.stdout):
                    # Try again shortly while the cache is still warm; after that decide() holds.
                    what, pause, note = "hold", 120, "there is text in the input box, or it can't be read"
            save(tab, drips, note)
            if what != "send":
                sleep(max(pause, 1))
                continue
            open(quiet_path(tab), "w").close()  # `auto on` makes the "Finished" sound skip while this exists
            sent = hc("send", "--wait", "--timeout", "180", tab, PARKED if parked else MESSAGE, timeout=300)
            sleep(5)
            remove(quiet_path(tab))
            after = look(tab)
            parked = False
            if sent is None or sent.returncode or after is None or after["last"] <= chat["last"]:
                return "stopped: the message was not answered"
            if after["hit"] < 0.5:
                return "stopped: the cache was cold, so more messages would cost too much"
            drips += 1
            turn = after["turn"]
            save(tab, drips, "sent")
    finally:
        remove(quiet_path(tab))
        remove(state_path(tab))


def running():
    """Live keepers only; a leftover file from a dead one is removed."""
    out = []
    for path in sorted(glob.glob(os.path.join(STATE, "*.json"))):
        try:
            with open(path) as fh:
                row = json.load(fh)
            ps = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(int(row["pid"]))],
                                capture_output=True, text=True)
            if ps.stdout.strip().endswith(os.path.basename(__file__) + " _run " + row["tab"]):
                out.append(row)
                continue
        except (OSError, ValueError, KeyError):
            pass
        os.remove(path)
    return out


SETTINGS = os.path.join(HOME, ".claude", "settings.json")
SOUND = "Finished \u2014 ready for you"
SKIP = '[ -e "$HOME/.local/state/keepwarm/$HC_TERMINAL_ID.quiet" ] || '


def auto(on):
    """Add (or take out) the two hooks, and keep the "Finished" sound quiet for keep-warm messages."""
    try:
        with open(SETTINGS) as fh:
            text = fh.read()
        conf = json.loads(text)
    except (OSError, ValueError) as err:
        print(f"Nothing changed: can't read {SETTINGS} ({type(err).__name__}).", file=sys.stderr)
        return 1
    hooks = conf.setdefault("hooks", {})
    me = os.path.abspath(__file__)
    for event in ("SessionStart", "SessionEnd"):
        kept = [g for g in hooks.get(event, []) if not any(me in h.get("command", "") for h in g.get("hooks", []))]
        if on:
            word, match = (("_auto", "startup|resume|clear|fork") if event == "SessionStart"
                           else ("off", "logout|prompt_input_exit|other"))
            kept.append({"matcher": match, "hooks": [{"type": "command", "timeout": 5, "command":
                         f'[ -z "$HC_TERMINAL_ID" ] || python3 -I -B "{me}" {word} >/dev/null 2>&1 || true'}]})
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    for group in hooks.get("Stop", []):
        for hook in group.get("hooks", []):
            cmd = hook.get("command", "")
            if SOUND in cmd:
                bare = cmd[len(SKIP):] if cmd.startswith(SKIP) else cmd
                hook["command"] = SKIP + bare if on else bare
    if not hooks:
        conf.pop("hooks")
    with open(SETTINGS + ".before-keepwarm", "w") as fh:
        fh.write(text)
    os.chmod(SETTINGS + ".before-keepwarm", 0o600)
    with open(SETTINGS, "w") as fh:
        fh.write(json.dumps(conf, indent=2, ensure_ascii=False) + "\n")
    print(("On: every new Claude Code chat in Herdr is kept warm by itself." if on else
           "Off: new chats are no longer kept warm by themselves.") + " Chats already open don't change.")
    return 0


def start(tab):
    none = subprocess.DEVNULL
    subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "_run", tab],
                     stdin=none, stdout=none, stderr=none, start_new_session=True, cwd="/")


def main(argv):
    word = argv[0] if argv else "help"
    tab = argv[1] if len(argv) > 1 else os.environ.get("HC_TERMINAL_ID", "")
    if word in ("help", "-h", "--help"):
        print(__doc__.strip())
        return 0
    if word == "status":
        rows = running()
        for r in rows:
            print(f"{r['tab']}  sent {r['sent']} of {MAX_DRIPS}  {r['note']}")
        if not rows:
            print("No chat is being kept warm.")
        return 0
    if word == "auto" and argv[1:] in (["on"], ["off"]):
        return auto(argv[1] == "on")
    if word not in ("on", "off", "_run", "_auto"):
        print("Say: keepwarm on | off | status | auto on | auto off | help", file=sys.stderr)
        return 64
    if not tab:
        print("Not inside Herdr. Name the terminal, like: keepwarm on t18", file=sys.stderr)
        return 64
    if word == "_run":
        run(tab)
        return 0
    if word == "off":
        hit = [r for r in running() if tab == "all" or r["tab"] == tab]
        for r in hit:
            os.kill(r["pid"], signal.SIGTERM)
            remove(state_path(r["tab"]))
            remove(quiet_path(r["tab"]))
            print(f"Stopped for {r['tab']}.")
        if not hit:
            print("It was not on.")
        return 0
    if any(r["tab"] == tab for r in running()):
        print(f"Already on for {tab}.")
        return 0
    if word == "_auto":
        start(tab)
        return 0
    chat = look(tab)
    if chat is None:
        print(f"{tab} is not an open Claude Code chat in Herdr.", file=sys.stderr)
        return 1
    start(tab)
    print(f"On for {tab} ({chat['size'] // 1000}k tokens): one tiny message every 50 minutes while idle, "
          f"for up to 8 hours. Stop it with: keepwarm off {tab}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
