"""Roma Earth: bounded, resumable public-source collection (Python 3.11+)."""
import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import time
import urllib.parse as url
import urllib.request as req
import urllib.error as err
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

class SafeRedirect(req.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        old, new = url.urlsplit(request.full_url), url.urlsplit(newurl)
        if new.scheme not in ("http", "https"):
            raise ValueError("Unsupported redirect scheme")
        if request.has_header("Authorization") and (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise ValueError("Cross-origin authenticated redirect")
        if "key=" in old.query:
            raise ValueError("Redirect of API key request blocked")
        return super().redirect_request(request, fp, code, msg, headers, newurl)

def get(endpoint, params=None, headers=None):
    if url.urlsplit(endpoint).scheme not in ("http", "https"):
        raise ValueError("HTTP(S) only")
    if params:
        endpoint += ("&" if "?" in endpoint else "?") + url.urlencode(params)
    request = req.Request(endpoint, headers={"User-Agent": "RomaEarth/0.1 (public research collector)", **(headers or {})})
    with req.build_opener(SafeRedirect()).open(request, timeout=25) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Response exceeds size limit")
        return body

def get_json(*args, **kwargs):
    return json.loads(get(*args, **kwargs))

def item(link, title, description="", published="", extra=None):
    if not isinstance(link, str) or url.urlsplit(link).scheme not in ("http", "https"):
        return None
    return {"url": url.urldefrag(link)[0], "title": str(title or ""),
            "description": str(description or ""), "published": str(published or ""),
            "metadata": extra or {}}

def feed(endpoint, params=None):
    root = ET.fromstring(get(endpoint, params))
    entries = root.findall(".//item") + root.findall(".//{*}entry")
    out = []
    for e in entries:
        def value(*names):
            for name in names:
                node = e.find(name)
                if node is not None:
                    return "".join(node.itertext()).strip()
            return ""
        link = value("link")
        for node in e.findall("{*}link"):
            if node.get("href") and node.get("rel", "alternate") == "alternate":
                link = node.get("href")
                break
        out.append(item(link, value("title", "{*}title"),
                        value("description", "{*}summary", "{*}content"),
                        value("pubDate", "{*}published", "{*}updated")))
    return [x for x in out if x]

def page(source, query, cursor):
    kind = source["kind"]
    n = int(cursor or 1) if kind != "youtube" else 1
    if kind == "rss":
        return feed(source["url"]), None
    if kind == "github":
        headers = {"Accept": "application/vnd.github+json"}
        if os.getenv("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        data = get_json("https://api.github.com/search/repositories",
                        {"q": query, "sort": "updated", "per_page": 50, "page": n}, headers)
        rows = data["items"]
        return [item(x["html_url"], x["full_name"], x.get("description"), x.get("updated_at"),
                     {"stars": x.get("stargazers_count"), "language": x.get("language")}) for x in rows], str(n + 1) if len(rows) == 50 and n < 20 else None
    if kind == "arxiv":
        rows = feed("https://export.arxiv.org/api/query", {"search_query": query,
                     "start": (n - 1) * 25, "max_results": 25, "sortBy": "submittedDate",
                     "sortOrder": "descending"})
        return rows, str(n + 1) if len(rows) == 25 else None
    if kind == "searx":
        data = get_json(source["url"].rstrip("/") + "/search",
                        {"q": query, "format": "json", "pageno": n})
        rows = data["results"]
        return [item(x.get("url"), x.get("title"), x.get("content"), x.get("publishedDate"),
                     {"engine": x.get("engine")}) for x in rows], str(n + 1) if rows else None
    if kind == "youtube":
        key = os.getenv("YOUTUBE_API_KEY")
        if not key:
            raise ValueError("YOUTUBE_API_KEY is required")
        params = {"part": "snippet", "maxResults": 50, "key": key}
        if cursor:
            params["pageToken"] = cursor
        if source.get("uploads_playlist"):
            endpoint = "playlistItems"
            params["playlistId"] = source["uploads_playlist"]
        else:
            endpoint = "search"
            params.update({"type": "video", "q": query, "order": source.get("order", "relevance")})
            if source.get("channel_id"):
                params["channelId"] = source["channel_id"]
        data = get_json("https://www.googleapis.com/youtube/v3/" + endpoint, params)
        out = []
        for x in data["items"]:
            s = x["snippet"]
            vid = (s.get("resourceId") or x.get("id") or {}).get("videoId")
            if vid:
                out.append(item("https://www.youtube.com/watch?v=" + vid, s.get("title"),
                                s.get("description"), s.get("publishedAt"),
                                {"channel_id": s.get("channelId"), "channel": s.get("channelTitle")}))
        return out, data.get("nextPageToken")
    raise ValueError("Unknown source kind: " + kind)

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
 url TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
 published TEXT NOT NULL, metadata TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence(
 topic TEXT NOT NULL, source TEXT NOT NULL, query TEXT NOT NULL, url TEXT NOT NULL,
 first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, observation TEXT NOT NULL,
 PRIMARY KEY(topic, source, query, url), FOREIGN KEY(url) REFERENCES documents(url));
CREATE TABLE IF NOT EXISTS request_budget(
 day TEXT NOT NULL, source TEXT NOT NULL, requests INTEGER NOT NULL,
 PRIMARY KEY(day,source));
CREATE TABLE IF NOT EXISTS progress(
 topic TEXT NOT NULL, source TEXT NOT NULL, query TEXT NOT NULL, mode TEXT NOT NULL,
 cursor TEXT, done INTEGER NOT NULL DEFAULT 0, pages INTEGER NOT NULL DEFAULT 0,
 failures INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0,
 PRIMARY KEY(topic, source, query, mode));
"""

def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db

def collect(db, topic, source, query, mode, fetch=page):
    key = (topic, source["id"], query, mode)
    db.execute("INSERT OR IGNORE INTO progress(topic,source,query,mode) VALUES(?,?,?,?)", key)
    db.commit()
    cursor, done, pages, failures, due = db.execute(
        "SELECT cursor,done,pages,failures,due FROM progress WHERE topic=? AND source=? AND query=? AND mode=?", key).fetchone()
    if done or due > time.time():
        return False
    day = now()[:10]
    # Reserve an attempt before network I/O, including failed requests.
    with db:
        db.execute("INSERT OR IGNORE INTO request_budget VALUES(?,?,0)", (day, source["id"]))
        changed = db.execute("UPDATE request_budget SET requests=requests+1 WHERE day=? AND source=? AND requests<?",
                             (day, source["id"], int(source.get("daily_requests", 500)))).rowcount
    if not changed:
        return False
    try:
        rows, nxt = fetch(source, query, cursor)
        if nxt is not None and nxt == cursor:
            raise ValueError("Pagination cursor did not advance")
    except (err.URLError, TimeoutError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
        # Do not print exception bodies or URLs that can contain API keys.
        code = getattr(exc, "code", None)
        delay = min(3600, 30 * 2 ** min(failures, 7))
        if code in (403, 429):
            delay = max(delay, 900)
        if isinstance(exc, err.HTTPError):
            retry = exc.headers.get("Retry-After", "")
            if retry.isdigit():
                delay = max(delay, int(retry))
        with db:
            db.execute("UPDATE progress SET failures=failures+1,due=? WHERE topic=? AND source=? AND query=? AND mode=?",
                       (time.time() + delay, *key))
        print(f"Retry later: {source['id']} ({type(exc).__name__}, status={code})", file=sys.stderr)
        return True
    stamp = now()
    with db:
        for x in filter(None, rows):
            db.execute("""INSERT INTO documents VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(url) DO UPDATE SET title=excluded.title,description=excluded.description,
                published=excluded.published,metadata=excluded.metadata,last_seen=excluded.last_seen""",
                       (x["url"], x["title"], x["description"], x["published"],
                        json.dumps(x["metadata"], ensure_ascii=False), stamp, stamp))
            db.execute("""INSERT INTO evidence VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(topic,source,query,url) DO UPDATE SET last_seen=excluded.last_seen,observation=excluded.observation""",
                       (topic, source["id"], query, x["url"], stamp, stamp, json.dumps(x, ensure_ascii=False)))
        # In watch mode, each cycle reads only the newest first page. Focus follows pagination.
        db.execute("""UPDATE progress SET cursor=?,done=?,pages=pages+1,failures=0,due=?
                      WHERE topic=? AND source=? AND query=? AND mode=?""",
                   (nxt if mode == "focus" else None, int(mode == "focus" and nxt is None),
                    time.time() + float(source.get("interval", 900) if mode == "watch" else source.get("focus_delay", 5)), *key))
    print(f"{mode} {topic} {source['id']}: {len(rows)} records", flush=True)
    return True

def jobs(config, topic, mode):
    profile = config["topics"][topic]
    for source in config["sources"]:
        if not source.get("enabled", True) or mode not in source.get("modes", ["watch", "focus"]):
            continue
        if source.get("topics") and topic not in source["topics"]:
            continue
        if source["kind"] == "rss" or source.get("uploads_playlist"):
            queries = [""]
        else:
            queries = profile.get("queries", {}).get(source["kind"], profile.get("queries", {}).get("default", []))
        for query in dict.fromkeys(queries):
            yield source, query

def run(db, config, topic, mode, budget, forever=False):
    topics = list(config["topics"]) if topic == "all" else [topic]
    tasks = [(t, source, query) for t in topics for source, query in jobs(config, t, mode)]
    if not tasks:
        raise ValueError("No enabled jobs for this topic/mode")
    # Round robin ensures that one source cannot consume the whole research budget.
    used = 0
    while used < budget or forever:
        attempted = False
        for t, source, query in tasks:
            if not forever and used >= budget:
                break
            if collect(db, t, source, query, mode):
                used += 1
                attempted = True
                time.sleep(max(1, float(source.get("request_delay", 3))))
        if not attempted:
            if not forever:
                break
            time.sleep(10)
    print(f"Requests attempted: {used}")

def status(db, topic):
    for source, query, mode, cursor, done, pages, failures, due in db.execute(
        "SELECT source,query,mode,cursor,done,pages,failures,due FROM progress WHERE topic=? ORDER BY mode,source,query", (topic,)):
        print(json.dumps({"source":source,"query":query,"mode":mode,"cursor":cursor,
                          "done":bool(done),"pages":pages,"failures":failures,
                          "next_attempt":dt.datetime.fromtimestamp(due,dt.timezone.utc).isoformat()},ensure_ascii=False))
    print(json.dumps({"unique_documents":db.execute("SELECT count(DISTINCT url) FROM evidence WHERE topic=?",(topic,)).fetchone()[0]}))

def export(db, topic):
    for (observation, source, query, first, last) in db.execute(
        "SELECT observation,source,query,first_seen,last_seen FROM evidence WHERE topic=? ORDER BY last_seen DESC", (topic,)):
        print(json.dumps({**json.loads(observation), "source": source, "query": query,
                          "first_seen": first, "last_seen": last}, ensure_ascii=False))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--db", default="data/roma.sqlite")
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("watch", "focus", "export", "status", "reset-focus"):
        p = sub.add_parser(mode)
        p.add_argument("topic")
        if mode in ("watch", "focus"):
            p.add_argument("--budget", type=int, default=50)
        if mode == "watch":
            p.add_argument("--forever", action="store_true")
    args = parser.parse_args()
    with connect(args.db) as db:
        if args.mode == "export":
            export(db, args.topic)
        elif args.mode == "status":
            status(db, args.topic)
        elif args.mode == "reset-focus":
            with db:
                db.execute("DELETE FROM progress WHERE topic=? AND mode='focus'", (args.topic,))
        else:
            config = json.loads(Path(args.config).read_text(encoding="utf-8"))
            if args.budget < 1:
                parser.error("--budget must be positive")
            run(db, config, args.topic, args.mode, args.budget, getattr(args, "forever", False))

if __name__ == "__main__":
    main()
