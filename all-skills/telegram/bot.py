#!/usr/bin/env python3
"""
Alfred — Bot Telegram Assistant IA
Brief, email, post, avocat du diable, estimation prix eBay.
"""

import os
import asyncio
import base64
import httpx
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from telegram.error import Conflict, NetworkError
from groq import Groq

load_dotenv()

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GROQ_API_KEY     = os.getenv("GROQ_API_KEY")
EBAY_APP_ID      = os.getenv("EBAY_APP_ID")
EBAY_CERT_ID     = os.getenv("EBAY_CERT_ID")

groq_client = Groq(api_key=GROQ_API_KEY)

SYSTEM_PROMPT = """Tu es un assistant business mobile. Tu réponds en français, de façon concise car c'est lu sur téléphone.
Règles :
- Réponses courtes et claires (max 3-4 paragraphes)
- Utilise des emojis pour structurer visuellement
- Pour les listes, utilise des tirets simples
- Pas de blocs de code sauf si vraiment nécessaire"""

EBAY_SITES = {
    "US": {"marketplace": "EBAY_US", "flag": "🇺🇸"},
    "JP": {"marketplace": "EBAY_JP", "flag": "🇯🇵"},
    "FR": {"marketplace": "EBAY_FR", "flag": "🇫🇷"},
    "UK": {"marketplace": "EBAY_GB", "flag": "🇬🇧"},
}

# ── eBay Browse API ───────────────────────────────────────────────────────────────

async def ebay_get_token() -> str:
    credentials = base64.b64encode(f"{EBAY_APP_ID}:{EBAY_CERT_ID}".encode()).decode()
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(
            "https://api.ebay.com/identity/v1/oauth2/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type":  "application/x-www-form-urlencoded",
            },
            data="grant_type=client_credentials&scope=https%3A%2F%2Fapi.ebay.com%2Foauth%2Fapi_scope",
        )
        return r.json().get("access_token", "")

async def ebay_search(query: str, marketplace: str, token: str, limit: int = 5) -> list:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(
            "https://api.ebay.com/buy/browse/v1/item_summary/search",
            headers={
                "Authorization":              f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID":    marketplace,
                "Content-Type":               "application/json",
            },
            params={
                "q":     query,
                "limit": str(limit),
                "sort":  "price",
            },
        )
        data = r.json()

    try:
        items = data.get("itemSummaries", [])
        results = []
        for item in items:
            price    = float(item["price"]["value"])
            currency = item["price"]["currency"]
            title    = item.get("title", "")[:60]
            condition = item.get("condition", "-")

            shipping = None
            shipping_currency = None
            for opt in item.get("shippingOptions", []):
                cost = opt.get("shippingCost", {})
                if cost:
                    shipping          = float(cost.get("value", 0))
                    shipping_currency = cost.get("currency", currency)
                    break

            results.append({
                "title":             title,
                "price":             price,
                "currency":          currency,
                "condition":         condition,
                "shipping":          shipping,
                "shipping_currency": shipping_currency,
            })
        return results
    except Exception as e:
        print(f"eBay parse error ({marketplace}): {e} — {str(data)[:300]}")
        return []

def identify_object_from_image(image_bytes: bytes) -> str:
    b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
    r = groq_client.chat.completions.create(
        model="meta-llama/llama-4-scout-17b-16e-instruct",
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                },
                {
                    "type": "text",
                    "text": (
                        "Identifie précisément cet objet pour une recherche eBay. "
                        "Retourne UNIQUEMENT le nom de recherche optimal en anglais (marque + modèle + variante si visible). "
                        "Ex: 'One Piece Maximatic Luffy P.O.P figure' ou 'Nike Air Jordan 1 Retro High OG'. "
                        "Pas d'explication, juste le nom de recherche."
                    ),
                },
            ],
        }],
        max_tokens=60,
    )
    return r.choices[0].message.content.strip()

def format_ebay_results(query: str, all_results: dict) -> str:
    text = f"🔍 *{query}*\n\n"

    total_prices = []

    for country, (site_info, items) in all_results.items():
        flag = site_info["flag"]
        text += f"{flag} *eBay {country}*\n"

        if not items:
            text += "  _Aucun résultat récent_\n\n"
            continue

        prices = [i["price"] for i in items]
        avg    = sum(prices) / len(prices)
        mini   = min(prices)
        maxi   = max(prices)
        cur    = items[0]["currency"]

        text += f"  Prix : {mini:.0f}–{maxi:.0f} {cur} _(moy. {avg:.0f})_\n"

        # Meilleure offre
        best = min(items, key=lambda x: x["price"])
        shipping_txt = ""
        if best["shipping"] is not None:
            if best["shipping"] == 0:
                shipping_txt = " · livraison gratuite"
            else:
                shipping_txt = f" · +{best['shipping']:.0f} {best['shipping_currency']} livraison"
        text += f"  Meilleure : *{best['price']:.0f} {cur}*{shipping_txt}\n"
        text += f"  _{best['title']}_\n\n"

        total_prices.extend([(p, cur) for p in prices])

    # Résumé
    if total_prices:
        text += "━━━━━━━━━━━━━━━\n"
        text += f"📊 *{len(total_prices)} annonces analysées*\n"
        text += "_Données eBay en temps réel — annonces actives_"

    return text

# ── Groq helpers ──────────────────────────────────────────────────────────────────

def ask_groq(prompt: str, system: str = SYSTEM_PROMPT) -> str:
    r = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": prompt},
        ],
        max_tokens=1024,
    )
    return r.choices[0].message.content

async def _reply(update: Update, prompt: str, system: str = SYSTEM_PROMPT):
    await update.message.reply_text("⏳")
    resp = ask_groq(prompt, system)
    for chunk in [resp[i:i+4000] for i in range(0, len(resp), 4000)]:
        await update.message.reply_text(chunk, parse_mode="Markdown")

def _auth(update: Update) -> bool:
    return str(update.effective_chat.id) == str(TELEGRAM_CHAT_ID)

# ── Commandes ────────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update):
        await update.message.reply_text("Ce bot n'est pas public.")
        return
    await update.message.reply_text(
        "👋 *Alfred — Assistant IA*\n\n"
        "/brief — briefing du matin\n"
        "/email [sujet] — rédiger un email\n"
        "/post [sujet] — rédiger un post\n"
        "/diable [idée] — avocat du diable\n"
        "/relance [infos] — message de relance\n"
        "/prix [nom] — prix marché eBay\n\n"
        "📸 Envoie une *photo* pour estimer son prix eBay\n\n"
        "💬 Ou pose directement ta question.",
        parse_mode="Markdown"
    )

async def cmd_prix(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    query = " ".join(context.args) if context.args else None
    if not query:
        await update.message.reply_text("Format : `/prix One Piece Maximatic Luffy`", parse_mode="Markdown")
        return
    await _search_and_reply(update, query)

async def cmd_brief(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    await _reply(update, "Briefing du matin motivant et structuré. Priorités business, conseil du jour, question de réflexion. 150 mots max.")

async def cmd_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    sujet = " ".join(context.args) if context.args else None
    if sujet:
        await _reply(update, f"Rédige un email professionnel sur : {sujet}")
    else:
        await update.message.reply_text("✏️ Ex: `/email relance prospect Japon`", parse_mode="Markdown")

async def cmd_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    sujet = " ".join(context.args) if context.args else None
    if sujet:
        await _reply(update, f"Post réseaux sociaux sur : {sujet}. 2 versions : courte (Instagram) et longue (LinkedIn).")
    else:
        await update.message.reply_text("✏️ Ex: `/post voyage Japon automne`", parse_mode="Markdown")

async def cmd_diable(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    idea = " ".join(context.args) if context.args else None
    if not idea:
        await update.message.reply_text("Format : `/diable ton idée`", parse_mode="Markdown")
        return
    await _reply(
        update,
        f"Avocat du diable sur : {idea}\n3-4 arguments contre, direct et percutant.",
        "Tu es un avocat du diable incisif. Trouve les vraies failles. Court et direct."
    )

async def cmd_relance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _auth(update): return
    infos = " ".join(context.args) if context.args else None
    if infos:
        await _reply(update, f"Message de relance pour ce prospect : {infos}. Court, chaleureux, avec une question pour relancer.")
    else:
        await update.message.reply_text("✏️ Ex: `/relance Jean Dupont, agence Japon, pas répondu depuis 3 jours`", parse_mode="Markdown")

# ── Prix eBay ────────────────────────────────────────────────────────────────────

async def _search_and_reply(update: Update, query: str):
    await update.message.reply_text(f"🔎 Recherche *{query}* sur eBay US, JP, FR, UK...", parse_mode="Markdown")

    token = await ebay_get_token()
    all_results = {}
    for country, site_info in EBAY_SITES.items():
        items = await ebay_search(query, site_info["marketplace"], token)
        all_results[country] = (site_info, items)
        await asyncio.sleep(0.3)

    text = format_ebay_results(query, all_results)
    await update.message.reply_text(text, parse_mode="Markdown")

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.photo:
        return
    if not _auth(update):
        await update.message.reply_text("⛔ Non autorisé.")
        return

    await update.message.reply_text("📸 Identification de l'objet...")

    photo   = update.message.photo[-1]
    file    = await context.bot.get_file(photo.file_id)
    img_bytes = await file.download_as_bytearray()

    query = identify_object_from_image(bytes(img_bytes))
    await update.message.reply_text(f"🎯 Identifié : *{query}*", parse_mode="Markdown")

    await _search_and_reply(update, query)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    if not _auth(update):
        await update.message.reply_text("⛔ Non autorisé.")
        return
    await _reply(update, update.message.text)

# ── Main ──────────────────────────────────────────────────────────────────────────

def main():
    for var, name in [(TELEGRAM_TOKEN, "TELEGRAM_BOT_TOKEN"), (TELEGRAM_CHAT_ID, "TELEGRAM_CHAT_ID"), (GROQ_API_KEY, "GROQ_API_KEY"), (EBAY_APP_ID, "EBAY_APP_ID"), (EBAY_CERT_ID, "EBAY_CERT_ID")]:
        if not var:
            raise ValueError(f"{name} manquant dans .env")

    asyncio.set_event_loop(asyncio.new_event_loop())
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("brief",   cmd_brief))
    app.add_handler(CommandHandler("email",   cmd_email))
    app.add_handler(CommandHandler("post",    cmd_post))
    app.add_handler(CommandHandler("diable",  cmd_diable))
    app.add_handler(CommandHandler("relance", cmd_relance))
    app.add_handler(CommandHandler("prix",    cmd_prix))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    _conflict_count = [0]
    async def error_handler(update, context):
        err = context.error
        if isinstance(err, Conflict):
            _conflict_count[0] += 1
            if _conflict_count[0] == 1 or _conflict_count[0] % 30 == 0:
                print(f"⚠️ Conflict #{_conflict_count[0]} — un autre process poll le même token.")
            return
        if isinstance(err, NetworkError):
            print(f"NetworkError (retry auto) : {err}")
            return
        print(f"⚠️ Bot error: {err!r}")
    app.add_error_handler(error_handler)

    print("🤖 Alfred démarré — Prix eBay actif.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
