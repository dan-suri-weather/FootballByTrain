"""Refresh fixtures.json. GitHub runs this every night (see .github/workflows/update.yml). Standard library only."""
import json, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

ESPN = [("eng.1", "Premier League", 1), ("eng.2", "Championship", 2), ("eng.3", "League One", 3),
        ("eng.4", "League Two", 4), ("eng.5", "National League", 5)]
LIVESCORE = [("england/national-league-north", "National League North", 6),
             ("england/northern-premier-division", "Northern Premier", 7),
             ("england/southern-premier-division-central", "Southern Premier Central", 7),
             ("england/southern-premier-division-south", "Southern Premier South", 7),
             ("wales/cymru-premier", "Cymru Premier", "W1")]


def get_json(url, agent="Mozilla/5.0"):
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def uk(dt):
    """UTC -> UK local time (no tz database needed)."""
    def last_sunday(y, m):
        d = datetime(y, m, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return dt + timedelta(hours=1 if last_sunday(dt.year, 3) <= dt < last_sunday(dt.year, 10) else 0)


def fixtures(grounds):
    out, problems = set(), []
    today = date.today()
    end_year = today.year + (1 if today.month >= 7 else 0)
    months, y, m = [], today.year, today.month
    while (y, m) <= (end_year, 5):
        months.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    def add(league, when, home, away):
        if home in grounds and when.date() >= today:
            out.add((league, when.strftime("%Y-%m-%d"), when.strftime("%H:%M"), home, away))

    for slug, league, _ in ESPN:
        for month in months:
            try:
                d = get_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={month}&limit=500")
            except Exception as e:
                problems.append(f"{league} {month}: {e}")
                continue
            for ev in d.get("events", []):
                side = {c["homeAway"]: c["team"]["displayName"] for c in ev["competitions"][0]["competitors"]}
                when = datetime.strptime(ev["date"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
                add(league, uk(when), side["home"], side["away"])
    for path, league, _ in LIVESCORE:
        try:
            d = get_json(f"https://prod-cdn-public-api.livescore.com/v1/api/app/stage/soccer/{path}/0?MD=1")
        except Exception as e:
            problems.append(f"{league}: {e}")
            continue
        for ev in (e for s in d.get("Stages", []) for e in s.get("Events", [])):
            if ev.get("Eps") in ("Postp.", "Canc."):
                continue
            when = datetime.strptime(str(ev["Esd"]), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            add(league, uk(when), ev["T1"][0]["Nm"], ev["T2"][0]["Nm"])
    return sorted(out, key=lambda x: (x[1], x[2], x[0], x[3])), problems


if __name__ == "__main__":
    grounds = json.loads((HERE / "data.json").read_text(encoding="utf-8"))["grounds"]
    rows, problems = fixtures(grounds)
    if problems:
        sys.exit("fixtures.json left unchanged, some downloads failed:\n  " + "\n  ".join(problems))
    (HERE / "fixtures.json").write_text(json.dumps(dict(updated=date.today().isoformat(), fixtures=rows), ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"fixtures.json updated: {len(rows)} home fixtures for {len({r[3] for r in rows})} of {len(grounds)} clubs.")
