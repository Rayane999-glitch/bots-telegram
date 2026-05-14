#!/usr/bin/env python3
"""
reddit_export.py — Récupère les "top" images d'un subreddit et produit un JSON
compatible avec la commande /import du bot Sensei.

Avantages vs Discord :
- Aucune authentification (API JSON publique)
- Tri natif top / hot / best, sur day/week/month/year/all
- URLs d'images stables (pas d'expiration 24h)

Usage :
    python3 reddit_export.py
    python3 reddit_export.py --subreddit aww --sort top --time month --limit 100
"""

import os
import sys
import ssl
import json
import time
import html
import argparse
import urllib.request
import urllib.parse
import urllib.error

try:
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL_CTX = ssl.create_default_context()

UA = "Sensei-Reward-Importer/1.0 (personal-use)"

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def http_get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_SSL_CTX) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode()[:200]
        except Exception:
            pass
        return e.code, body
    except Exception as e:
        return None, str(e)


def extract_images(post):
    """Return (list_of_image_urls, upvotes, created_utc) for a Reddit post."""
    d = post.get("data", {})
    urls = []

    direct = d.get("url") or ""
    if d.get("post_hint") == "image" or direct.lower().split("?")[0].endswith(IMAGE_EXTS):
        urls.append(direct)

    if d.get("is_gallery") and d.get("media_metadata"):
        order = [g.get("media_id") for g in d.get("gallery_data", {}).get("items", []) if g.get("media_id")]
        for mid in order:
            meta = d["media_metadata"].get(mid) or {}
            if meta.get("status") != "valid":
                continue
            src = meta.get("s", {})
            u = src.get("u") or src.get("gif") or ""
            if u:
                urls.append(html.unescape(u))

    if not urls:
        prev = d.get("preview", {}).get("images", [])
        if prev:
            u = prev[0].get("source", {}).get("url", "")
            if u:
                urls.append(html.unescape(u))

    return urls, d.get("score", 0), d.get("created_utc", 0)


def fetch_subreddit(subreddit: str, sort: str, t: str, limit: int):
    posts = []
    after = None
    fetched = 0
    page = 0
    while fetched < limit:
        page += 1
        params = {"t": t, "limit": str(min(100, limit - fetched)), "raw_json": "1"}
        if after:
            params["after"] = after
        url = f"https://www.reddit.com/r/{subreddit}/{sort}.json?{urllib.parse.urlencode(params)}"
        print(f"  Page {page} (cumul {fetched})…")
        status, data = http_get_json(url)
        if status == 403:
            print("❌ Subreddit privé ou inaccessible (peut-être NSFW sans login).")
            sys.exit(1)
        if status == 404:
            print(f"❌ Subreddit r/{subreddit} introuvable.")
            sys.exit(1)
        if status == 429:
            print("⚠️  Rate-limit Reddit — pause 5s puis retry.")
            time.sleep(5)
            continue
        if status != 200 or not isinstance(data, dict):
            print(f"❌ Erreur {status}: {str(data)[:200]}")
            sys.exit(1)
        children = data.get("data", {}).get("children", [])
        if not children:
            break
        posts.extend(children)
        fetched += len(children)
        after = data.get("data", {}).get("after")
        if not after:
            break
        time.sleep(1.0)  # Reddit non-auth : ~1 req/s recommandé
    return posts


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--subreddit", help="Nom du subreddit (avec ou sans 'r/')")
    p.add_argument("--sort",   default="top", choices=["top", "hot", "new", "best", "rising"])
    p.add_argument("--time",   default="month", choices=["hour", "day", "week", "month", "year", "all"])
    p.add_argument("--limit",  type=int, default=100, help="Posts à examiner (def 100)")
    p.add_argument("--output", default="reddit_export.json")
    args = p.parse_args()

    sub = (args.subreddit or input("Subreddit (ex: aww, EarthPorn, japanpics, …) : ")).strip()
    sub = sub.replace("r/", "").replace("/r/", "").strip("/").lower()
    if not sub:
        print("❌ Subreddit requis.")
        sys.exit(1)

    print(f"\n📡 Fetching r/{sub} — sort={args.sort} time={args.time} limit={args.limit}\n")
    posts = fetch_subreddit(sub, args.sort, args.time, args.limit)
    print(f"\n✅ {len(posts)} posts récupérés.")

    out_messages = []
    img_count = 0
    for post in posts:
        urls, score, ts = extract_images(post)
        if not urls:
            continue
        atts = [{"url": u, "contentType": "image/jpeg"} for u in urls]
        img_count += len(urls)
        out_messages.append({
            "id": post.get("data", {}).get("id"),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
            "attachments": atts,
            "reactions": [{"count": score}],
        })

    print(f"🖼️  {img_count} images extraites de {len(out_messages)} posts.")

    if img_count == 0:
        print("\nAucune image trouvée. Essaie un subreddit plus image-heavy, ou --time week/all.")
        sys.exit(0)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump({"messages": out_messages}, f, ensure_ascii=False, indent=2)

    abs_path = os.path.abspath(args.output)
    print(f"\n💾 Sauvegardé : {abs_path}")
    print(f"\n📤 Envoie ce fichier au bot Sensei sur Telegram avec /import en légende.")
    print(f"   (Ou /import top 50 pour ne garder que les 50 plus upvotés)")
    print(f"\n✨ Bonus Reddit : les URLs sont stables, pas de course contre la montre.")


if __name__ == "__main__":
    main()
