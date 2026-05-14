#!/usr/bin/env python3
"""
discord_export.py — Récupère les images d'un channel Discord et produit un JSON
compatible avec la commande /import du bot Sensei.

Ton token Discord ne quitte JAMAIS ton Mac. Le script lit Discord, écrit un JSON
local que tu envoies ensuite au bot Telegram.

Usage :
    python3 discord_export.py
    (le script te demande token, channel ID et nombre de jours interactivement)

Ou en ligne de commande :
    python3 discord_export.py --token 'XXX' --channel 'ID' --days 30 --output channel.json
"""

import os
import sys
import ssl
import json
import time
import argparse
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timedelta, timezone

# macOS' python.org Python ships without CA certs wired up; use certifi if present.
try:
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL_CTX = ssl.create_default_context()


def http_get(url: str, token: str):
    req = urllib.request.Request(url, headers={"Authorization": token, "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_SSL_CTX) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode()[:300]
        except Exception:
            pass
        return e.code, body
    except Exception as e:
        return None, str(e)


def fetch_messages(token: str, channel_id: str, days: int):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    base   = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    all_msgs = []
    before = None
    page   = 0

    while True:
        page += 1
        params = {"limit": "100"}
        if before:
            params["before"] = before
        url = f"{base}?{urllib.parse.urlencode(params)}"

        status, data = http_get(url, token)
        if status == 401:
            print("❌ Token Discord invalide ou expiré.")
            print("   → Récupère un nouveau token : Discord web → F12 → Network → Authorization header")
            sys.exit(1)
        if status == 403:
            print("❌ Pas d'accès à ce channel.")
            sys.exit(1)
        if status != 200:
            print(f"❌ Erreur {status} : {data[:200] if isinstance(data, str) else data}")
            sys.exit(1)

        if not data:
            break

        oldest_ts = data[-1]["timestamp"]
        oldest_dt = datetime.fromisoformat(oldest_ts.replace("Z", "+00:00"))
        all_msgs.extend(data)
        print(f"  Page {page} : {len(data)} msgs (oldest {oldest_ts[:10]}, total cumul {len(all_msgs)})")

        if oldest_dt < cutoff:
            break
        before = data[-1]["id"]
        time.sleep(0.5)  # politesse rate limit Discord

    # Filter par date
    all_msgs = [
        m for m in all_msgs
        if datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")) >= cutoff
    ]
    return all_msgs


def to_dce_format(messages):
    out = []
    for m in messages:
        atts = []
        for a in m.get("attachments", []):
            ct = (a.get("content_type") or "").lower()
            url = a.get("url") or ""
            looks_like_image = ct.startswith("image/") or url.lower().split("?")[0].endswith(
                (".jpg", ".jpeg", ".png", ".webp", ".gif")
            )
            if not looks_like_image:
                continue
            atts.append({
                "url": url,
                "contentType": ct or "image/jpeg",
                "fileName": a.get("filename"),
            })
        if not atts:
            continue
        reactions_total = sum(r.get("count", 0) for r in m.get("reactions", []))
        out.append({
            "id": m.get("id"),
            "timestamp": m.get("timestamp"),
            "attachments": atts,
            "reactions": [{"count": reactions_total}] if reactions_total else [],
        })
    return {"messages": out}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--token",   help="Token utilisateur Discord (Authorization header)")
    p.add_argument("--channel", help="ID du channel Discord")
    p.add_argument("--days",    type=int, default=30, help="Nombre de jours en arrière (def 30)")
    p.add_argument("--output",  default="discord_export.json", help="Fichier JSON de sortie")
    args = p.parse_args()

    token   = args.token   or os.getenv("DISCORD_USER_TOKEN") or input("Token Discord : ").strip()
    channel = args.channel or os.getenv("DISCORD_CHANNEL_ID") or input("Channel ID    : ").strip()

    if not token or not channel:
        print("❌ Token et channel ID requis.")
        sys.exit(1)

    print(f"\n📡 Récupération des {args.days} derniers jours du channel {channel}…")
    messages = fetch_messages(token, channel, args.days)
    print(f"✅ {len(messages)} messages dans la fenêtre temporelle.")

    dce = to_dce_format(messages)
    n_imgs = sum(len(m["attachments"]) for m in dce["messages"])
    print(f"🖼️  {n_imgs} images dans {len(dce['messages'])} posts.")

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(dce, f, ensure_ascii=False, indent=2)
    abs_path = os.path.abspath(args.output)
    print(f"\n💾 Sauvegardé : {abs_path}")
    print(f"\n📤 Envoie ce fichier au bot Sensei sur Telegram avec /import en légende.")
    print(f"   (Ou /import top 50 pour les 50 plus likés)")
    print(f"\n⚠️  Les URLs Discord expirent en 24h — envoie le JSON au bot AUJOURD'HUI.")


if __name__ == "__main__":
    main()
