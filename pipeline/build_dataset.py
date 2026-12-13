"""Build the Overwatch skin dataset from the Overwatch Fandom wiki.

Fetches hero skin tables, Battle Pass tier lists, Overwatch League (OWL) team
skins and Overwatch Champions Series (OWCS) Twitch Drop skins through the
MediaWiki API, then writes one row per skin to data/skins.csv.

Usage:
    python pipeline/build_dataset.py            # fetch fresh data
    python pipeline/build_dataset.py --cached   # reuse data/raw/*.json

Data source: https://overwatch.fandom.com (CC BY-SA 3.0).
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import re
import shutil
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "skins.csv"
META = ROOT / "data" / "meta.json"
PUBLISH_DIR = ROOT / "docs" / "data"  # copies served by the GitHub Pages dashboard
API = "https://overwatch.fandom.com/api.php"
USER_AGENT = "overwatch-skin-census/1.0 (portfolio data project)"

RARITY = {"c": "Common", "r": "Rare", "e": "Epic", "l": "Legendary", "u": "Ultra", "m": "Mythic"}


# --------------------------------------------------------------------------- fetching

def api(**params) -> dict:
    params.update(format="json", formatversion="2")
    req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    time.sleep(0.3)  # be polite to the wiki
    return data


def wikitext(page: str) -> str:
    return api(action="parse", page=page, prop="wikitext", redirects=1)["parse"]["wikitext"]


def html(page: str) -> str:
    return api(action="parse", page=page, prop="text", redirects=1)["parse"]["text"]


def fetch_all() -> dict:
    raw: dict = {}
    index = wikitext("Heroes skins")
    heroes = re.findall(r"\{\{(.+?) Skins\}\}", index)
    raw["skin_tables"] = {}
    for i in range(0, len(heroes), 25):
        chunk = heroes[i:i + 25]
        d = api(action="query", prop="revisions", rvprop="content", rvslots="main",
                titles="|".join(f"Template:{h} Skins" for h in chunk))
        for p in d["query"]["pages"]:
            name = p["title"][len("Template:"):-len(" Skins")]
            raw["skin_tables"][name] = p["revisions"][0]["slots"]["main"]["content"] if "revisions" in p else ""
    raw["heroes_page"] = wikitext("Heroes")
    raw["battle_pass"] = "\n".join(wikitext(p) for p in [
        "List of previous Battle Passes/2022-2026", "List of previous Battle Passes/2026", "Battle Pass"])
    raw["owl1_template"] = wikitext("Template:OWLSkinsHero/sandbox")
    raw["owl2_template"] = wikitext("Template:OWLSkinsHero2")
    raw["owl1_html"] = html("OWL Skins (Overwatch 1)")
    raw["owl2_html"] = html("OWL Skins (Overwatch 2)")
    raw["owcs_template"] = wikitext("Template:OWCS Skins")
    RAW.mkdir(parents=True, exist_ok=True)
    for key, value in raw.items():
        (RAW / f"{key}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return raw


def load_cached() -> dict:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in RAW.glob("*.json")}


# --------------------------------------------------------------------------- parsing helpers

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def arg(template_call: str, key: str) -> str | None:
    m = re.search(r"\|\s*" + key + r"\s*=\s*([^|}]*)", template_call)
    return m.group(1).strip() if m else None


def rarity_of(header: str) -> str:
    m = re.search(r"\{\{\s*(?:rl|raritylink)\s*\|\s*(?:rarity\s*=\s*)?([A-Za-z]+)", header, re.I)
    return RARITY.get(m.group(1)[0].lower(), "Common") if m else "Common"


def price_of(header: str) -> tuple[str, int]:
    """Currency and price from a skin table heading."""
    h = header.replace(",", "")
    for currency, pattern in [("coins", r"\{\{Coins\}\}\s*(\d+)"), ("credits", r"\{\{Credits\}\}\s*(\d+)"),
                              ("prisms", r"\{\{Mythic Prisms\}\}\s*(\d+)"),
                              ("league_tokens", r"\{\{League[ _]Tokens\}\}\s*(\d+)")]:
        m = re.search(pattern, h)
        if m:
            return currency, int(m.group(1))
    if "Twitch Drop" in h:
        return "twitch_drop", 0
    if "Battle Pass" in h:
        return "battle_pass", 0
    if "Free" in h:
        return "free", 0
    if "Locked" in h:
        return "unavailable", 0
    if "Bits" in h:
        return "twitch", 0
    return "other", 0


def parse_skin_table(text: str):
    """Yield (skin name, header text) for each skin in a hero's skin table.

    Tables are built from CTS (sub-header) and CPB (picture) templates. Headers
    on one row each span `c` columns (default: the rest of the row); the skins
    on the following rows sit under whichever header covers their column.
    """
    headers, building, col = [], False, 0
    for line in (x.strip() for x in text.splitlines()):
        if line.startswith("{{CTS"):
            if not building:
                headers, building = [], True
            m = re.search(r"\|c=(\d+)", re.sub(r"\{\{[^{}]*\}\}", "", line[5:]))
            span = int(m.group(1)) if m else 200
            headers.append((line, span, sum(h[1] for h in headers)))
            col = 0
        elif line.startswith("{{CPB"):
            building = False
            c = arg(line, "c")
            span = int(c) if c and c.isdigit() else 1
            name = (arg(line, "n") or "").replace("‎", "").strip()
            header = next((h[0] for h in headers if h[2] <= col < h[2] + h[1]), "")
            yield name, header
            col += span
        elif line.startswith("|-"):
            col = 0


def parse_roles(heroes_page: str) -> dict[str, str]:
    table = heroes_page[heroes_page.find("==List of Heroes by release date"):]
    table = table[:table.find("|}")]
    roles = {}
    for row in table.split("\n|-"):
        hero = re.search(r"'''\[\[([^\]|]+)", row)
        role = re.search(r"'''(Tank|Damage|Support)'''", row) or re.search(r"(Tank|Damage|Support)", row)
        if hero and role:
            roles[hero.group(1)] = role.group(1)
    return roles


def parse_battle_pass(text: str):
    """Map (hero, skin) -> (season, track) and count premium skins per season."""
    sections = re.split(r"\n==\s*([^=\n][^\n]*?)\s*==\s*\n", text)
    mapping = {}
    for i in range(1, len(sections), 2):
        season = sections[i].strip()
        if not season.startswith("Season"):
            continue
        if re.match(r"Season [123]:", season):
            season = "Reign of Talon " + season
        for row in sections[i + 1].split("\n|-"):
            cells = re.split(r"\n\|(?!-|\})", row)
            tier = next((j for j, c in enumerate(cells) if c.strip().isdigit()), None)
            if tier is None or len(cells) < tier + 2:
                continue
            for track, cell in zip(("free", "premium"), cells[tier + 1:tier + 3]):
                for m in re.finditer(r"\{\{rl\|(\w)\|([^|}]+)\|skin(?:\|([^|}]+))?\}\}", cell, re.I):
                    mapping[(norm(m.group(3) or ""), norm(m.group(2)))] = (season, track)
    return mapping


# --------------------------------------------------------------------------- build

def build(raw: dict, snapshot: dt.date) -> tuple[list[dict], list[str]]:
    roles = parse_roles(raw["heroes_page"])
    meta = json.loads((ROOT / "pipeline" / "release_dates.json").read_text(encoding="utf-8"))
    missing = sorted(h for h, table in raw["skin_tables"].items() if table.strip() and "{{CPB" in table and h not in meta)

    def hero_info(hero):
        released = meta[hero]
        years = (snapshot - dt.date.fromisoformat(released)).days / 365.25
        return released, round(years, 2)

    rows = []
    for hero, table in raw["skin_tables"].items():
        if not table or hero not in meta:
            continue  # heroes without a skin list yet (e.g. D.Mon)
        released, years = hero_info(hero)
        for name, header in parse_skin_table(table):
            currency, price = price_of(header)
            if name in ("OWCS", "Away OWCS"):
                currency = "twitch_drop"
            rows.append(dict(hero=hero, role=roles.get(hero, ""), skin=name, rarity=rarity_of(header),
                             collection="hero", currency=currency, price=price, season="", track="",
                             season_premium_skins="", released=released, years=years))

    # Battle Pass: season, track and how many premium skins share the pass price
    bp = parse_battle_pass(raw["battle_pass"])
    for r in rows:
        if r["currency"] == "battle_pass":
            r["season"], r["track"] = bp.get((norm(r["hero"]), norm(r["skin"])), ("Unmatched", "premium"))
    per_season = collections.Counter(r["season"] for r in rows if r["track"] == "premium" and r["season"] != "Unmatched")
    average = round(sum(per_season.values()) / len(per_season), 1)
    for r in rows:
        if r["track"] == "premium":
            r["season_premium_skins"] = per_season.get(r["season"], average)

    # OWCS team skins (Twitch Drops), skipping heroes whose table already lists them
    has_owcs = {r["hero"] for r in rows if r["skin"] in ("OWCS", "Away OWCS")}
    side = "Home"
    for line in raw["owcs_template"].splitlines():
        if "{{CTS|n=Away" in line:
            side = "Away"
        m = re.match(r"\{\{CPB\|h=[^|]*\|n=([^|]+)\|", line)
        if m and m.group(1) in meta and m.group(1) not in has_owcs:
            hero = m.group(1)
            released, years = hero_info(hero)
            rows.append(dict(hero=hero, role=roles.get(hero, ""), skin="OWCS" if side == "Home" else "Away OWCS",
                             rarity="Rare", collection="owcs", currency="twitch_drop", price=0, season="", track="",
                             season_premium_skins="", released=released, years=years))

    # OWL team skins: count what each hero's rendered section actually shows
    for key, price, suffix in (("owl1_html", 100, " (OW1)"), ("owl2_html", 150, "")):
        for part in re.split(r"<h2[^>]*>", raw[key])[1:]:
            hero = re.sub("<[^>]+>", "", part.split("</h2>")[0]).replace("[]", "").strip()
            if hero not in meta:
                continue
            released, years = hero_info(hero)
            body = part.split("</h2>", 1)[1]
            for name in re.findall(r"<td[^>]*width:11%[^>]*>.*?<b>(.*?)</b>", body, re.S):
                rows.append(dict(hero=hero, role=roles.get(hero, ""), skin=re.sub("<[^>]+>", "", name).strip() + suffix,
                                 rarity="Epic", collection="owl_team", currency="league_tokens", price=price,
                                 season="", track="", season_premium_skins="", released=released, years=years))
    return rows, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cached", action="store_true", help="reuse data/raw instead of fetching")
    args = ap.parse_args()
    if args.cached:
        raw = load_cached()
        snapshot = dt.date.fromisoformat(json.loads(META.read_text(encoding="utf-8"))["snapshot_date"])
    else:
        raw = fetch_all()
        snapshot = dt.date.today()
    rows, missing = build(raw, snapshot)
    if len(rows) < 1000:
        raise SystemExit(f"Only {len(rows)} skins parsed; the wiki layout may have changed. Not writing output.")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    META.write_text(json.dumps({"snapshot_date": snapshot.isoformat(), "skins": len(rows),
                                "heroes_missing_release_date": missing}, indent=1) + "\n", encoding="utf-8")
    PUBLISH_DIR.mkdir(parents=True, exist_ok=True)
    for src in (OUT, ROOT / "data" / "prices.csv", META):
        shutil.copyfile(src, PUBLISH_DIR / src.name)

    counts = collections.Counter(r["collection"] for r in rows)
    print(f"Wrote {len(rows)} skins to {OUT.relative_to(ROOT)} (snapshot {snapshot}): {dict(counts)}")
    if missing:
        print("WARNING: heroes with skins but no release date in pipeline/release_dates.json "
              f"(left out until added): {', '.join(missing)}")


if __name__ == "__main__":
    main()
