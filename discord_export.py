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


CHANNEL_TYPES = {
    0: "TEXT", 1: "DM", 2: "VOICE", 3: "GROUP_DM",
    4: "CATEGORY", 5: "ANNOUNCEMENT", 10: "ANNOUNCEMENT_THREAD",
    11: "PUBLIC_THREAD", 12: "PRIVATE_THREAD", 13: "STAGE_VOICE",
    14: "DIRECTORY", 15: "FORUM", 16: "MEDIA",
}


def validate_token(token: str):
    status, data = http_get("https://discord.com/api/v10/users/@me", token)
    if status == 200:
        return f"{data.get('username','?')}#{data.get('discriminator','0')}"
    return None


def channel_info(token: str, channel_id: str):
    status, data = http_get(f"https://discord.com/api/v10/channels/{channel_id}", token)
    return status, data


def fetch_messages_from_channel(token: str, channel_id: str, cutoff, label: str = ""):
    base = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    all_msgs = []
    before = None
    page = 0
    while True:
        page += 1
        params = {"limit": "100"}
        if before:
            params["before"] = before
        url = f"{base}?{urllib.parse.urlencode(params)}"
        status, data = http_get(url, token)
        if status == 403:
            print(f"  ⚠️  {label} : 403 (pas d'accès aux messages)")
            return []
        if status != 200:
            print(f"  ⚠️  {label} : erreur {status}")
            return all_msgs
        if not data:
            break
        oldest_dt = datetime.fromisoformat(data[-1]["timestamp"].replace("Z", "+00:00"))
        all_msgs.extend(data)
        if label:
            print(f"  {label} p{page}: {len(data)} msgs (cumul {len(all_msgs)})")
        if oldest_dt < cutoff:
            break
        before = data[-1]["id"]
        time.sleep(0.4)
    return [m for m in all_msgs if datetime.fromisoformat(m["timestamp"].replace("Z","+00:00")) >= cutoff]


def fetch_forum_threads(token: str, channel_id: str, guild_id: str):
    """Forums/Media channels contain threads, not direct messages.
    Returns list of thread IDs."""
    thread_ids = []
    # Active threads in the guild (filter by parent_id)
    if guild_id:
        status, data = http_get(f"https://discord.com/api/v10/guilds/{guild_id}/threads/active", token)
        if status == 200:
            for t in data.get("threads", []):
                if str(t.get("parent_id")) == str(channel_id):
                    thread_ids.append(t["id"])
    # Archived public threads in the channel
    status, data = http_get(f"https://discord.com/api/v10/channels/{channel_id}/threads/archived/public?limit=100", token)
    if status == 200:
        for t in data.get("threads", []):
            thread_ids.append(t["id"])
    return list(dict.fromkeys(thread_ids))  # dedupe, preserve order


def fetch_messages(token: str, channel_id: str, days: int):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # Sanity-check the channel exists and what it is
    status, info = channel_info(token, channel_id)
    if status == 404:
        # Peut-être un ID de serveur (guild) au lieu d'un channel ?
        print(f"❌ Channel introuvable (404) pour {channel_id}.")
        print("   Je vérifie si ce serait un ID de SERVEUR par erreur…")
        g_status, g_data = http_get(f"https://discord.com/api/v10/guilds/{channel_id}/channels", token)
        if g_status == 200 and isinstance(g_data, list):
            print(f"   ✅ C'était un ID de SERVEUR. Voici ses channels (choisis-en un et relance) :\n")
            # Group by category for readability
            categories = {None: []}
            for c in g_data:
                ct = c.get("type")
                if ct == 4:  # CATEGORY
                    categories[c["id"]] = []
            for c in g_data:
                ct = c.get("type")
                if ct == 4:
                    continue
                parent = c.get("parent_id")
                categories.setdefault(parent, []).append(c)
            cat_names = {c["id"]: c["name"] for c in g_data if c.get("type") == 4}
            # Print orphan first
            for c in categories.get(None, []):
                tlabel = CHANNEL_TYPES.get(c.get("type"), str(c.get("type")))
                print(f"   {c['id']}  [{tlabel:8}]  #{c.get('name','?')}")
            for cat_id, name in cat_names.items():
                print(f"\n   ── {name} ──")
                for c in categories.get(cat_id, []):
                    tlabel = CHANNEL_TYPES.get(c.get("type"), str(c.get("type")))
                    print(f"   {c['id']}  [{tlabel:8}]  #{c.get('name','?')}")
            sys.exit(0)
        print("   Ce n'est pas un ID de serveur non plus.")
        print("   → Dans Discord, clic-droit sur le NOM du channel (sidebar gauche) → Copy Channel ID")
        sys.exit(1)
    if status == 403:
        print(f"❌ Tu n'as pas la permission de voir ce channel ({channel_id}).")
        sys.exit(1)
    if status != 200:
        print(f"❌ Erreur channel info {status} : {info}")
        sys.exit(1)

    ctype  = info.get("type", -1)
    cname  = info.get("name") or "(sans nom)"
    tlabel = CHANNEL_TYPES.get(ctype, f"TYPE_{ctype}")
    print(f"📂 Channel trouvé : '{cname}' ({tlabel})")

    if ctype in (15, 16):  # FORUM / MEDIA
        guild_id = info.get("guild_id")
        print(f"   → Type {tlabel} : récupération des threads…")
        thread_ids = fetch_forum_threads(token, channel_id, guild_id)
        print(f"   {len(thread_ids)} threads à scanner.")
        all_msgs = []
        for i, tid in enumerate(thread_ids, 1):
            msgs = fetch_messages_from_channel(token, tid, cutoff, label=f"thread {i}/{len(thread_ids)}")
            all_msgs.extend(msgs)
        return all_msgs

    if ctype not in (0, 5, 10, 11, 12):  # TEXT, ANNOUNCEMENT, THREADS
        print(f"⚠️  Type {tlabel} non supporté pour les messages directs.")
        sys.exit(1)

    return fetch_messages_from_channel(token, channel_id, cutoff, label="page")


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

    print("\n🔐 Vérification du token…")
    who = validate_token(token)
    if not who:
        print("❌ Token invalide. Récupère-le à nouveau depuis Discord web → F12 → Network → Authorization.")
        sys.exit(1)
    print(f"   ✅ Connecté en tant que {who}")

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
