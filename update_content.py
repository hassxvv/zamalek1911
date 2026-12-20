#!/usr/bin/env python3
"""Scheduled content updater for Zamalek 1911.
News: Google News RSS search. Match data: API-Football (optional API key).
"""
import os, json, re, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from html import unescape

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
NOW = datetime.now(timezone.utc).isoformat()

def get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers=headers or {"User-Agent":"Mozilla/5.0 Zamalek1911NewsBot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", unescape(s)).strip()

def update_news():
    # Public Google News RSS search in Arabic; source link is preserved for attribution.
    query = urllib.parse.quote('الزمالك نادي الزمالك كرة القدم')
    url = f"https://news.google.com/rss/search?q={query}&hl=ar&gl=EG&ceid=EG:ar"
    root = ET.fromstring(get(url))
    items, seen = [], set()
    for item in root.findall(".//item"):
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        desc = clean(item.findtext("description"))
        pub = item.findtext("pubDate") or ""
        source_el = item.find("source")
        source = clean(source_el.text if source_el is not None else "Google News")
        if not title or not link or link in seen:
            continue
        seen.add(link)
        try: published = parsedate_to_datetime(pub).astimezone(timezone.utc).isoformat()
        except Exception: published = None
        # Google News results are treated as media coverage, not official club statements.
        items.append({"title":title, "summary":desc[:420], "url":link, "source":source,
                      "published":published, "category":"media"})
    items.sort(key=lambda x:x.get("published") or "", reverse=True)
    payload={"updated_at":NOW,"items":items[:40],"source":"Google News RSS"}
    (DATA/"news.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"News: {len(payload['items'])} items")

def update_matches():
    key=os.getenv("APIFOOTBALL_KEY","").strip()
    if not key:
        print("APIFOOTBALL_KEY not configured; keeping existing match data.")
        return
    # API-Football team search resolves the team ID dynamically, avoiding a hard-coded ID.
    base="https://v3.football.api-sports.io"
    headers={"x-apisports-key":key}
    try:
        data=json.loads(get(base+"/teams?search="+urllib.parse.quote("Zamalek"),headers))
        teams=data.get("response",[])
        if not teams:
            raise RuntimeError("Team search returned no Zamalek result")
        # Prefer exact English name match when available.
        team=next((x for x in teams if (x.get("team",{}).get("name","").lower()=="zamalek")),teams[0])
        team_id=team["team"]["id"]
        fixtures=json.loads(get(base+"/fixtures?team="+str(team_id)+"&last=8&next=8",headers))
        rows=[]
        for f in fixtures.get("response",[]):
            fx=f.get("fixture",{}); tm=f.get("teams",{}); goals=f.get("goals",{})
            home=tm.get("home",{}).get("name",""); away=tm.get("away",{}).get("name","")
            gh,ga=goals.get("home"),goals.get("away")
            score=(f"{gh} - {ga}" if gh is not None and ga is not None else "VS")
            rows.append({"home":home,"away":away,"score":score,
                         "date":fx.get("date"),"status":fx.get("status",{}).get("long",""),
                         "competition":f.get("league",{}).get("name","")})
        rows.sort(key=lambda x:x.get("date") or "")
        (DATA/"matches.json").write_text(json.dumps({"updated_at":NOW,"items":rows,"provider":"API-Football"},ensure_ascii=False,indent=2),encoding="utf-8")
        print(f"Matches: {len(rows)} items")
    except Exception as e:
        print("Match update failed; preserving previous data:",e)
        raise

if __name__=="__main__":
    update_news()
    update_matches()
