import json, os, re, urllib.request

# The race on the site is scored from community.json (PortWatch Lab), not tracker.json.
URL = "https://portwatch-vi.xyz/data/community.json"
ENGINE = "https://portwatch-vi.xyz/assets/js/lab-engine.js"  # holds the site's hand-set Linux-only list
STATE = "scores.json"
MIN_TESTERS = 25  # site's LAB_MIN_TESTERS: below this a mode isn't on the board
PART_FIELDS = {"perf": ["fps"], "render": ["render"], "memory": ["vramGb", "ramGb"]}
MY_OS, MY_GPU = "Windows", "NVIDIA"
MIN_REPORTS, WORKS_SHARE = 5, 0.5  # site's LAB_GPU_MIN_REPORTS / LAB_GPU_SHARE


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "portwatch-notifier"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def fetch():
    return json.loads(get(URL))


def fetch_platforms():
    """{build id: 'Linux'} from the site's LAB_PLATFORMS; {} if it can't be read (reports decide then)."""
    try:
        m = re.search(r"LAB_PLATFORMS\s*=\s*\{([^}]*)\}", get(ENGINE))
        return dict(re.findall(r"'?([\w-]+)'?\s*:\s*'(\w+)'", m.group(1))) if m else {}
    except Exception:
        return {}


def runs_on(b, key, names):
    """{name: works?} like the site's runsOnFrom: judged with RT off if enough reports, else RT on, vs the best."""
    rows, best = {}, {}
    for m in ("off", "on"):
        src = b if b.get("rt") == m else (b.get("modes") or {}).get(m) or {}
        rows[m] = {n: x for n, x in (src.get(key) or {}).items()
                   if n in names and (x or {}).get("reports", 0) >= MIN_REPORTS and isinstance(x.get("fps"), (int, float))}
        best[m] = max((x["fps"] for x in rows[m].values()), default=0)
    out = {}
    for n in names:
        mode = next((m for m in ("off", "on") if n in rows[m]), None)
        if mode:
            out[n] = rows[mode][n]["fps"] >= best[mode] * WORKS_SHARE
    return out


def platform(b, bid, platforms):
    gpus = runs_on(b, "byVendor", ["AMD", "NVIDIA", "Intel"])
    if bid in platforms:
        systems = {platforms[bid]: True}
    else:  # site: a Windows build unless its Windows reports say it runs badly
        systems = runs_on(b, "byOs", ["Windows", "Linux"])
        systems.setdefault("Windows", True)
    return {"os": systems, "only": bid in platforms, "gpu": gpus, "mine": systems.get(MY_OS) is True and gpus.get(MY_GPU) is True}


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


def board(data, platforms=None):
    """{id: entry} for every build on the race, in its best counting mode."""
    platforms = platforms or {}
    out = {}
    for bid, b in (data.get("builds") or {}).items():
        if (b.get("status") or "testing") != "testing":
            continue
        # shortcut: builds just taken off GitHub (tracker.json nukedBuilds) stay here until the Lab's next run, ~15 min.
        views = [v for v in (mode_view(b, m) for m in ("on", "off")) if v]
        if views:
            best = max(views, key=lambda v: (v["score"], v["testers"]))
            out[bid] = {**best, **platform(b, bid, platforms), "name": b.get("name") or bid, "repo": b.get("repo") or ""}
    return out


def leader(scores, mine=False):
    pool = [i for i in scores if scores[i].get("mine")] if mine else scores
    return max(pool, key=lambda i: (scores[i]["score"], scores[i]["testers"]), default=None)


def why_not(e):
    """Short reason a build isn't for a Windows + NVIDIA PC; '' if it is."""
    if e.get("mine"):
        return ""
    os_, gpu = e.get("os", {}), e.get("gpu", {})
    bits = []
    if os_.get(MY_OS) is not True:
        bits.append(f"{next(iter(os_), '?')} only" if e.get("only") else f"bad on {MY_OS}")
    if MY_GPU not in gpu:
        bits.append(f"{MY_GPU} untested")
    elif not gpu[MY_GPU]:
        bits.append(f"bad on {MY_GPU}")
    return ", ".join(bits)


def details(e, rank):
    bits = [f"#{rank}", f"{e['testers']} testers"]
    if e.get("fps") is not None:
        bits.append(f"{e['fps']} fps")
    if e.get("render") is not None:
        bits.append(f"{round(e['render'] * 100)}% console look")
    fit = f"⛔ Not for you: {why_not(e)}" if why_not(e) else "✅ Runs on your PC"
    lines, repo = [" · ".join(bits), fit], e["repo"]
    if "/" in repo:
        lines.append(f"https://{repo}" if "." in repo.split("/")[0] else f"https://github.com/{repo}")
    return "\n".join(lines)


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
    was_m, now_m = leader(old, True), leader(new, True)
    if now_m and now_m != was_m and now_m != now:
        e = new[now_m]
        prev = f" (was {old[was_m]['name']} {old[was_m]['score']}%)" if was_m in old else ""
        title = title or f"{e['name']} is now best for your PC ({e['score']}%)"
        moved = now_m in old and old[now_m]["score"] != e["score"]
        lines.append(f"🎯 NEW BEST FOR YOUR PC: {e['name']} {e['score']}%{prev}" + ("" if moved else f"\n{details(e, rank[now_m])}"))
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
    if not ranked:
        return "PortWatch: full board", "Board is empty right now."
    row = lambda n, i: f"#{n}  {scores[i]['name']}  {scores[i]['score']}%"
    yours = [row(n, i) for n, i in enumerate(ranked, 1) if scores[i].get("mine")]
    others = [f"{row(n, i)}  ({why_not(scores[i])})" for n, i in enumerate(ranked, 1) if not scores[i].get("mine")]
    parts = []
    if yours:
        top = scores[leader(scores, True)]
        parts.append(f"🎯 Best for you: {top['name']} {top['score']}%")
        parts.append("✅ YOUR PC (Windows + NVIDIA)\n" + "\n".join(yours))
    if others:
        parts.append("⛔ NOT FOR YOU\n" + "\n".join(others))
    return "PortWatch: full board", "\n\n".join(parts)


def main():
    new = board(fetch(), fetch_platforms())
    if os.environ.get("FULL") == "true":  # manual "send full board" run
        notify(*full_board(new))
    if not os.path.exists(STATE):
        top = leader(new)
        msg = f"Leader right now: {new[top]['name']} {new[top]['score']}%" if top else "Board is empty right now."
        mine = leader(new, True)
        msg += f"\nBest for Windows + NVIDIA: {new[mine]['name']} {new[mine]['score']}%" if mine else ""
        notify("PortWatch: tracking %", msg + "\nYou'll only hear when a % changes or the lead changes.")
    else:
        msg = changes(json.load(open(STATE, encoding="utf-8")), new)
        if msg:
            notify(*msg)
    json.dump(new, open(STATE, "w", encoding="utf-8"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
