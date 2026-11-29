import json, os, urllib.request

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


def item_of(p):
    return p[: p.index("]") + 1] if "]" in p else p


def short(v):
    s = str(v)
    return s if len(s) <= 80 else s[:77] + "..."


def summarize(old, new):
    a, b = flatten(old), flatten(new)
    added = sorted({item_of(p) for p in b if p not in a})
    removed = sorted({item_of(p) for p in a if p not in b})
    changed = [p for p in b if p in a and a[p] != b[p] and item_of(p) not in added]
    lines = []
    lines += [f"NEW: {p.lstrip('/')}" for p in added]
    lines += [f"REMOVED: {p.lstrip('/')}" for p in removed]
    lines += [f"{p.lstrip('/')}: {short(a[p])} -> {short(b[p])}" for p in changed]
    if len(lines) > 15:
        extra = len(lines) - 15
        lines = lines[:15] + [f"...and {extra} more changes"]
    return lines


def notify(title, body):
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}",
        data=body.encode("utf-8"),
        headers={"Title": title, "Click": "https://portwatch-vi.xyz/"},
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
