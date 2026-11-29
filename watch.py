import difflib, json, os, re, urllib.request

URL = "https://portwatch-vi.xyz/data/tracker.json"
STATE = "last.json"
TOPIC = os.environ["NTFY_TOPIC"]
IGNORE = {"updated", "updatedAt", "updated_at", "generated", "generatedAt",
          "lastUpdated", "last_updated", "fetchedAt", "timestamp"}
ID_KEYS = ("id", "slug", "name", "title", "repo", "url")


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "portwatch-notifier"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def key_for(item, i):
    if isinstance(item, dict):
        for k in ID_KEYS:
            if isinstance(item.get(k), (str, int)):
                return str(item[k])[:60]
    return f"#{i}"


def flatten(o, path=""):
    out = {}
    if isinstance(o, dict):
        for k, v in o.items():
            if k in IGNORE:
                continue
            out.update(flatten(v, f"{path}/{k}"))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out.update(flatten(v, f"{path}[{key_for(v, i)}]"))
    else:
        out[path] = o
    return out


def parse(p):
    m = re.match(r"^/?([^\[/]+)\[(.+?)\](.*)$", p)
    if m:
        section, item, rest = m.groups()
        return section, item, rest.strip("/").replace("/", " ")
    return "", p.lstrip("/"), ""


def item_of(p):
    return p[: p.index("]") + 1] if "]" in p else p


def short(v, n=80):
    s = str(v)
    return s if len(s) <= n else s[: n - 3] + "..."


def word_diff(a, b):
    aw, bw = a.split(), b.split()
    parts = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, aw, bw).get_opcodes():
        if tag == "equal":
            continue
        o, n = " ".join(aw[i1:i2]), " ".join(bw[j1:j2])
        parts.append(f"{o} → {n}" if o and n else (f"+ {n}" if n else f"- {o}"))
    return short("; ".join(parts), 160)


def describe(p, old, new):
    _, item, field = parse(p)
    name = f"{item} ({field})" if field else item
    if isinstance(old, str) and isinstance(new, str) and (len(old) > 40 or len(new) > 40):
        return f"{name}\nChanged: {word_diff(old, new)}\nNow: {short(new, 160)}"
    return f"{name}: {short(old, 40)} → {short(new, 40)}"


def summarize(old, new):
    a, b = flatten(old), flatten(new)
    added = sorted({item_of(p) for p in b if p not in a})
    removed = sorted({item_of(p) for p in a if p not in b})
    changed = [p for p in b if p in a and a[p] != b[p] and item_of(p) not in added]
    lines = []
    for p in added:
        s, i, _ = parse(p)
        lines.append(f"NEW in {s}: {i}" if s else f"NEW: {i}")
    for p in removed:
        s, i, _ = parse(p)
        lines.append(f"REMOVED from {s}: {i}" if s else f"REMOVED: {i}")
    lines += [describe(p, a[p], b[p]) for p in changed]
    if len(lines) > 12:
        lines = lines[:12] + [f"...and {len(lines) - 12} more changes"]
    return lines


def notify(title, body):
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}",
        data=body.encode("utf-8"),
        headers={"Title": title},
    )
    urllib.request.urlopen(req, timeout=30)


def main():
    new = fetch()
    if not os.path.exists(STATE):
        notify("PortWatch: tracking started", "You'll get a message here whenever the tracker changes.")
    else:
        old = json.load(open(STATE, encoding="utf-8"))
        lines = summarize(old, new)
        if lines:
            notify("PortWatch VI updated", "\n".join(lines))
    json.dump(new, open(STATE, "w", encoding="utf-8"), indent=1, sort_keys=True)


main()
