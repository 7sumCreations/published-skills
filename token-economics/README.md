# token-economics

A skill for Claude Code that finds out where **your own** sessions spend their tokens, works out which savings are worth it with your real numbers, and then builds the ones you choose, for the computer and terminal you use.

General advice ("use shorter chats", "use a cheaper model") is often right for someone else. This measures first.

## What you get

1. A report: cost by project, by agent and by model, how often you came back to a chat whose cache had expired, how big your chats are, and what loads into every new chat.
2. A short table of fixes, biggest first, with what each should save and what it costs you.
3. The fixes you pick, tested, with how to check and undo each one.

Nothing is changed before you say yes. Ask for "report only" to get just the numbers.

## Install

Copy this folder to `.claude/skills/token-economics` in your home folder, then start a new Claude Code chat and type:

```
/token-economics report only
```

or just say "help me save tokens". You need Python 3.8 or newer. No packages are installed.

You can also run the measuring script by itself:

```bash
python3 scripts/measure.py --all
```

## Privacy

The script reads the session files Claude Code already keeps on your computer: token counts, times, model names, agent names and folder names. It does not print chat text, sends nothing anywhere and writes no files. The report does show your project folder names, so look before you share it. As with any skill, what your agent reads, including the report, goes to the AI provider you use.

## Limits

- Costs are list prices, from `scripts/prices.json` (it shows the date they were checked). On a subscription they are a way to compare, not your bill.
- Tested on macOS. The script is written for Linux and Windows too, but has not been run there yet.
- `references/example-keepwarm-herdr.py` is a working keep-warm timer for one terminal app (Herdr, on macOS). It is an example for your agent to adapt, not something to run as it is.
- The `/loop` and tmux ways of keeping a chat warm come from the documentation and have not been tested.
- OpenCode and Codex are covered by advice from their documentation only; the script does not read their records.

## Tests

```bash
python3 scripts/test_measure.py
```

## Licence

Copyright (C) 2026 7sumcreations LLC. GNU General Public License, version 3 only. See [LICENSE](LICENSE).

Independent work, not made or endorsed by Anthropic.
