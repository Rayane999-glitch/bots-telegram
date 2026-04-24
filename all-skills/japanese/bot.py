#!/usr/bin/env python3
"""
Sensei — Bot Telegram Apprentissage Japonais
Leçons quotidiennes, quiz, répétition espacée, système de rang.
"""

import os
import json
import asyncio
import random
from datetime import datetime, date, timedelta
from dotenv import load_dotenv
from telegram import Update, Bot
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from groq import Groq
from apscheduler.schedulers.asyncio import AsyncIOScheduler

load_dotenv()

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GROQ_API_KEY     = os.getenv("GROQ_API_KEY")

groq_client = Groq(api_key=GROQ_API_KEY)

DIR          = os.path.dirname(__file__)
VOCAB_FILE   = os.path.join(DIR, "vocabulary.json")
PROGRESS_FILE = os.path.join(DIR, "progress.json")

# ── Rang & Paliers ───────────────────────────────────────────────────────────────

RANKS = [
    {"min": 0,   "max": 50,  "kanji": "旅人",  "romaji": "Tabibito", "title": "Voyageur",  "emoji": "🎒"},
    {"min": 50,  "max": 150, "kanji": "学生",  "romaji": "Gakusei",  "title": "Étudiant",  "emoji": "📚"},
    {"min": 150, "max": 300, "kanji": "友達",  "romaji": "Tomodachi","title": "Ami",       "emoji": "🤝"},
    {"min": 300, "max": 500, "kanji": "住民",  "romaji": "Jūmin",    "title": "Résident",  "emoji": "🏯"},
    {"min": 500, "max": 9999,"kanji": "先輩",  "romaji": "Senpai",   "title": "Senpai",    "emoji": "⛩️"},
]

UNLOCKS = [
    {"at": 50,  "feature": "phrases_completes", "msg": "🎉 *PALIER DÉBLOQUÉ !*\n旅人 → 学生\nTu débloque les leçons en *phrases complètes* !"},
    {"at": 100, "feature": "mini_dialogues",    "msg": "🎊 *PALIER DÉBLOQUÉ !*\nTu débloque les *mini-dialogues* situationnels !"},
    {"at": 200, "feature": "mode_immersion",    "msg": "🌊 *PALIER DÉBLOQUÉ !*\n*Mode Immersion* activé — je vais parfois te répondre en japonais !"},
    {"at": 300, "feature": "traduction_inversee","msg": "🚀 *PALIER DÉBLOQUÉ !*\n*Traduction Inversée* — je parle japonais, tu réponds en français !"},
]

MILESTONES = {
    10:  "🌱 *10 mots* — Premier pas solide !",
    25:  "🌿 *25 mots* — Tu prends racine !",
    50:  "⭐ *50 mots* — Nouveau rang : 学生 Gakusei !",
    75:  "💫 *75 mots* — En pleine progression !",
    100: "🔥 *100 mots* — Triple chiffres, respect !",
    150: "⭐ *150 mots* — Nouveau rang : 友達 Tomodachi !",
    200: "💎 *200 mots* — Tu es sérieux maintenant.",
    250: "🌟 *250 mots* — Mi-chemin vers Résident !",
    300: "⭐ *300 mots* — Nouveau rang : 住民 Jūmin !",
    400: "🏔️ *400 mots* — Le sommet est proche.",
    500: "⛩️ *500 mots* — 先輩 SENPAI ! Légendaire.",
}

def get_rank(mastered: int) -> dict:
    for r in RANKS:
        if r["min"] <= mastered < r["max"]:
            return r
    return RANKS[-1]

# ── Progress ─────────────────────────────────────────────────────────────────────

def load_progress() -> dict:
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return _init_progress()

def save_progress(p: dict):
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)

def _init_progress() -> dict:
    p = {
        "streak": 0,
        "streak_protection_used_week": False,
        "last_lesson_date": None,
        "lesson_hour": 8,
        "words": {},
        "today_words": [],
        "today_lesson_done": False,
        "prev_lesson_words": [],
        "last_quiz_results": None,
        "priority_queue": [],
        "awaiting_production": None,
        "awaiting_connu": False,
        "midday_expected": None,
        "saturday_boss_active": False,
        "saturday_boss_words": [],
        "saturday_boss_correct": 0,
        "weekly_stats": {
            "week_start": str(date.today()),
            "words_learned": 0,
            "quiz_scores": [],
            "best_word": None,
            "worst_word": None,
        },
        "unlocked_features": [],
    }
    save_progress(p)
    return p

def load_vocab() -> list:
    with open(VOCAB_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def count_mastered(p: dict) -> int:
    return sum(1 for w in p.get("words", {}).values() if w.get("status") == "mastered")

def count_learning(p: dict) -> int:
    return sum(1 for w in p.get("words", {}).values() if w.get("status") == "learning")

def count_due(p: dict) -> int:
    today = str(date.today())
    return sum(
        1 for w in p.get("words", {}).values()
        if w.get("status") == "learning" and w.get("next_review", "9999") <= today
    )

def stats_line(p: dict) -> str:
    mastered = count_mastered(p)
    learning = count_learning(p)
    due      = count_due(p)
    rank     = get_rank(mastered)
    streak   = p.get("streak", 0)
    return f"🔥 {streak}j | {rank['emoji']} {rank['romaji']} | 🟢{mastered} 🟡{learning} 🔴{due}"

def select_words(p: dict, vocab: list, n: int = 5) -> list:
    words_data = p.get("words", {})
    priority   = p.get("priority_queue", [])[:]
    today      = str(date.today())
    selected   = []

    # 1. Priorité (mots injectés)
    for romaji in priority:
        if len(selected) >= n:
            break
        w = next((v for v in vocab if v["romaji"] == romaji), None)
        if w and w not in selected:
            selected.append(w)
    p["priority_queue"] = [r for r in priority if r not in [s["romaji"] for s in selected]]

    # 2. Mots en retard de révision
    due = [
        v for v in vocab
        if v["romaji"] in words_data
        and words_data[v["romaji"]].get("status") == "learning"
        and words_data[v["romaji"]].get("next_review", "9999") <= today
        and v not in selected
    ]
    random.shuffle(due)
    for w in due:
        if len(selected) >= n:
            break
        selected.append(w)

    # 3. Nouveaux mots jamais vus
    unseen = [v for v in vocab if v["romaji"] not in words_data and v not in selected]
    random.shuffle(unseen)
    for w in unseen:
        if len(selected) >= n:
            break
        selected.append(w)

    return selected[:n]

def mark_seen(p: dict, words: list):
    today = str(date.today())
    for w in words:
        if w["romaji"] not in p["words"]:
            p["words"][w["romaji"]] = {
                "status": "learning",
                "correct_streak": 0,
                "total_correct": 0,
                "total_wrong": 0,
                "last_seen": today,
                "next_review": str(date.today() + timedelta(days=1)),
            }

def update_after_quiz(p: dict, romaji: str, correct: bool):
    today = str(date.today())
    w = p["words"].setdefault(romaji, {
        "status": "learning", "correct_streak": 0,
        "total_correct": 0, "total_wrong": 0,
        "last_seen": today, "next_review": today,
    })
    if correct:
        w["total_correct"] = w.get("total_correct", 0) + 1
        w["correct_streak"] = w.get("correct_streak", 0) + 1
        cs = w["correct_streak"]
        if cs >= 3:
            w["status"]      = "mastered"
            w["next_review"] = str(date.today() + timedelta(days=30))
        elif cs == 2:
            w["next_review"] = str(date.today() + timedelta(days=7))
        else:
            w["next_review"] = str(date.today() + timedelta(days=3))
    else:
        w["total_wrong"]    = w.get("total_wrong", 0) + 1
        w["correct_streak"] = 0
        w["status"]         = "learning"
        w["next_review"]    = str(date.today() + timedelta(days=1))
    w["last_seen"] = today

def update_streak(p: dict) -> bool:
    today     = str(date.today())
    yesterday = str(date.today() - timedelta(days=1))
    last      = p.get("last_lesson_date")

    if last == today:
        return True
    elif last == yesterday:
        p["streak"] = p.get("streak", 0) + 1
    elif last is None:
        p["streak"] = 1
    else:
        if not p.get("streak_protection_used_week", False):
            p["streak_protection_used_week"] = True
            p["streak"] = p.get("streak", 1)
        else:
            p["streak"] = 1
            p["last_lesson_date"] = today
            return False

    p["last_lesson_date"] = today
    return True

def check_unlocks(p: dict, old: int, new: int) -> list[str]:
    msgs = []
    unlocked = p.setdefault("unlocked_features", [])
    for u in UNLOCKS:
        if old < u["at"] <= new and u["feature"] not in unlocked:
            unlocked.append(u["feature"])
            msgs.append(u["msg"])
    for milestone, text in MILESTONES.items():
        if old < milestone <= new:
            msgs.append(text)
    return msgs

# ── Groq ─────────────────────────────────────────────────────────────────────────

def ask_groq(prompt: str, system: str = "", max_tokens: int = 1500) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    r = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        max_tokens=max_tokens,
    )
    return r.choices[0].message.content

def generate_lesson(words: list, p: dict, quiz_summary: str = None) -> str:
    features = p.get("unlocked_features", [])
    words_str = json.dumps(words, ensure_ascii=False)

    extras = ""
    if "phrases_completes" in features:
        extras += "\n- Chaque mot dans une SITUATION DE VIE RÉELLE (restaurant, transport, rencontre...)"
    if "mini_dialogues" in features:
        extras += "\n- Ajoute un MINI-DIALOGUE de 2 répliques utilisant un des mots"

    quiz_section = f"\n\n---\n📝 *Quiz d'hier :* {quiz_summary}" if quiz_summary else "\n\n---\n📝 *Premier jour — pas de quiz hier !*"

    prompt = f"""Génère une leçon de japonais pour ces mots : {words_str}

RÈGLES :
- Romaji + Hiragana/Katakana uniquement (JAMAIS de Kanji)
- Si le romaji fourni est incorrect, corrige-le silencieusement
- Si la traduction française est inexacte ou incomplète, corrige-la silencieusement et affiche la version correcte
- Si le mot a des nuances importantes (registre, contexte, dialecte), mentionne-les brièvement
- Format Telegram : gras avec *, italique avec _
- Tout en français sauf le japonais
- Concis, optimisé pour mobile{extras}

Pour CHAQUE mot, ce format exact :
*1.* *MOT* (hiragana) — traduction
🧠 Astuce : association mémo mémorable et drôle
📝 phrase exemple en hiragana (romaji) = traduction française
🔄 [VERBES SEULEMENT : forme present / negatif / passe]

{quiz_section}"""

    return ask_groq(prompt, "Tu es un prof de japonais expert et motivant. Précis, concis, jamais de kanji.")

def generate_midday_question(p: dict, vocab: list) -> tuple[str, str]:
    words_data = p.get("words", {})
    candidates = [v for v in vocab if v["romaji"] in words_data and words_data[v["romaji"]].get("status") == "learning"]
    if not candidates:
        candidates = vocab[:10]
    word = random.choice(candidates)
    direction = random.choice(["fr_to_jp", "jp_to_fr"])
    if direction == "fr_to_jp":
        q = f"⚡ *Micro-quiz 14h*\n\n🇫🇷 → 🇯🇵  Comment dit-on *{word['french']}* en japonais ?\n_(romaji ou hiragana)_"
    else:
        q = f"⚡ *Micro-quiz 14h*\n\n🇯🇵 → 🇫🇷  Que signifie *{word['romaji']}* ?"
    return q, word["romaji"], word["french"], direction

def generate_sunday_recap(p: dict) -> str:
    mastered = count_mastered(p)
    rank     = get_rank(mastered)
    stats    = p.get("weekly_stats", {})
    scores   = stats.get("quiz_scores", [])
    avg      = round(sum(scores) / len(scores)) if scores else 0

    return ask_groq(
        f"""Récap hebdomadaire d'apprentissage japonais :
- Mots appris cette semaine : {stats.get('words_learned', 0)}
- Score quiz moyen : {avg}%
- Streak : {p.get('streak', 0)} jours
- Rang : {rank['romaji']} ({rank['title']})
- Total maîtrisés : {mastered}
- Meilleur mot : {stats.get('best_word', 'N/A')}
- À retravailler : {stats.get('worst_word', 'N/A')}

Format Telegram, émojis, motivant, 120 mots max.""",
        "Tu es un coach positif et direct."
    )

# ── Quiz sessions ────────────────────────────────────────────────────────────────

quiz_sessions: dict = {}

def quiz_start(chat_id: int, words: list, mode: str = "normal") -> dict:
    questions = []
    for w in words:
        direction = "fr_to_jp" if random.random() > 0.3 else "jp_to_fr"
        questions.append({"romaji": w["romaji"], "french": w["french"], "direction": direction})
    random.shuffle(questions)
    session = {"questions": questions, "index": 0, "correct": 0, "wrong": [], "active": True, "mode": mode}
    quiz_sessions[chat_id] = session
    return session

def quiz_question_text(session: dict) -> str:
    q   = session["questions"][session["index"]]
    n   = session["index"] + 1
    tot = len(session["questions"])
    if q["direction"] == "fr_to_jp":
        return f"❓ *{n}/{tot}* — 🇫🇷→🇯🇵\nComment dit-on *{q['french']}* en japonais ?\n_(romaji ou hiragana)_"
    else:
        return f"❓ *{n}/{tot}* — 🇯🇵→🇫🇷\nQue signifie *{q['romaji']}* ?"

def quiz_check(session: dict, answer: str, p: dict) -> tuple[bool, str]:
    q   = session["questions"][session["index"]]
    ans = answer.strip().lower()

    if q["direction"] == "fr_to_jp":
        correct_ans = q["romaji"].lower()
        # Accept partial match for long romaji
        ok = ans == correct_ans or (len(ans) >= 3 and (ans in correct_ans or correct_ans in ans))
    else:
        correct_ans = q["french"].lower()
        ok = any(part.strip() in ans or ans in part.strip() for part in correct_ans.split("/"))

    session["correct"] += ok
    if not ok:
        session["wrong"].append(q["romaji"])

    update_after_quiz(p, q["romaji"], ok)

    if q["direction"] == "fr_to_jp":
        fb = f"✅ *Correct !* _{q['romaji']}_ = {q['french']}" if ok else f"❌ *Raté* — *{q['french']}* = _{q['romaji']}_"
    else:
        fb = f"✅ *Correct !* _{q['romaji']}_ = {q['french']}" if ok else f"❌ *Raté* — *{q['romaji']}* = _{q['french']}_"

    return ok, fb

# ── Command handlers ─────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎌 *Sensei — Japonais*\n\n"
        "/japonais — leçon du jour\n"
        "/quiz — quiz rapide\n"
        "/nouveau romaji : traduction — mot prioritaire\n"
        "/connu — marquer comme acquis\n"
        "/rang — ton rang & stats",
        parse_mode="Markdown"
    )

async def cmd_japonais(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p     = load_progress()
    vocab = load_vocab()

    streak_ok = update_streak(p)
    if not streak_ok:
        await update.message.reply_text("💔 Streak perdu… mais on repart ! 🔥 1 jour", parse_mode="Markdown")

    # Sélection des mots du jour
    if p.get("today_lesson_done") and p.get("today_words") and p.get("last_lesson_date") == str(date.today()):
        today_words = [v for v in vocab if v["romaji"] in p["today_words"]]
    else:
        p["today_lesson_done"] = False
        p["today_words"]       = []
        today_words = select_words(p, vocab, 5)
        p["today_words"] = [w["romaji"] for w in today_words]
        mark_seen(p, today_words)

        old_mastered = count_mastered(p)
        new_mastered = old_mastered  # pas encore de quiz aujourd'hui
        p["weekly_stats"].setdefault("words_learned", 0)
        p["weekly_stats"]["words_learned"] += len([w for w in today_words if p["words"].get(w["romaji"], {}).get("total_correct", 0) == 0])

    await update.message.reply_text(f"{stats_line(p)}\n\n⏳ Génération de ta leçon...", parse_mode="Markdown")

    lesson = generate_lesson(today_words, p, p.get("last_quiz_results"))
    await update.message.reply_text(lesson, parse_mode="Markdown")

    p["today_lesson_done"] = True

    # Quiz sur les mots d'hier
    prev = [v for v in vocab if v["romaji"] in p.get("prev_lesson_words", [])]
    if prev:
        await asyncio.sleep(1)
        await update.message.reply_text("📝 *Quiz sur les mots d'hier !*", parse_mode="Markdown")
        await asyncio.sleep(0.5)
        session = quiz_start(update.effective_chat.id, prev)
        await update.message.reply_text(quiz_question_text(session), parse_mode="Markdown")
    else:
        await update.message.reply_text("📝 *Pas de quiz aujourd'hui* — première leçon !\nReviens demain pour être testé. 💪", parse_mode="Markdown")
        p["prev_lesson_words"] = p["today_words"][:]

    save_progress(p)

async def cmd_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p     = load_progress()
    vocab = load_vocab()

    learning = [v for v in vocab if v["romaji"] in p.get("words", {}) and p["words"][v["romaji"]].get("status") == "learning"]
    if not learning:
        await update.message.reply_text("Fais d'abord /japonais pour avoir des mots à réviser !", parse_mode="Markdown")
        return

    words = random.sample(learning, min(10, len(learning)))
    session = quiz_start(update.effective_chat.id, words)
    await update.message.reply_text(f"🎯 *Quiz — {len(words)} mots*\nC'est parti !", parse_mode="Markdown")
    await asyncio.sleep(0.4)
    await update.message.reply_text(quiz_question_text(session), parse_mode="Markdown")
    save_progress(p)

async def cmd_nouveau(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    text = " ".join(context.args) if context.args else ""
    if ":" not in text:
        await update.message.reply_text("Format : `/nouveau romaji : traduction`\nEx: `/nouveau neko : chat`", parse_mode="Markdown")
        return

    parts  = text.split(":", 1)
    romaji = parts[0].strip().lower()
    french = parts[1].strip()

    vocab = load_vocab()
    if not any(v["romaji"] == romaji for v in vocab):
        vocab.append({"romaji": romaji, "french": french, "type": "unknown", "source": "user"})
        with open(VOCAB_FILE, "w", encoding="utf-8") as f:
            json.dump(vocab, f, ensure_ascii=False, indent=2)

    p = load_progress()
    q = p.setdefault("priority_queue", [])
    if romaji not in q:
        q.insert(0, romaji)
    save_progress(p)

    await update.message.reply_text(f"✅ *{romaji}* ({french}) en priorité !\nApparaîtra dans ta prochaine leçon. 🎯", parse_mode="Markdown")

async def cmd_connu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p           = load_progress()
    today_words = p.get("today_words", [])

    if not today_words:
        await update.message.reply_text("Fais d'abord /japonais pour avoir des mots à marquer.", parse_mode="Markdown")
        return

    vocab = load_vocab()
    lines = ""
    for i, romaji in enumerate(today_words):
        w = next((v for v in vocab if v["romaji"] == romaji), None)
        if w:
            lines += f"{i+1}. _{romaji}_ = {w['french']}\n"

    await update.message.reply_text(
        f"📋 *Mots d'aujourd'hui :*\n\n{lines}\nRéponds avec les numéros à marquer comme acquis (ex: `1 3`)\nOu tape `tout` pour tous.",
        parse_mode="Markdown"
    )
    p["awaiting_connu"] = True
    save_progress(p)

async def cmd_rang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p        = load_progress()
    mastered = count_mastered(p)
    learning = count_learning(p)
    rank     = get_rank(mastered)

    idx       = next(i for i, r in enumerate(RANKS) if r["romaji"] == rank["romaji"])
    next_rank = RANKS[idx + 1] if idx < len(RANKS) - 1 else None
    next_line = f"\n📈 Prochain rang : {next_rank['emoji']} *{next_rank['romaji']}* dans *{next_rank['min'] - mastered}* mots" if next_rank else "\n🏆 Rang maximum atteint !"

    feats = p.get("unlocked_features", [])
    feat_lines = ""
    if "phrases_completes"   in feats: feat_lines += "✅ Phrases complètes\n"
    if "mini_dialogues"      in feats: feat_lines += "✅ Mini-dialogues\n"
    if "mode_immersion"      in feats: feat_lines += "✅ Mode Immersion\n"
    if "traduction_inversee" in feats: feat_lines += "✅ Traduction Inversée\n"

    await update.message.reply_text(
        f"{rank['emoji']} *{rank['kanji']}* — {rank['romaji']}\n_{rank['title']}_\n\n"
        f"🟢 Maîtrisés : *{mastered}*\n"
        f"🟡 En cours : *{learning}*\n"
        f"🔥 Streak : *{p.get('streak', 0)} jours*\n"
        f"{next_line}\n\n"
        f"{'🔓 *Débloqué :*' + chr(10) + feat_lines if feat_lines else ''}",
        parse_mode="Markdown"
    )

# ── Message handler ───────────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        await update.message.reply_text("⛔ Non autorisé.")
        return

    if not update.message or not update.message.text:
        return

    chat_id = update.effective_chat.id
    text    = update.message.text.strip()
    p       = load_progress()

    # ── Quiz actif ──
    if chat_id in quiz_sessions and quiz_sessions[chat_id].get("active"):
        session = quiz_sessions[chat_id]
        old_mastered = count_mastered(p)
        ok, feedback = quiz_check(session, text, p)
        session["index"] += 1
        await update.message.reply_text(feedback, parse_mode="Markdown")

        if session["index"] >= len(session["questions"]):
            session["active"] = False
            total     = len(session["questions"])
            score_pct = round(session["correct"] / total * 100)

            p.setdefault("weekly_stats", {}).setdefault("quiz_scores", []).append(score_pct)
            if session["wrong"]:
                p["weekly_stats"]["worst_word"] = session["wrong"][-1]

            new_mastered  = count_mastered(p)
            unlock_msgs   = check_unlocks(p, old_mastered, new_mastered)

            emoji = "🏆" if score_pct >= 80 else ("👍" if score_pct >= 60 else "💪")
            msg   = "Excellent !" if score_pct >= 80 else ("Bien joué !" if score_pct >= 60 else "Continue, ça vient !")

            result = (
                f"{emoji} *Quiz terminé !*\n\n"
                f"Score : *{session['correct']}/{total}* ({score_pct}%)\n{msg}"
            )
            if session["wrong"]:
                result += f"\n\n🔴 À revoir : _{', '.join(session['wrong'])}_"

            p["last_quiz_results"] = f"Score {score_pct}% ({session['correct']}/{total}) — Raté: {', '.join(session['wrong']) if session['wrong'] else 'aucun'}"
            p["prev_lesson_words"] = p.get("today_words", [])[:]

            await update.message.reply_text(result, parse_mode="Markdown")

            for umsg in unlock_msgs:
                await asyncio.sleep(0.5)
                await update.message.reply_text(umsg, parse_mode="Markdown")

            # Production practice
            if session["questions"]:
                vocab = load_vocab()
                sample_romaji = session["questions"][0]["romaji"]
                sample_word   = next((v for v in vocab if v["romaji"] == sample_romaji), None)
                if sample_word:
                    await asyncio.sleep(1)
                    await update.message.reply_text(
                        f"✍️ *Pratique de production*\n\nFais une phrase en japonais avec *{sample_romaji}* ({sample_word['french']})\n_(Approximatif c'est ok, je corrige !)_",
                        parse_mode="Markdown"
                    )
                    p["awaiting_production"] = sample_romaji
        else:
            await asyncio.sleep(0.3)
            await update.message.reply_text(quiz_question_text(session), parse_mode="Markdown")

        save_progress(p)
        return

    # ── Micro-quiz 14h ──
    if p.get("midday_expected"):
        expected_romaji = p["midday_expected"]
        p["midday_expected"] = None
        vocab = load_vocab()
        word  = next((v for v in vocab if v["romaji"] == expected_romaji), None)
        if word:
            ans    = text.strip().lower()
            ok     = ans == expected_romaji.lower() or (len(ans) >= 3 and ans in expected_romaji.lower()) or (word["french"].lower() in ans)
            update_after_quiz(p, expected_romaji, ok)
            fb = f"✅ *Correct !* _{expected_romaji}_ = {word['french']}" if ok else f"❌ *Raté* — _{expected_romaji}_ = {word['french']}"
            await update.message.reply_text(fb, parse_mode="Markdown")
            save_progress(p)
            return

    # ── /connu réponse ──
    if p.get("awaiting_connu"):
        p["awaiting_connu"] = False
        vocab       = load_vocab()
        today_words = p.get("today_words", [])
        if text.lower() == "tout":
            indices = list(range(len(today_words)))
        else:
            indices = [int(x) - 1 for x in text.split() if x.isdigit() and 1 <= int(x) <= len(today_words)]

        count = 0
        old_mastered = count_mastered(p)
        for idx in indices:
            romaji = today_words[idx]
            p["words"].setdefault(romaji, {})
            p["words"][romaji]["status"]         = "mastered"
            p["words"][romaji]["correct_streak"] = 3
            count += 1

        new_mastered = count_mastered(p)
        unlock_msgs  = check_unlocks(p, old_mastered, new_mastered)
        save_progress(p)
        await update.message.reply_text(f"✅ *{count}* mot(s) marqué(s) comme acquis !", parse_mode="Markdown")
        for umsg in unlock_msgs:
            await update.message.reply_text(umsg, parse_mode="Markdown")
        return

    # ── Production practice ──
    if p.get("awaiting_production"):
        romaji              = p["awaiting_production"]
        p["awaiting_production"] = None
        save_progress(p)
        correction = ask_groq(
            f"L'apprenant a essayé une phrase avec '{romaji}' : '{text}'\nCorrige gentiment, montre la version correcte en romaji + hiragana, encourage en 3 lignes max.",
            "Prof de japonais bienveillant. Court, positif, précis."
        )
        await update.message.reply_text(correction, parse_mode="Markdown")
        return

    # ── Question japonais libre ──
    save_progress(p)
    await update.message.reply_text("⏳")
    resp = ask_groq(text, "Tu es un prof de japonais. Réponds en français, concis, jamais de kanji, utilise romaji + hiragana.")
    for chunk in [resp[i:i+4000] for i in range(0, len(resp), 4000)]:
        await update.message.reply_text(chunk, parse_mode="Markdown")

# ── Scheduled ────────────────────────────────────────────────────────────────────

async def push_morning_lesson(bot: Bot):
    try:
        p     = load_progress()
        vocab = load_vocab()

        if p.get("today_lesson_done") and p.get("last_lesson_date") == str(date.today()):
            return

        if p.get("last_lesson_date") != str(date.today()):
            p["today_lesson_done"] = False
            p["today_words"]       = []

        update_streak(p)
        words = select_words(p, vocab, 5)
        p["today_words"] = [w["romaji"] for w in words]
        mark_seen(p, words)

        lesson = generate_lesson(words, p, p.get("last_quiz_results"))
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=f"{stats_line(p)}\n\n{lesson}", parse_mode="Markdown")

        prev = [v for v in vocab if v["romaji"] in p.get("prev_lesson_words", [])]
        if prev:
            session = quiz_start(int(TELEGRAM_CHAT_ID), prev)
            await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=f"📝 *Quiz du matin !*\n\n{quiz_question_text(session)}", parse_mode="Markdown")

        p["today_lesson_done"] = True
        save_progress(p)
    except Exception as e:
        print(f"Erreur morning: {e}")

async def push_midday_quiz(bot: Bot):
    try:
        p     = load_progress()
        vocab = load_vocab()
        if not p.get("words"):
            return

        q, romaji, french, direction = generate_midday_question(p, vocab)
        p["midday_expected"] = romaji
        save_progress(p)
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=q, parse_mode="Markdown")
    except Exception as e:
        print(f"Erreur midday: {e}")

async def push_saturday_boss(bot: Bot):
    try:
        if date.today().weekday() != 5:
            return
        p     = load_progress()
        vocab = load_vocab()

        learning = [v for v in vocab if v["romaji"] in p.get("words", {}) and p["words"][v["romaji"]].get("status") == "learning"]
        if len(learning) < 5:
            return

        words = random.sample(learning, min(15, len(learning)))
        session = quiz_start(int(TELEGRAM_CHAT_ID), words, mode="boss")

        mastered = count_mastered(p)
        rank     = get_rank(mastered)
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=f"⚔️ *BOSS DU SAMEDI*\n\n{rank['emoji']} {rank['romaji']} — {len(words)} mots\n>70% = progression de rang 🎯\n\nC'est parti !\n\n{quiz_question_text(session)}",
            parse_mode="Markdown"
        )
        p["saturday_boss_active"] = True
        save_progress(p)
    except Exception as e:
        print(f"Erreur boss: {e}")

async def push_sunday_recap(bot: Bot):
    try:
        if date.today().weekday() != 6:
            return
        p      = load_progress()
        recap  = generate_sunday_recap(p)
        mastered = count_mastered(p)
        rank   = get_rank(mastered)

        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=f"📊 *Récap de la semaine*\n{rank['emoji']} {rank['romaji']}\n\n{recap}",
            parse_mode="Markdown"
        )

        p["weekly_stats"] = {
            "week_start": str(date.today()),
            "words_learned": 0,
            "quiz_scores": [],
            "best_word": None,
            "worst_word": None,
        }
        p["streak_protection_used_week"] = False
        save_progress(p)
    except Exception as e:
        print(f"Erreur recap: {e}")

# ── Main ──────────────────────────────────────────────────────────────────────────

def main():
    for var, name in [(TELEGRAM_TOKEN, "TELEGRAM_BOT_TOKEN"), (TELEGRAM_CHAT_ID, "TELEGRAM_CHAT_ID"), (GROQ_API_KEY, "GROQ_API_KEY")]:
        if not var:
            raise ValueError(f"{name} manquant dans .env")

    asyncio.set_event_loop(asyncio.new_event_loop())
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",    cmd_start))
    app.add_handler(CommandHandler("japonais", cmd_japonais))
    app.add_handler(CommandHandler("quiz",     cmd_quiz))
    app.add_handler(CommandHandler("nouveau",  cmd_nouveau))
    app.add_handler(CommandHandler("connu",    cmd_connu))
    app.add_handler(CommandHandler("rang",     cmd_rang))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    p           = load_progress()
    lesson_hour = p.get("lesson_hour", 8)

    scheduler = AsyncIOScheduler()
    scheduler.add_job(push_morning_lesson, "cron", hour=lesson_hour, minute=0, args=[app.bot])
    scheduler.add_job(push_midday_quiz,    "cron", hour=14,          minute=0, args=[app.bot])
    scheduler.add_job(push_saturday_boss,  "cron", hour=9,           minute=0, args=[app.bot])
    scheduler.add_job(push_sunday_recap,   "cron", hour=20,          minute=0, args=[app.bot])

    async def on_startup(application):
        scheduler.start()
        print(f"🎌 Sensei démarré — Leçon {lesson_hour}h | Micro-quiz 14h | Boss samedi 9h | Récap dimanche 20h")

    app.post_init = on_startup
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
