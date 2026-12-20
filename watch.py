import json, os, urllib.request

# The race on the site is scored from community.json (PortWatch Lab), not tracker.json.
URL = "https://portwatch-vi.xyz/data/community.json"
STATE = "scores.json"
MIN_TESTERS = 25  # site's LAB_MIN_TESTERS: below this a mode isn't on the board
PART_FIELDS = {"perf": ["fps"], "render": ["render"], "memory": ["vramGb", "ramGb"]}


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "portwatch-notifier"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def mode_view(b, mode):
    """One ray-tracing mode of a build, mirroring the site's modeView/modeCounts. None if it doesn't count."""
    m = (b.get("modes") or {}).get(mode) or {}
    if mode == b.get("rt"):
        v, testers = b, m.get("testers", b.get("testers"))
    elif m.get("lab"):
        v, testers = {**b, **m}, m.get("testers")
    else:  # older runs gave this mode only score/fps/render: memory unknown
        s = m.get("score")
        v = {"lab": {"score": s, "playable": isinstance(s, (int, float)) and s >= 30},
             "gta": {"fps": m.get("fps"), "render": m.get("render")}}
        testers = m.get("testers")
    testers = testers or 0
    lab = v.get("lab") or {}
    if not isinstance(lab.get("score"), (int, float)) or testers < MIN_TESTERS:
        return None
    if lab.get("playable"):  # every part of a Playable score must be measured
        gta, need = v.get("gta") or {}, v.get("need") or {}
        for part, fields in PART_FIELDS.items():
            if not any(isinstance(gta.get(f), (int, float)) for f in fields) and need.get(part) != 0:
                return None
    gta = v.get("gta") or {}
    return {"score": lab["score"], "testers": testers, "fps": gta.get("fps"), "render": gta.get("render"), "rt": mode}


def board(data):
    """{id: entry} for every build on the race, in its best counting mode."""
    out = {}
    for bid, b in (data.get("builds") or {}).items():
        if (b.get("status") or "testing") != "testing":
            continue
        # shortcut: builds just taken off GitHub (tracker.json nukedBuilds) stay here until the Lab's next run, ~15 min.
        views = [v for v in (mode_view(b, m) for m in ("on", "off")) if v]
        if views:
            best = max(views, key=lambda v: (v["score"], v["testers"]))
            out[bid] = {**best, "name": b.get("name") or bid, "repo": b.get("repo") or ""}
    return out


def leader(scores):
    return max(scores, key=lambda i: (scores[i]["score"], scores[i]["testers"]), default=None)


def details(e, rank):
    bits = [f"#{rank}", f"{e['testers']} testers"]
    if e.get("fps") is not None:
        bits.append(f"{e['fps']} fps")
    if e.get("render") is not None:
        bits.append(f"looks {round(e['render'] * 100)}% like console")
    bits.append(f"RT {e['rt']}")
    line, repo = " · ".join(bits), e["repo"]
    if "/" not in repo:
        return line
    return f"{line}\nhttps://{repo}" if "." in repo.split("/")[0] else f"{line}\nhttps://github.com/{repo}"


def changes(old, new):
    """(title, body) for percentage changes and lead changes only; None if nothing worth a ping."""
    ranked = sorted(new, key=lambda i: (-new[i]["score"], -new[i]["testers"]))
    rank = {i: n + 1 for n, i in enumerate(ranked)}
    lines, title = [], None
    was, now = leader(old), leader(new)
    if now and now != was:
        e = new[now]
        prev = f" (was {old[was]['name']} {old[was]['score']}%)" if was in old else ""
        title = f"{e['name']} takes the lead ({e['score']}%)"
        moved = now in old and old[now]["score"] != e["score"]  # its % line below carries the details
        lines.append(f"🏆 NEW LEADER: {e['name']} {e['score']}%{prev}" + ("" if moved else f"\n{details(e, 1)}"))
    for i in ranked:
        if i in old and old[i]["score"] != new[i]["score"]:
            e, a, b = new[i], old[i]["score"], new[i]["score"]
            arrow = "📈" if b > a else "📉"
            lines.append(f"{arrow} {e['name']}: {a}% → {b}% ({b - a:+.1f})\n{details(e, rank[i])}")
    if not lines:
        return None
    return title or (lines[0].split("\n")[0] if len(lines) == 1 else f"PortWatch: {len(lines)} scores changed"), "\n\n".join(lines)


def notify(title, body):
    req = urllib.request.Request(
        f"https://ntfy.sh/{os.environ['NTFY_TOPIC']}",
        data=body.encode("utf-8"),
        headers={"Title": title.encode("ascii", "replace").decode()},  # headers must stay ASCII; emojis go in the body
    )
    urllib.request.urlopen(req, timeout=30)


def full_board(scores):
    ranked = sorted(scores, key=lambda i: (-scores[i]["score"], -scores[i]["testers"]))
    lines = [f"{n}. {scores[i]['name']}: {scores[i]['score']}% ({scores[i]['testers']} testers)" for n, i in enumerate(ranked, 1)]
    return "PortWatch: full board", "\n".join(lines) or "Board is empty right now."


def main():
    new = board(fetch())
    if os.environ.get("FULL") == "true":  # manual "send full board" run
        notify(*full_board(new))
    if not os.path.exists(STATE):
        top = leader(new)
        msg = f"Leader right now: {new[top]['name']} {new[top]['score']}%" if top else "Board is empty right now."
        notify("PortWatch: tracking %", msg + "\nYou'll only hear when a % changes or the lead changes.")
    else:
        msg = changes(json.load(open(STATE, encoding="utf-8")), new)
        if msg:
            notify(*msg)
    json.dump(new, open(STATE, "w", encoding="utf-8"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
