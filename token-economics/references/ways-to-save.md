# Ways to save, and how to tell if each is worth it

Facts marked (docs) were read on 2026-12-27 and can change; check the page before relying on one. Pages: `code.claude.com/docs/en/` + `costs`, `prompt-caching`, `sub-agents`, `skills`, `mcp`, `scheduled-tasks`.

1. How the money goes
2. Cold returns
3. Long chats: when to hand over, when to compact
4. Sub-agents
5. What loads into every chat
6. Big outputs
7. Things that quietly rebuild the cache
8. OpenCode
9. Popular tips to be careful with

## 1. How the money goes

Every request sends the whole chat again. If the start of it is still in the prompt cache, re-reading is cheap (2.5% to 10% of the input price, by model). If not, all of it is written to the cache again, at 1.25 times the input price (5-minute cache) or 2 times (1-hour cache). So there are three levers: **fewer tokens carried, fewer rebuilds, a cheaper model.**

Cache life (docs): 1 hour for the main chat on a subscription within plan limits, 5 minutes otherwise and for sub-agents. Each use starts the clock again. It can be set: `promptCacheTtl` for the main chat and `subagentPromptCacheTtl` for the rest, each `5m` or `1h` (v2.1.242 or later). `measure.py` prints which one these chats really used.

Rough sums for one chat, with T = tokens carried in millions:
- one more request, warm: T × read price
- coming back cold: T × write price
- a keep-warm message: T × read price, plus a few output tokens

On a model whose 1-hour write costs 40 times its read (Opus 5.6: $8 and $0.20), one cold return costs as much as 40 warm messages, about 33 hours at one every 50 minutes. That is why keep-warm can pay, and why it stops paying in a chat nobody returns to. With a 10% read price the figure is 20.

## 2. Cold returns

**Number:** "Came back after the cache expired", the savable part, and "Back within". **Worth fixing** when most returns are within the same day and the keep-warm table shows a saving above about 1% of the total.

- **Keep-warm timer** (`keep-warm.md`). Choose the hours from the script's table: use the "every chat is left open" column and take its best row, because people forget to close chats. The other column is what they gain by closing them. The table skips chats under 100k tokens, as the timer should.
- **Hand over before a long break**, then start fresh. Free, but needs the habit.
- On the **5-minute cache**, a timer needs a message every 4 minutes or so. That is 15 an hour, and usually not worth it. Someone paying by API key can set `promptCacheTtl` to `1h` first; it pays when they often pause between 5 and 60 minutes. Smaller chats help too.

## 3. Long chats

**Numbers:** "carrying the part above 200k tokens" is the ceiling for what a hand-over rule can save. Expect less, about half as a first guess, because the next chat has to load its own start and the handover file. Also the peak size, and compactions before → after. Try other sizes with `--big`.

- **New task, new chat.** The biggest habit. A chat at 250k pays for 250k on every step of an unrelated job. A handover note costs one short reply plus a new chat's starting size, so it pays when the next task has more than a few steps.
- **Choose a hand-over size** from their numbers: well above the size after compacting, otherwise they hand over constantly. In the source job chats compacted to about 144k, so the rule became: hand over when a task ends above 200k, or above 150k if the next task is unrelated.
- **Compacting** replaces detail with a summary and costs a full read, a summary and a rebuild. Do it at a natural break, tell it what to keep (`/compact keep the decisions and the open list`), and prefer a handover file when the detail matters.
- **When a working chat compacts by itself:** `/autocompact 300k` sets the window for the model in use, `/autocompact auto` puts it back (docs). The default on models with a 1M window is about 400k, and compacting starts about 33k below it. Lower saves tokens and loses detail sooner.
- **When an idle chat compacts by itself:** after about an hour, at 200k tokens or more (`CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS`); `idleCompaction: false` turns it off (docs).
- Don't set either size near what chats weigh after compacting, or they compact over and over.
- **A dead end:** `/rewind` to before it. That drops the wasted part and keeps the cache; `/compact` rebuilds it (docs).
- **`/clear`** when nothing in the chat is needed again.

## 4. Sub-agents

### If they don't use them yet

Many people do everything in one chat. If the report shows no sub-agents, or almost none, and chats grow past about 150k tokens, this may be their best saving.

**Why it saves:** a sub-agent works in its own small context and hands back a short answer. The files it read, the test output and the wrong turns never enter the main chat, so they are not carried by every later step. A job of 60 steps shows it (Opus 5.6 list prices):
- in a chat already at 200k tokens, those 200k are read again 60 times: about $2.40, and everything the job read stays in the chat afterwards
- in a fresh sub-agent that starts at 40k: about $0.50 for the same 60 steps, plus $0.20 to load it, and only its answer stays

What the job itself reads and writes costs about the same either way, on the same model. A cheaper model for the sub-agent saves more.

**Good jobs for one:** searching a big codebase, reading long files or logs, running and checking tests, research, reviewing a change, building one well-described piece. **Keep in the main chat:** quick lookups, small edits, and work that needs the whole conversation; loading the agent would cost more than it saves.

**How to start:** no setup is needed. Say "use a sub-agent to find where X is handled, and report only the files and lines". For a job that comes back often, `/agents` or a file in `.claude/agents/` holds its instructions, tools and model. Always say what to hand back and how long it should be, because a long report fills the main chat again. A large sub-agent total in the report is not a fault by itself: it is work the main chat did not have to carry.

### If they use them

**Numbers:** the sub-agent total against the main chats, "carrying the part above 200k" for sub-agents, and the lines per agent (model, average size, pauses over 5 minutes). In a project that builds with agents this is often most of the money.

- **Size.** A sub-agent at 200k+ costs as much per step as a long chat. Give each one a smaller piece that ends in something finished (one slice, one file group), name the files to read, and start a new one for the next piece. The report shows how each kind starts and grows.
- **A size limit as a safety net:** `autoCompactWindow: 200000` in the agent's file (docs: 100000 or more, v2.1.296 or later). Use `measure.py --big` to see the most it could save, and expect about half. It drops detail in the middle of a job, so try it on one kind of agent, watch the repair rounds, and prefer smaller jobs where you can.
- **Effort:** `effort: low` or `medium` in the agent's file for simple work (docs give no figure for the saving). Without it, an agent on the main chat's model takes the session's effort.
- **Forks:** Claude Code can start a sub-agent that carries the whole chat. The first step is cheap because the cache is shared, but every later step carries it all. If the user's chats are big, deny `Agent(fork)` or set `CLAUDE_CODE_FORK_SUBAGENT=0` (docs), and brief fresh agents instead.
- **What it loads at the start:** `omitClaudeMd: true` skips the instruction files (v2.1.271 or later); only for agents whose brief carries every rule they need. Keep `tools` short.

- **Model.** With none set, a sub-agent runs on the parent's model (docs). Set a cheaper one per agent (`model:` in its file) for work that follows a fixed plan; keep the strong model for design and for judging quality. `CLAUDE_CODE_SUBAGENT_MODEL` sets a default.
- **Check quality from history before switching.** Use the project's own records, not chat text: plans, status files, gate or review reports, and `fix` commits after each job (`git log --grep`). Count repair rounds and sent-back work per model. No such records? Then try the cheaper model on one ordinary job and count. Count each job once (copies of a repo repeat them), and remember the strong model may have been given the harder jobs, so this shows "no sign it is worse", not proof.
- **Waiting is expensive.** Sub-agents have the 5-minute cache unless it was changed, so a pause of 10 minutes (often a long test run) rebuilds everything it carries. Run only the tests for the change inside the agent, split a suite into parts under 4 minutes each, and let the main chat run the full one. **Don't switch sub-agents to the 1-hour cache without the number:** every write then costs 60% more. The report says what it would have saved or cost; in the source job it would have cost far more than it saved.
- **Few and well briefed.** Each one starts from nothing and reads the same files again. Good for reading a lot and returning a little; bad for a few quick lookups.

## 5. What loads into every chat

**Numbers:** the starting size and the "loads into every chat" lines; `/context` has the full split. Every token here is carried by every request of every chat that loads it.

- **Instruction files** (`CLAUDE.md`, `AGENTS.md` and whatever they import): the docs say to aim for under 200 lines. Move old notes to a history file and leave a pointer; move how-tos into skills, which load only when used. **Move text word for word, don't summarise it, and check unfinished jobs aren't lost.** Ask first, since these files steer every agent.
- **MCP servers:** turn off the unused in `/mcp`. Where tool search is on (the default on supported models), only names load, so the gain is small; see `/context`.
- **Plugins:** `/plugin` → Installed shows "Not used recently"; `claude plugin disable <name>`. `/doctor` lists unused extensions by cost (docs).
- **Skills:** the list of names and descriptions loads every time. `skillOverrides` can make one `name-only`, `user-invocable-only` or `off`; plugin skills are managed through `/plugin`.
- Don't remove something used weekly to save 200 tokens.

## 6. Big outputs

Command output stays in the chat and is carried by every later request. Send long output to a file and read the end; filter logs; run one test file while working and the full suite at the end; ask for line ranges of big files. A hook can trim a noisy command, but only if one command clearly dominates.

## 7. Things that quietly rebuild the cache (docs)

Switching model; changing effort on older models (recent ones keep the cache on a subscription or API key); turning on fast mode; adding or removing an MCP server whose tools load up front; compacting; upgrading and restarting. Do these at the start of a chat or right after `/clear`, not in the middle of a big one. Editing `CLAUDE.md`, editing repo files and using skills do **not** rebuild it.

## 8. OpenCode

From its config page (docs, `opencode.ai/docs/config/`; not tested by this skill). Check the version in use:
- `warming`: built in, off by default. `true` warms just before the model's cache expires, for up to 30 minutes. Longer: `"warming": { "duration": "2 hours" }` (page: `opencode.ai/docs/warming`; no maximum is stated). It sends at 90% of the model's `cache.ttl`, and **every 4 minutes for a model with no `cache.ttl`**, so set that first or it can cost more than it saves. It stops for a chat whose cache is cold and skips sub-agents. Not stated: what it does while a question is open or the computer sleeps.
- `compaction`: `auto`, `keep.tokens`, `buffer`.
- A cheaper model per agent: its agents page.

Local models cost no tokens. There, the same habits save waiting time instead.

## 9. Popular tips to be careful with

- **Tools that compress command output or sit between the agent and the provider.** In a July 2026 study of 2,848 runs (`alphaxiv.org/abs/2607.12161`) one raised Claude Code's cost by 48%, another cut tool tokens by 38% and still raised cost by 7%, and the best saved under 3%. They also see every prompt, your code and possibly passwords, and one that strips the cache markers makes every turn full price. Try cheaper habits first; if the user wants one anyway, measure before and after.
- **"Talk like a caveman" prompts.** One test measured about 8% fewer output tokens where 65% was advertised (JetBrains, July 2026, read as a search summary only). Output is usually a small part of the cost; check the user's own split.
- **Switching model or tools in the middle of a big chat** to save money: the switch itself writes the whole chat again.
