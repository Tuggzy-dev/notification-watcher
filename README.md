# 📡 PortWatch Notifier

**Phone alerts for the [PortWatch VI](https://portwatch-vi.xyz) leaderboard: only when it matters.**

No spam for every small site update. You get a ping when:

- 📈 **A build's score changes:** `vodka: 93.6% → 94.0%`
- 🏆 **A new build takes the overall lead**
- 🎯 **A new build becomes the best one for your PC** (Windows + NVIDIA by default)

---

## What a notification looks like

```
🎯 NEW BEST FOR YOUR PC: vodka 94.0% (was victory-bogdy 93.7%)

📈 vodka: 93.6% → 94.0% (+0.4)
#2 · 830 testers · 29.4 fps · 88% console look
✅ Runs on your PC
https://github.com/skuza-oss/vodka
```

And the full board, on demand:

```
🎯 Best for you: victory-bogdy 93.7%

✅ YOUR PC (Windows + NVIDIA)
#2  victory-bogdy  93.7%
#3  vodka  93.6%
#4  vodka-rdna  92.4%

⛔ NOT FOR YOU
#1  PengVIn  97.2%  (Linux only, bad on NVIDIA)
```

## How it works

| | |
|---|---|
| ⏱️ **When** | Every 30 minutes, on GitHub Actions |
| 📊 **Data** | The site's own Lab scores (`data/community.json`), counted the same way the leaderboard counts them (25+ testers, every part measured) |
| 🖥️ **Your PC** | "Runs on" comes from testers' reports, like the site's badges: a brand needs 5+ reports and at least half the best frame rate |
| 🔔 **Pings** | Sent with [ntfy](https://ntfy.sh), free, no account needed |
| 💾 **Memory** | The last scores are kept in `scores.json` so it knows what changed |

## Set it up

1. Install the **ntfy** app ([iOS](https://apps.apple.com/app/ntfy/id1625396347) · [Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy)) and subscribe to a topic with a long, random name (anyone who knows the name can read it).
2. In this repo: **Settings → Secrets and variables → Actions → New secret**, named `NTFY_TOPIC`, with your topic name.
3. Done. The first run sends a "tracking %" message with the current leaders.

## Get the full board now

**Actions → PortWatch notifier → Run workflow**, tick **Send the whole leaderboard now**, then **Run**.

## Different PC?

Change two lines at the top of [`watch.py`](watch.py):

```python
MY_OS, MY_GPU = "Windows", "NVIDIA"   # or "Linux", "AMD"
```

---

<sub>Unofficial. Not affiliated with PortWatch VI. Scores belong to the PortWatch Lab community.</sub>
