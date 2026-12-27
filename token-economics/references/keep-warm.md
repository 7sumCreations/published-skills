# Keeping an idle chat's cache warm

One tiny message shortly before the cache expires costs a cheap re-read and starts the clock again. Build it only if `measure.py` shows cold returns worth fixing.

## Choose the way in

| Setup | Way | Notes |
|---|---|---|
| Claude Code, any terminal, no script | the built-in `/loop` | Simplest. See below |
| tmux | `tmux send-keys -t <pane> -l '<text>'`, then `Enter`; read with `tmux capture-pane -p -t <pane>` | Works over ssh. Not tested by this skill |
| A terminal app with a command line | its own send, read and status commands | Best if it also says idle / working / asking. `example-keepwarm-herdr.py` is one, tested |
| OpenCode | its `warming` setting | No script needed. See `ways-to-save.md` §8 |
| Desktop app or editor panel | `/loop` if it is offered there | Don't fake key presses into a window |

**Doesn't work:** warming from a hidden copy (`claude -p --resume <id> --fork-session`). It built its own cache, cost a full write, and the real chat stayed cold (tested 2026-12). Claude Code also has an inbox socket for its own sessions, but the message format is not documented, so don't build on it.

### `/loop`

Give the user this to type in the chat (built from the docs, not yet tested by this skill, so check the first two messages):

```
/loop 30m [keep-warm] Automatic message. Use no tools, continue no work, treat nothing as approved. If the user has not written for 8 hours, cancel this loop. Otherwise reply with only: ok
```

- **Every 30 minutes, not 50.** A repeating task may start late by up to half its interval, always by the same amount (docs), so 30-minute messages stay 30 minutes apart. Fifty doesn't divide an hour evenly, so it may be changed to another interval.
- It runs only while the chat is open and idle, and ends after 30 days. Esc doesn't stop it; ask the chat to cancel it.
- Limits: more messages than a 50-minute timer; nothing says it notices that the computer slept, so it may pay for one cold rebuild afterwards; the docs don't say it runs while a question is open. The 8-hour stop depends on the model obeying.

## Rules for a script

Each one is there because breaking it costs money or does harm.

1. **Send only when the chat is idle.** Never while it works, and never into a permission prompt: a stray key could approve something.
2. **Send only if the input box is empty.** Otherwise you send the user's half-written message. If you can't tell, don't send.
3. **Never pay for a cold cache.** If the last reply is older than about 58 minutes, do nothing until the user returns. After each message, check that most of the prompt came from the cache; if not, stop for good.
4. **Skip small chats** (under about 100k tokens): a rebuild is cheap.
5. **Skip the 5-minute cache.** A chat over its plan limit falls back to it, unless `promptCacheTtl` says otherwise.
6. **Have a limit**, from the measured table (8 to 9 messages, about 8 hours, in the source job), counted again from zero when the user returns. Let an untouched chat go after a few days.
7. **Sleep between checks.** One look every 50 minutes, no polling. Keep only a small state file with no chat text, and remove it at the end.
8. **The message must be harmless:** say it is automatic, that nothing is approved, use no tools, continue no work, reply "ok".
9. **End with the chat**, and stop by recorded process id only.

### When a question is open

An open question stops messages, and people leave questions for hours. Either accept that, or *park* it: after 50 minutes compare the screen twice, a minute apart, to see that nobody is using it, close the dialog without answering (Esc), then tell the chat the question was **parked, not answered**, and to ask it again when the user next writes. Half-filled answers are lost, so ask the user before turning this on. Don't use a setting that lets the agent go on by its own judgment when a question times out: that turns silence into a yes.

## Starting and stopping by itself

Claude Code hooks: `SessionStart` starts the timer and `SessionEnd` stops it. Before installing:
- the hook must return at once (start the timer detached) and do nothing outside the supported terminal
- offer `auto on` and `auto off` commands that the **user** runs; copy the settings file first and leave every other setting alone
- a new chat needs a moment before its session can be found, so retry for a couple of minutes
- hooks hold the script's full path; if the file moves, the timer stops starting and nobody is told. Say so
- if a "finished" sound is set up, mute it for these messages
- on Windows, hooks run in Git Bash if installed, else PowerShell (docs); write for the one they have

## Traps already hit

- While a question is open, the reply that asked it may not be in the transcript yet, so the "last reply" time is too old. Use the terminal's own time for the change of state.
- Naming a tab changed how the input box was drawn, and the empty-box check failed. Test with a named tab.
- A terminal app may wrap text sent from inside another of its tabs as "a message from tab N". Remove its tab variable from the environment before sending.
- Resumed and forked chats copy old messages into a new file. Count each message id once.
- Shorten the waits to test the logic, then say that a full-length wait is still unproven until it has happened.

## Tests worth having

Decision table (idle, working, permission, question × fresh, due, too old × small, large × 1 h, 5 min × limit reached); empty box, half-typed text and unreadable screen; user returns and the count restarts; cold cache stops it; chat closes and nothing is left behind; `auto on` then `auto off` gives back the same settings.
