#!/usr/bin/env python3
# Copyright (C) 2026 7sumcreations LLC
# SPDX-License-Identifier: GPL-3.0-only
"""measure.py: where do this computer's Claude Code sessions spend their tokens? Read-only.

    python3 measure.py                      this folder's sessions, last 30 days
    python3 measure.py --all --days 14      every project on this computer
    python3 measure.py --project DIR        another project folder
    python3 measure.py --json               the same numbers for an agent

It reads token counts, times, model names and agent names from Claude Code's own transcripts. It never
prints chat text, sends nothing anywhere and writes nothing. Works on macOS, Linux and Windows
(Python 3.8+, no packages). Costs use prices.json beside this file: list prices, not a subscription bill.
"""
import argparse
import glob
import json
import os
import re
import sys
import time
from calendar import timegm
from statistics import median

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
CAPS = (2, 4, 8, 12, 24)          # hours of keep-warm to compare
BIG = 200_000                     # default hand-over size to test (--big)
SMALL = 100_000                   # a smaller chat is cheap to reload, so keep-warm skips it
KINDS = ("read", "write_5m", "write_1h", "input", "output")


def epoch(stamp):
    try:
        return timegm(time.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None


def price_for(req, prices):
    found = next((p for name, p in prices["models"].items() if name in req["model"]), None)
    return found.get("over_100k", found) if found and req["size"] > 100_000 else found


def cost(use, price):
    return sum(use[k] * price[k] for k in KINDS) / 1e6


def read_session(path, seen, since):
    """Requests in order, compactions, question waits and folder of one transcript. No text is kept.

    `seen` holds ids already counted in other files: a resumed or forked chat copies its history."""
    requests, order, compactions, asked, waits, mine = {}, [], [], {}, [], set()
    pending, folder, older = None, None, False
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            folder = folder or row.get("cwd")
            when = epoch(row.get("timestamp"))
            if when is not None and when < since:   # an old chat used again: only its recent part counts
                older = True
                continue
            if row.get("type") == "system" and row.get("subtype") == "compact_boundary":
                meta = row.get("compactMetadata") or {}
                key = ("compact", row.get("timestamp"), meta.get("preTokens"))
                if key not in seen:
                    mine.add(key)
                    pending = {"before": meta.get("preTokens"), "after": None}
                    compactions.append(pending)
                continue
            msg = row.get("message") if isinstance(row.get("message"), dict) else {}
            for part in msg.get("content") if isinstance(msg.get("content"), list) else []:
                if not isinstance(part, dict) or when is None:
                    continue
                if part.get("type") == "tool_use" and part.get("name") == "AskUserQuestion":
                    if part.get("id") not in seen:
                        mine.add(part.get("id"))
                        asked[part.get("id")] = when
                elif part.get("type") == "tool_result" and part.get("tool_use_id") in asked:
                    waits.append((when - asked.pop(part["tool_use_id"])) / 60)
            use = msg.get("usage")
            if row.get("type") != "assistant" or not use or when is None or msg.get("model") == "<synthetic>":
                continue
            if msg.get("id") in seen:
                continue
            made = use.get("cache_creation") or {}
            w1 = made.get("ephemeral_1h_input_tokens") or 0
            w5 = max((use.get("cache_creation_input_tokens") or 0) - w1, 0)
            rec = {"read": use.get("cache_read_input_tokens") or 0, "write_5m": w5, "write_1h": w1,
                   "input": use.get("input_tokens") or 0, "output": use.get("output_tokens") or 0}
            rec["size"] = rec["read"] + w5 + w1 + rec["input"]
            if not rec["size"]:
                continue
            key = msg.get("id") or len(order)
            if key not in requests:
                if msg.get("id"):
                    mine.add(key)
                rec.update(at=when, model=msg.get("model") or "?", compacted=pending is not None)
                requests[key] = rec
                order.append(key)
                if pending is not None:
                    pending["after"], pending = rec["size"], None
            else:                                   # a later line of the same reply has the final counts
                requests[key].update(rec)
    seen |= mine
    found = [requests[k] for k in order]
    if found:
        found[0]["first"] = not older
    return found, compactions, waits, folder


def agent_name(path):
    if os.sep + "subagents" + os.sep not in path:
        return "main chat"
    try:
        with open(path[:-6] + ".meta.json", encoding="utf-8") as fh:
            return "sub-agent: " + str(json.load(fh).get("agentType") or "unknown")
    except (OSError, ValueError):
        return "sub-agent: unknown"


def folders(args):
    root = os.path.join(CONFIG, "projects")
    if args.all:
        return [root]
    # Claude Code names a project's folder after its path, with every other character as "-".
    return [os.path.join(root, re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(args.project)))]


def keepwarm_table(sessions, prices, every, ttl):
    """Net saving of keeping idle chats warm for N hours, best case and worst case."""
    rows = []
    for cap in CAPS:
        saved = spent = left_open = 0.0
        most = int(cap * 60 // every)
        for reqs in sessions:
            for prev, now in zip(reqs, reqs[1:]):
                gap = (now["at"] - prev["at"]) / 60
                price = price_for(now, prices)
                if gap <= ttl or not price or now["compacted"] or prev["size"] < SMALL:
                    continue
                drips = min(int(gap // every), most)
                spent += drips * prev["size"] * price["read"] / 1e6
                if gap <= most * every + ttl:       # still warm on return: the rewrite becomes a read
                    lost = now["write_1h"] * price["write_1h"] + now["write_5m"] * price["write_5m"]
                    saved += (lost - (now["write_1h"] + now["write_5m"]) * price["read"]) / 1e6
            price = price_for(reqs[-1], prices)
            if price and reqs[-1]["size"] >= SMALL:  # nobody came back: every message was wasted
                left_open += most * reqs[-1]["size"] * price["read"] / 1e6
        rows.append({"hours": cap, "messages": most, "net_if_finished_chats_are_closed": round(saved - spent, 2),
                     "net_if_every_chat_is_left_open": round(saved - spent - left_open, 2)})
    return rows


def cold_returns(sessions, prices, ttl):
    """Gaps longer than the cache lives, what the rewrites cost, and the part a warm cache would save."""
    gaps, usd, savable = [], 0.0, 0.0
    for reqs in sessions:
        for prev, now in zip(reqs, reqs[1:]):
            gap = (now["at"] - prev["at"]) / 60
            if gap > ttl and not now["compacted"]:
                gaps.append(gap)
                price = price_for(now, prices)
                if price:
                    paid = (now["write_1h"] * price["write_1h"] + now["write_5m"] * price["write_5m"]) / 1e6
                    usd += paid
                    savable += paid - (now["write_1h"] + now["write_5m"]) * price["read"] / 1e6
    return gaps, usd, savable


def one_hour_cache_net(sessions, prices):
    """What a 1-hour cache would save (or cost, if negative) for sessions now on the 5-minute one."""
    net = 0.0
    for reqs in sessions:
        for i, now in enumerate(reqs):
            price = price_for(now, prices)
            if not price:
                continue
            net -= now["write_5m"] * (price["write_1h"] - price["write_5m"]) / 1e6
            gap = (now["at"] - reqs[i - 1]["at"]) / 60 if i else 0
            if 5 < gap <= 60 and not now["compacted"]:
                net += min(now["write_5m"], reqs[i - 1]["size"]) * (price["write_1h"] - price["read"]) / 1e6
    return net


def always_loaded(project):
    """Instruction files that load into every chat, in bytes (about 2.5 bytes to a token on recent models)."""
    seen = {}
    todo = [os.path.join(CONFIG, "CLAUDE.md"), os.path.join(project, "CLAUDE.md"),
            os.path.join(project, ".claude", "CLAUDE.md")]
    while todo:
        path = os.path.normpath(todo.pop())
        if path in seen or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        seen[path] = len(text.encode("utf-8"))
        for name in re.findall(r"(?m)^@(\S+)", text):
            todo.append(os.path.join(os.path.dirname(path), os.path.expanduser(name)))
    return seen


def main():
    ap = argparse.ArgumentParser(description="Where Claude Code sessions spend tokens (read-only).")
    ap.add_argument("--project", default=os.getcwd())
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--every", type=float, default=50, help="minutes between keep-warm messages")
    ap.add_argument("--big", type=int, default=BIG, help="hand-over size to test, in tokens (default 200000)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    with open(os.path.join(HERE, "prices.json"), encoding="utf-8") as fh:
        prices = json.load(fh)
    since = time.time() - args.days * 86400
    files = [f for d in folders(args) for f in glob.glob(os.path.join(glob.escape(d), "**", "*.jsonl"), recursive=True)
             if os.path.getmtime(f) >= since]
    groups, unpriced, mains, subs, compactions, waits, seen = {}, {}, [], [], [], [], set()
    writes = {"write_5m": 0, "write_1h": 0}
    totals = {who: dict.fromkeys(KINDS + ("usd", "above_big"), 0.0) for who in ("main_chats", "sub_agents")}
    places, shapes = {}, {}
    root = os.path.join(CONFIG, "projects")
    for path in sorted(files, key=os.path.getmtime):
        reqs, comp, wait, folder = read_session(path, seen, since)
        if not reqs:
            continue
        who = agent_name(path)
        total = totals["main_chats" if who == "main chat" else "sub_agents"]
        place = places.setdefault(os.path.relpath(path, root).split(os.sep)[0],
                                  {"folder": None, "chats": 0, "usd": 0.0, "starts": []})
        if who == "main chat":
            place["folder"] = place["folder"] or folder
            place["chats"] += 1
            place["starts"] += [reqs[0]["size"]] if reqs[0]["first"] else []
            mains.append(reqs)
            compactions += [c for c in comp if c["before"] and c["after"]]
            waits += wait
            for r in reqs:
                for k in writes:
                    writes[k] += r[k]
        else:
            subs.append(reqs)
        for r in reqs:
            price = price_for(r, prices)
            g = groups.setdefault((who, r["model"]), dict.fromkeys(
                KINDS + ("requests", "size", "usd") + tuple("usd_" + k for k in KINDS), 0))
            g["requests"] += 1
            g["size"] += r["size"]
            for k in KINDS:
                g[k] += r[k]
            if price:
                g["usd"] += cost(r, price)
                place["usd"] += cost(r, price)
                total["usd"] += cost(r, price)
                carried = cost(dict(r, output=0), price)
                total["above_big"] += carried * max(r["size"] - args.big, 0) / r["size"]
                for k in KINDS:
                    g["usd_" + k] += r[k] * price[k] / 1e6
                    total[k] += r[k] * price[k] / 1e6
            else:
                unpriced[r["model"]] = unpriced.get(r["model"], 0) + 1
        shape = shapes.setdefault((who, reqs[-1]["model"]), {"start": [], "peak": [], "steps": []})
        shape["start"] += [reqs[0]["size"]] if reqs[0]["first"] else []
        shape["peak"].append(max(r["size"] for r in reqs))
        shape["steps"].append(len(reqs))
    if not mains:
        print(f"No sessions with token counts from the last {args.days} days here. Try --all, --days 90 or --project DIR.",
              file=sys.stderr)
        return 1
    ttl = 60 if writes["write_1h"] >= writes["write_5m"] else 5
    total = sum(g["usd"] for g in groups.values())
    main_usd = totals["main_chats"]["usd"]
    starts = [r[0]["size"] for r in mains if r[0]["first"]] or [r[0]["size"] for r in mains]
    ranked = sorted(groups.items(), key=lambda x: -x[1]["usd"])
    where = sorted(places.items(), key=lambda x: -x[1]["usd"])
    sub_ttl = 60 if totals["sub_agents"]["write_1h"] > totals["sub_agents"]["write_5m"] else 5
    middle = {key: {n: int(median(v)) if v else None for n, v in shape.items()} for key, shape in shapes.items()}
    gaps, reload_usd, reload_savable = cold_returns(mains, prices, ttl)
    sub_gaps, sub_usd, sub_savable = cold_returns(subs, prices, sub_ttl)
    out = {
        "scope": "all projects" if args.all else os.path.abspath(args.project), "days": args.days,
        "prices_checked": prices["checked"], "sessions": len(mains), "total_usd": round(total, 2),
        "main_chat_usd": round(main_usd, 2), "hand_over_size_tested": args.big,
        "totals": {who: {n: round(v, 2) for n, v in t.items()} for who, t in totals.items()}, "unpriced_requests": unpriced,
        "cache_lifetime_minutes": ttl,
        "start_tokens_median": int(median(starts)),
        "peak_tokens_median": int(median(max(x["size"] for x in r) for r in mains)),
        "returns_after_cache_expired": {"count": len(gaps), "usd": round(reload_usd, 2), "most_savable_usd": round(reload_savable, 2),
            "share_of_main_chat": round(reload_usd / main_usd, 3) if main_usd else None,
            "back_within_hours": {str(c): sum(g <= c * 60 for g in gaps) for c in CAPS}},
        "sub_agent_cache_lifetime_minutes": sub_ttl,
        "sub_agents_on_1h_cache_net_usd": round(one_hour_cache_net(subs, prices), 2),
        "sub_agent_gaps": {"count": len(sub_gaps), "usd": round(sub_usd, 2),
                                      "most_savable_usd": round(sub_savable, 2)},
        "keepwarm": keepwarm_table(mains, prices, args.every, ttl) if ttl == 60 else [],
        "compactions": {"count": len(compactions),
            "before_median": int(median(c["before"] for c in compactions)) if compactions else None,
            "after_median": int(median(c["after"] for c in compactions)) if compactions else None},
        "questions": {"answered": len(waits), "waited_over_50_min": sum(w > 50 for w in waits)},
        "by_agent": [{"who": k[0], "model": k[1], "requests": g["requests"], "avg_tokens": g["size"] // g["requests"], "median_per_run": middle.get(k),
                      "usd": round(g["usd"], 2), "share": round(g["usd"] / total, 3) if total else None,
                      "usd_split": {n: round(g["usd_" + n], 2) for n in KINDS}}
                     for k, g in ranked[:15]],
        "other_agents_usd": round(sum(g["usd"] for _, g in ranked[15:]), 2),
        "by_project": [{"folder": p["folder"] or name, "chats": p["chats"], "usd": round(p["usd"], 2),
                        "start_tokens_median": int(median(p["starts"])) if p["starts"] else None}
                       for name, p in where[:15]],
        "other_projects_usd": round(sum(p["usd"] for _, p in where[15:]), 2),
        "always_loaded_bytes": {} if args.all else always_loaded(args.project),
    }
    if args.json:
        print(json.dumps(out, indent=2))
        return 0
    r = out["returns_after_cache_expired"]
    print(f"{out['scope']}: {out['sessions']} chats, last {args.days} days, about ${out['total_usd']} at list prices "
          f"(checked {out['prices_checked']}); main chats ${out['main_chat_usd']}")
    for who, t in out["totals"].items():
        print(f"  {who.replace('_', ' ')}: ${t['usd']} = re-reading ${t['read']} + cache writes "
              f"${round(t['write_1h'] + t['write_5m'], 2)} + new input ${t['input']} + output ${t['output']}; "
              f"carrying the part above {args.big // 1000}k tokens: ${t['above_big']}")
    print(f"A new chat starts at about {out['start_tokens_median'] // 1000}k tokens; a chat peaks at about "
          f"{out['peak_tokens_median'] // 1000}k. Cache lifetime in use: {ttl} minutes.")
    print(f"Came back after the cache expired: {r['count']} times, ${r['usd']} "
          f"({(r['share_of_main_chat'] or 0):.0%} of main-chat cost), at most ${r['most_savable_usd']} of it savable. Back within "
          + ", ".join(f"{h} h: {n}" for h, n in r["back_within_hours"].items()))
    for k in out["keepwarm"]:
        print(f"  keep warm {k['hours']:>2} h ({k['messages']} messages): net ${k['net_if_finished_chats_are_closed']} "
              f"if finished chats are closed, ${k['net_if_every_chat_is_left_open']} if every chat is left open")
    g = out["sub_agent_gaps"]
    print(f"Sub-agents that paused over {sub_ttl} minutes and rewrote their cache: {g['count']} times, ${g['usd']}, "
          f"at most ${g['most_savable_usd']} of it savable")
    if sub_ttl == 5 and subs:
        net = out["sub_agents_on_1h_cache_net_usd"]
        print(f"  a 1-hour cache for sub-agents would have {'saved' if net > 0 else 'cost'} about ${abs(net)}{'' if net > 0 else ' more'}")
    c = out["compactions"]
    if c["count"]:
        print(f"Compactions: {c['count']}, from about {c['before_median'] // 1000}k to {c['after_median'] // 1000}k tokens")
    q = out["questions"]
    print(f"Questions to the user: {q['answered']} answered, {q['waited_over_50_min']} waited over 50 minutes")
    print("Cost by agent and model:")
    for a in out["by_agent"]:
        s = a["usd_split"]
        print(f"  ${a['usd']:>8} {(a['share'] or 0):>4.0%}  {a['who']} | {a['model']} | {a['requests']} requests, avg "
              f"{a['avg_tokens'] // 1000}k | re-reading ${s['read']}, cache writes ${round(s['write_1h'] + s['write_5m'], 2)}, "
              f"output ${s['output']}")
        shape = a["median_per_run"]
        if shape and shape["start"]:
            print(f"                  one run: starts at {shape['start'] // 1000}k, grows to {shape['peak'] // 1000}k in {shape['steps']} steps")
    if out["other_agents_usd"]:
        print(f"  ${out['other_agents_usd']:>8}       everything smaller")
    if args.all:
        print("Cost by project:")
        for p in out["by_project"]:
            size = f", a new chat starts at {p['start_tokens_median'] // 1000}k" if p["start_tokens_median"] else ""
            print(f"  ${p['usd']:>8}  {p['folder']} ({p['chats']} chats{size})")
        if out["other_projects_usd"]:
            print(f"  ${out['other_projects_usd']:>8}  all other projects")
    if unpriced:
        print("No price in prices.json, counted as $0: " + ", ".join(f"{m} ({n} requests)" for m, n in unpriced.items()))
    for path, size in out["always_loaded_bytes"].items():
        print(f"  loads into every chat: {path} about {size // 2500}k tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
