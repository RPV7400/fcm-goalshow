#!/usr/bin/env python3
"""Add new FC Midtjylland highlights to videos.json.

Reads the newest videos from FC Midtjylland's official "Highlights" playlist on
YouTube (its public RSS feed, no key needed), skips videos already in the list
or that YouTube does not allow to be embedded, and adds the rest.

Run by .github/workflows/update-videos.yml every day. Uses only the standard library.
"""
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

PLAYLIST = "PLV2ugxiwjrjQfft0fORg4_F1fIQZ07yOQ"  # FC Midtjylland: Highlights
FEED = f"https://www.youtube.com/feeds/videos.xml?playlist_id={PLAYLIST}"
VIDEOS = Path(__file__).resolve().parent.parent / "videos.json"
UA = {"User-Agent": "Mozilla/5.0 (fcm-goalshow updater)"}
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def fetch(url, data=None, headers=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def feed_entries():
    root = ET.fromstring(fetch(FEED))
    for e in root.findall("a:entry", NS):
        yield {
            "id": e.findtext("yt:videoId", namespaces=NS),
            "title": (e.findtext("a:title", namespaces=NS) or "").strip(),
            "date": (e.findtext("a:published", namespaces=NS) or "")[:10],
        }


def embeddable(vid):
    """YouTube's oEmbed answers only for public videos that may be embedded."""
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}")
    try:
        fetch(url)
        return True
    except Exception:
        return False


def length_seconds(vid):
    """Video length from YouTube's player API; 0 if YouTube does not answer."""
    body = json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": "2.20251201.00.00", "hl": "da", "gl": "DK"}},
                       "videoId": vid}).encode()
    try:
        data = json.loads(fetch("https://www.youtube.com/youtubei/v1/player", body, {"Content-Type": "application/json"}))
        return int(data.get("videoDetails", {}).get("lengthSeconds") or 0)
    except Exception:
        return 0


def season(date):
    """Danish football seasons run July to June: 2026-08-01 -> '26/27'."""
    y, m = int(date[:4]), int(date[5:7])
    start = y if m >= 7 else y - 1
    return f"{start % 100:02d}/{(start + 1) % 100:02d}"


def competition(title):
    t = title.lower()
    if re.search(r"målbonanza|goalshow|goal show|alle .*mål|all .*goals from", t):
        return "Goal show"
    if "pokal" in t:
        return "Pokalen"
    if re.search(r"\bucl\b|champions league", t):
        return "Champions League"
    if re.search(r"\buecl\b|conference league", t):
        return "Conference League"
    if re.search(r"\buel\b|europa league", t):
        return "Europa League"
    return "Superliga"


def sort_key(v):
    return (v["s"], 0 if v["x"] else 1, v["d"])


def write(videos):
    lines = ",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in videos)
    VIDEOS.write_text("[\n" + lines + "\n]\n", encoding="utf-8")


def main():
    videos = json.loads(VIDEOS.read_text(encoding="utf-8"))
    known = {v["id"] for v in videos}
    added = []
    for e in feed_entries():
        if not e["id"] or e["id"] in known or not e["date"]:
            continue
        if not embeddable(e["id"]):
            print(f"skip (not embeddable): {e['id']} {e['title']}")
            continue
        c = competition(e["title"])
        v = {"id": e["id"], "d": e["date"], "s": season(e["date"]), "t": e["title"],
             "l": length_seconds(e["id"]), "c": c, "x": c == "Goal show"}
        videos.append(v)
        known.add(v["id"])
        added.append(v)
    fixed = []
    for v in videos:  # fill in lengths YouTube did not give us last time
        if not v.get("l") and v not in added:
            n = length_seconds(v["id"])
            if n:
                v["l"] = n
                fixed.append(v)
    for v in added:
        if not v["l"]:
            print(f"note: no length yet for {v['id']}, will try again next run")
    if not added and not fixed:
        print("no new videos")
        return 0
    videos.sort(key=sort_key)
    write(videos)
    for v in added:
        print(f"added: {v['d']} {v['c']:<17} {v['t']}")
    for v in fixed:
        print(f"length found: {v['id']} {v['l']}s")
    print(f"total: {len(videos)} videos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
