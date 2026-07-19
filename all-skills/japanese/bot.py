#!/usr/bin/env python3
"""
Sensei — Bot Telegram Apprentissage Japonais
Leçons quotidiennes, quiz, répétition espacée, système de rang.
"""

import os
import io
import re
import json
import asyncio
import random
import unicodedata
import logging
import logging.handlers
import httpx
from datetime import datetime, date, timedelta
from difflib import SequenceMatcher
from dotenv import load_dotenv
from telegram import Update, Bot, InputMediaPhoto, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.error import Conflict, NetworkError
import html as _html
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    TypeHandler,
    filters,
    ContextTypes,
)
from groq import Groq
from apscheduler.schedulers.asyncio import AsyncIOScheduler

load_dotenv()

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GROQ_API_KEY     = os.getenv("GROQ_API_KEY")

groq_client = Groq(api_key=GROQ_API_KEY, timeout=30.0, max_retries=2)

DIR          = os.path.dirname(__file__)
# Use Railway volume if mounted, otherwise script dir (local dev)
DATA_DIR     = os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or DIR
os.makedirs(DATA_DIR, exist_ok=True)
# Vocab vit sur le volume persistant (comme progress.json) : /correct et /nouveau
# doivent survivre aux redéploiements. VOCAB_SEED_FILE (celui du repo/image) ne
# sert qu'à amorcer un volume vierge (1er boot / nouvel environnement).
VOCAB_FILE      = os.path.join(DATA_DIR, "vocabulary.json")
VOCAB_SEED_FILE = os.path.join(DIR, "vocabulary.json")
PROGRESS_FILE = os.path.join(DATA_DIR, "progress.json")
TZ           = os.getenv("TZ", "Europe/Paris")

# ── Rang & Paliers ───────────────────────────────────────────────────────────────

RANKS = [
    {"min": 0,   "max": 50,  "kanji": "旅人",  "romaji": "Tabibito", "title": "Voyageur",  "emoji": "🎒"},
    {"min": 50,  "max": 150, "kanji": "学生",  "romaji": "Gakusei",  "title": "Étudiant",  "emoji": "📚"},
    {"min": 150, "max": 300, "kanji": "友達",  "romaji": "Tomodachi","title": "Ami",       "emoji": "🤝"},
    {"min": 300, "max": 500, "kanji": "住民",  "romaji": "Jūmin",    "title": "Résident",  "emoji": "🏯"},
    {"min": 500, "max": 9999,"kanji": "先輩",  "romaji": "Senpai",   "title": "Senpai",    "emoji": "⛩️"},
]

UNLOCKS = [
    {"at": 50,  "feature": "phrases_completes", "msg": "🎉 PALIER DÉBLOQUÉ !\n旅人 → 学生\nTu débloqués les leçons en phrases complètes !"},
    {"at": 100, "feature": "mini_dialogues",    "msg": "🎊 PALIER DÉBLOQUÉ !\nTu débloqués les mini-dialogues situationnels !"},
    {"at": 200, "feature": "mode_immersion",    "msg": "🌊 PALIER DÉBLOQUÉ !\nMode Immersion activé — je vais parfois te répondre en japonais !"},
    {"at": 300, "feature": "traduction_inversee","msg": "🚀 PALIER DÉBLOQUÉ !\nTraduction Inversée — je parle japonais, tu réponds en français !"},
]

MILESTONES = {
    10:  "🌱 10 mots — Premier pas solide !",
    25:  "🌿 25 mots — Tu prends racine !",
    50:  "⭐ 50 mots — Nouveau rang : 学生 Gakusei !",
    75:  "💫 75 mots — En pleine progression !",
    100: "🔥 100 mots — Triple chiffres, respect !",
    150: "⭐ 150 mots — Nouveau rang : 友達 Tomodachi !",
    200: "💎 200 mots — Tu es sérieux maintenant.",
    250: "🌟 250 mots — Mi-chemin vers Résident !",
    300: "⭐ 300 mots — Nouveau rang : 住民 Jūmin !",
    400: "🏔️ 400 mots — Le sommet est proche.",
    500: "⛩️ 500 mots — 先輩 SENPAI ! Légendaire.",
}

def get_rank(mastered: int) -> dict:
    for r in RANKS:
        if r["min"] <= mastered < r["max"]:
            return r
    return RANKS[-1]

# ── Progress ─────────────────────────────────────────────────────────────────────

def load_progress() -> dict:
    if os.path.exists(PROGRESS_FILE):
        try:
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                p = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(f"Erreur load_progress ({e}), réinitialisation")
            return _init_progress()
        # Restore in-memory quiz_sessions au 1er load après restart (mémoire vide).
        # Permet à un quiz lancé avant un redeploy Railway de survivre au container restart.
        try:
            raw = p.get("_quiz_sessions", {})
            if raw and not quiz_sessions:
                for k, v in raw.items():
                    try:
                        quiz_sessions[int(k)] = v
                    except (TypeError, ValueError):
                        pass
                if quiz_sessions:
                    print(f"[startup] {len(quiz_sessions)} quiz session(s) restaurée(s) depuis progress.json")
        except Exception as e:
            print(f"Erreur restore quiz_sessions: {e}")
        return p
    return _init_progress()

def save_progress(p: dict):
    # Mirror in-memory quiz_sessions sur disque avant écriture
    try:
        p["_quiz_sessions"] = {str(k): v for k, v in quiz_sessions.items()}
    except Exception:
        pass
    tmp = PROGRESS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PROGRESS_FILE)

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
    if not os.path.exists(VOCAB_FILE):
        with open(VOCAB_SEED_FILE, "r", encoding="utf-8") as f:
            seed = json.load(f)
        with open(VOCAB_FILE, "w", encoding="utf-8") as f:
            json.dump(seed, f, ensure_ascii=False, indent=2)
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

    for romaji in priority:
        if len(selected) >= n:
            break
        w = next((v for v in vocab if v["romaji"] == romaji), None)
        if w and w not in selected:
            selected.append(w)
    p["priority_queue"] = [r for r in priority if r not in [s["romaji"] for s in selected]]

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

def update_after_quiz(p: dict, romaji: str, result, direction: str = None):
    """Mise à jour SM-2-inspired du mot après quiz.
    result: True (correct), False (raté), 'hint' (correct avec indice = quality 3 SM-2).
    direction: 'fr_to_jp' ou 'jp_to_fr' pour tracker la performance par sens.
    """
    today = str(date.today())
    w = p["words"].setdefault(romaji, {})
    w.setdefault("status", "learning")
    w.setdefault("correct_streak", 0)
    w.setdefault("total_correct", 0)
    w.setdefault("total_wrong", 0)
    w.setdefault("last_seen", today)
    w.setdefault("next_review", today)
    w.setdefault("interval_days", 1)
    w.setdefault("ef", 2.5)
    w.setdefault("repetitions", 0)

    # Stats par direction (pour mode adaptive)
    if direction in ("fr_to_jp", "jp_to_fr"):
        w[f"{direction}_total"] = w.get(f"{direction}_total", 0) + 1
        if result is True or result == "hint":
            w[f"{direction}_correct"] = w.get(f"{direction}_correct", 0) + 1

    # Qualité SM-2 : 1 = wrong, 3 = correct avec hint, 4 = correct normal
    if result is False:
        q = 1
    elif result == "hint":
        q = 3
    else:
        q = 4

    if q < 3:
        # Échec : reset complet de l'interval
        w["repetitions"]    = 0
        w["interval_days"]  = 1
        w["correct_streak"] = 0
        w["total_wrong"]    = w.get("total_wrong", 0) + 1
        w["status"]         = "learning"
    else:
        # Réussite : SM-2 progression
        w["correct_streak"] = w.get("correct_streak", 0) + 1
        w["total_correct"]  = w.get("total_correct", 0) + 1
        w["repetitions"]    = w.get("repetitions", 0) + 1

        # Mise à jour de l'ease factor
        ef = w.get("ef", 2.5)
        ef = ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
        w["ef"] = round(max(1.3, ef), 3)

        # Nouvel intervalle
        if w["repetitions"] == 1:
            w["interval_days"] = 1
        elif w["repetitions"] == 2:
            w["interval_days"] = 3
        else:
            w["interval_days"] = max(1, round(w["interval_days"] * w["ef"]))

        # "Mastered" quand l'intervalle dépasse 30 jours ET streak ≥ 4
        if w["interval_days"] >= 30 and w["correct_streak"] >= 4:
            w["status"] = "mastered"

    w["last_seen"]   = today
    w["next_review"] = str(date.today() + timedelta(days=int(w["interval_days"])))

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

def check_unlocks(p: dict, old: int, new: int) -> list:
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

# ── Telegram helpers ──────────────────────────────────────────────────────────────

async def safe_send(target, text: str, parse_mode: str = "Markdown"):
    """Send with Markdown, fallback to plain text if parse fails."""
    log_event("OUT", text)
    try:
        if hasattr(target, "reply_text"):
            await target.reply_text(text, parse_mode=parse_mode)
        else:
            await target.send_message(chat_id=TELEGRAM_CHAT_ID, text=text, parse_mode=parse_mode)
    except Exception:
        # Plain-text fallback: strip Markdown markers that would look like
        # raw glyphs, but keep '_' since it commonly appears literally in
        # env var names, identifiers, urls, etc.
        clean = text.replace("*", "").replace("`", "")
        try:
            if hasattr(target, "reply_text"):
                await target.reply_text(clean)
            else:
                await target.send_message(chat_id=TELEGRAM_CHAT_ID, text=clean)
        except Exception as e:
            print(f"safe_send fallback error: {e}")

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

def generate_lesson(words: list, p: dict, quiz_summary: str = None, grammar: dict = None) -> str:
    features = p.get("unlocked_features", [])
    # On enrichit chaque mot avec sa nuance si dispo, pour que Groq puisse l'intégrer
    words_with_nuance = []
    for w in words:
        entry = {"romaji": w["romaji"], "french": w["french"], "type": w.get("type", "?")}
        if w.get("nuance"):
            entry["nuance"] = w["nuance"]
        words_with_nuance.append(entry)
    words_str = json.dumps(words_with_nuance, ensure_ascii=False)

    extras = ""
    if "phrases_completes" in features:
        extras += "\n- Chaque mot dans une SITUATION DE VIE RÉELLE (restaurant, transport, rencontre...)"
    if "mini_dialogues" in features:
        extras += "\n- Ajoute un MINI-DIALOGUE de 2 répliques utilisant un des mots"

    quiz_section = f"\n\n---\nQuiz d'hier : {quiz_summary}" if quiz_summary else "\n\n---\nPremier jour — pas de quiz hier !"

    grammar_section = ""
    if grammar:
        ex = grammar.get("ex")
        if ex:
            example_instr = (
                f"Exemple de référence (RÉUTILISE-LE tel quel, ne l'invente pas) : {ex}\n"
                f"→ Présente ce point en 2-3 lignes max, puis recopie l'exemple en "
                f"romaji + hiragana + traduction française. Niveau débutant N5, pédagogique."
            )
        else:
            example_instr = (
                "→ Donne UN exemple concret simple (1-2 phrases romaji + hiragana + traduction "
                "française) qui illustre ce point. Niveau débutant N5, pédagogique."
            )
        grammar_section = (
            f"\n\n---\n📚 *POINT DE GRAMMAIRE* : *{grammar['name']}*\n"
            f"Définition : {grammar['desc']}\n"
            f"{example_instr}"
        )

    prompt = f"""Génère une leçon de japonais pour ces mots : {words_str}

RÈGLES STRICTES :
- Romaji + Hiragana uniquement (JAMAIS de Kanji)
- Pour les mots d'origine étrangère (sumaho, terebi, konpyuuta, kohi, biiru...) : transcris en KATAKANA, pas hiragana
- Si le romaji fourni est incorrect, corrige-le silencieusement
- Si la traduction française est inexacte, corrige-la silencieusement
- Tout en français sauf le japonais
- Concis, mobile-first
- Markdown léger : * autour de mots entiers seulement, jamais d'astérisque flottant{extras}

Pour CHAQUE mot, ce format exact :
*1.* MOT (hiragana ou katakana) — traduction
↳ Si la fiche fournit déjà une "nuance" dans son JSON, RECOPIE-LA TELLE QUELLE
   sur une ligne "Nuance : ...". Sinon, AJOUTE-EN UNE si la traduction simple
   écrase le sens (expressions, idiomes, mots culturels).
   Exemples :
     atto iu ma — le temps passe vite
     Nuance : litt. en un battement de cils
     chōdoii — parfait
     Nuance : litt. juste la bonne dose
Astuce : association mémo via une sonorité française familière (image vivante, drôle)
Exemple : phrase entière en hiragana (romaji) = traduction française

POUR LES VERBES uniquement, ajouter 2 lignes :
  Poli : taberu → tabemasu / tabemasen / tabemashita
  Te-form : taberu → tabete (sert à lier les actions, demander, requêter)

POUR LES ADJECTIFS en -i (atsui, samui, takai...), ajouter 1 ligne :
  Négatif : atsui → atsukunai

POUR LES ADJECTIFS en -na (kirei, shizuka...), ajouter 1 ligne :
  Avec nom : kirei na hana (une jolie fleur)
{grammar_section}

{quiz_section}"""

    raw = ask_groq(prompt, "Tu es un prof de japonais expert. Précis, concis, créatif sur les mnémos (sonorités françaises proches, images vivantes). Jamais de kanji. Distingue hiragana (mots natifs) et katakana (emprunts étrangers).")
    # Garde-fou : Groq slip parfois des kanji malgré l'instruction. On les
    # convertit en hiragana via pykakasi pour respecter la règle no-kanji.
    return _strip_kanji_to_hira(raw)

def generate_midday_question(p: dict, vocab: list) -> tuple:
    """Format standard : mot ↔ traduction. Renvoie (question_text, romaji, french, direction)."""
    words_data = p.get("words", {})
    candidates = [v for v in vocab if v["romaji"] in words_data and words_data[v["romaji"]].get("status") == "learning"]
    if not candidates:
        candidates = vocab[:10]
    word = random.choice(candidates)
    direction = random.choice(["fr_to_jp", "jp_to_fr"])
    if direction == "fr_to_jp":
        q = f"⚡ Micro-quiz 14h\n\nComment dit-on {word['french']} en japonais ?\n(romaji ou hiragana)"
    else:
        q = f"⚡ Micro-quiz 14h\n\nQue signifie {word['romaji']} ?"
    return q, word["romaji"], word["french"], direction


def generate_midday_cloze(p: dict, vocab: list) -> dict:
    """Génère un cloze : phrase courte avec un mot remplacé par ___.
    Renvoie un dict {'type':'cloze','answer':..,'french_answer':..,'masked':..,
    'fr_translation':..} ou None si génération échoue."""
    import re as _re
    words_data = p.get("words", {})
    candidates = [v for v in vocab if v["romaji"] in words_data and words_data[v["romaji"]].get("status") == "learning"]
    if not candidates:
        return None
    target = random.choice(candidates)
    prompt = (
        f"Génère UNE seule phrase japonaise courte (4-8 mots) utilisant le mot '{target['romaji']}' "
        f"(= '{target['french']}'). Pas de kanji, romaji Hepburn uniquement.\n\n"
        "Réponds STRICTEMENT dans ce format (2 lignes, sans rien d'autre) :\n"
        f"ROMAJI: <phrase complète incluant '{target['romaji']}'>\n"
        "FR: <traduction française de la phrase>"
    )
    try:
        result = ask_groq(
            prompt,
            "Prof de japonais. Réponds en suivant strictement le format ROMAJI/FR demandé.",
            max_tokens=150,
        ).strip()
        lines = [l for l in result.splitlines() if l.strip()]
        romaji_line = next((l.split(":", 1)[-1].strip() for l in lines if l.lower().startswith("romaji")), "")
        fr_line = next((l.split(":", 1)[-1].strip() for l in lines if l.lower().startswith("fr")), "")
        if not romaji_line or not fr_line:
            return None
        # Le mot cible doit apparaître dans la phrase (sinon on ne peut pas masquer)
        pat = _re.compile(r"\b" + _re.escape(target["romaji"]) + r"\b", _re.IGNORECASE)
        if not pat.search(romaji_line):
            return None
        masked = pat.sub("___", romaji_line, count=1)
        return {
            "type": "cloze",
            "answer": target["romaji"],
            "french_answer": target["french"],
            "masked": masked,
            "full": romaji_line,
            "fr_translation": fr_line,
        }
    except Exception as e:
        print(f"[cloze gen] error: {e}")
        return None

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

Format simple, émojis, motivant, 120 mots max. Évite le Markdown complexe.""",
        "Tu es un coach positif et direct."
    )

# ── Quiz sessions ────────────────────────────────────────────────────────────────

quiz_sessions: dict = {}

def _choose_direction(stats: dict) -> str:
    """Adaptative : pour un mot bien connu dans un sens, on demande dans l'autre.
    70% du temps on cible la direction la plus faible, 30% random pour variété."""
    fr_jp_t = stats.get("fr_to_jp_total", 0)
    jp_fr_t = stats.get("jp_to_fr_total", 0)
    if fr_jp_t < 2 and jp_fr_t < 2:
        # Nouveau mot, biais léger vers fr_to_jp (production)
        return "fr_to_jp" if random.random() > 0.4 else "jp_to_fr"
    fr_jp_rate = stats.get("fr_to_jp_correct", 0) / max(1, fr_jp_t)
    jp_fr_rate = stats.get("jp_to_fr_correct", 0) / max(1, jp_fr_t)
    if random.random() < 0.7:
        # Cible la direction faible
        return "fr_to_jp" if fr_jp_rate <= jp_fr_rate else "jp_to_fr"
    return random.choice(["fr_to_jp", "jp_to_fr"])

def quiz_start(chat_id: int, words: list, mode: str = "normal") -> dict:
    p = load_progress()
    word_stats = p.get("words", {})
    questions = []
    for w in words:
        if w.get("type") == "grammar":
            questions.append({
                "type": "grammar",
                "question_text": w["question_text"],
                "answer": w["answer"],
                "topic": w.get("topic", "grammaire"),
                "hint_used": False,
            })
        else:
            stats = word_stats.get(w["romaji"], {})
            direction = _choose_direction(stats)
            questions.append({
                "type": "word",
                "romaji": w["romaji"],
                "french": w["french"],
                "direction": direction,
                "hint_used": False,
            })
    random.shuffle(questions)
    session = {
        "questions": questions,
        "index": 0,
        "correct": 0,
        "wrong": [],
        "active": True,
        "mode": mode,
        "killchain": 0,
        "killchain_max": 0,
        "hints_used_count": 0,
        "retry_round": 0,
        "hiragana_answer_count": 0,  # nb de réponses contenant ≥1 hiragana (bonus si ratio ≥ 0.8)
    }
    quiz_sessions[chat_id] = session
    return session

def quiz_question_text(session: dict) -> str:
    q   = session["questions"][session["index"]]
    n   = session["index"] + 1
    tot = len(session["questions"])
    if q.get("type") == "grammar":
        return f"Question {n}/{tot} — 📚 Grammaire ({q.get('topic','')})\n{q['question_text']}"
    if q["direction"] == "fr_to_jp":
        return f"Question {n}/{tot} — FR vers JP\nComment dit-on {q['french']} en japonais ?\n(romaji ou hiragana)"
    else:
        return f"Question {n}/{tot} — JP vers FR\nQue signifie {_romaji_with_hira(q['romaji'])} ?"

def romaji_normalize(s: str) -> str:
    """Romaji is phonetic, not a fixed alphabet. Normalize across Hepburn/Kunrei
    + macron variants + long-vowel digraphs so 'kuukou' = 'kūkō' = 'kuko'."""
    s = s.lower().strip()
    # Macrons → plain vowel
    for a, b in [("ā","a"),("ē","e"),("ī","i"),("ō","o"),("ū","u")]:
        s = s.replace(a, b)
    # Hepburn → Kunrei (and vice versa) — unify
    for a, b in [("shi","si"),("chi","ti"),("tsu","tu"),("fu","hu"),
                 ("ji","zi"),("ja","zya"),("ju","zyu"),("jo","zyo"),
                 ("sha","sya"),("shu","syu"),("sho","syo"),
                 ("cha","tya"),("chu","tyu"),("cho","tyo")]:
        s = s.replace(a, b)
    # Collapse common long-vowel digraphs
    for a, b in [("oo","o"),("ou","o"),("uu","u"),("ei","e"),("aa","a"),("ii","i")]:
        s = s.replace(a, b)
    return s

def _sentences_equivalent(a: str, b: str) -> bool:
    """Phrases romaji équivalentes phonétiquement ? Ignore Hepburn/Kunrei,
    macrons, long vowels (ou/o, uu/u), espacement, ponctuation, doublons (Unn/Un)."""
    def tokenize(s):
        s = s.lower().strip()
        s = "".join(c if c.isalnum() or c.isspace() else " " for c in s)
        return [t for t in s.split() if t]
    at, bt = tokenize(a), tokenize(b)
    if not at or not bt:
        return False
    if len(at) == len(bt):
        matches = sum(1 for x, y in zip(at, bt) if romaji_match(x, y))
        return matches / len(at) >= 0.8
    # Tokens count diffèrent (ex: "nanimo" vs "nani mo") → compare versions normalisées jointes
    aj = "".join(romaji_normalize(t) for t in at)
    bj = "".join(romaji_normalize(t) for t in bt)
    return SequenceMatcher(None, aj, bj).ratio() >= 0.85


def romaji_match(user: str, correct: str) -> bool:
    """Lenient match — accepts romaji variants, macrons, accents (é/è/à), minor typos.
    Si user contient des hiragana/katakana, on les convertit en romaji avant compare."""
    if not user or not correct:
        return False
    u_raw = user.strip()
    # Convertit jp (kanji + kana) → romaji si l'user a tapé en japonais
    if _has_hiragana(u_raw) or any(0x4E00 <= ord(c) <= 0x9FFF for c in u_raw):
        converted = _japanese_to_romaji(u_raw)
        if converted:
            u_raw = converted
    # Strip accents (é → e, ā → a, etc.) sur les 2 côtés
    u = _strip_accents(u_raw.lower())
    c = _strip_accents(correct.lower().strip())
    if u == c:
        return True
    if len(u) >= 3 and (u in c or c in u):
        return True
    nu = romaji_normalize(u)
    nc = romaji_normalize(c)
    if nu == nc:
        return True
    if len(nu) >= 3 and (nu in nc or nc in nu):
        return True
    threshold = 0.85 if len(nc) <= 4 else 0.78
    return SequenceMatcher(None, nu, nc).ratio() >= threshold

def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

# ── Interaction logger (persistant sur volume, lecture via /logs N) ─────────────

_INTERACTION_LOG = None

def _interaction_logger():
    global _INTERACTION_LOG
    if _INTERACTION_LOG is None:
        try:
            _INTERACTION_LOG = logging.getLogger("sensei_interactions")
            _INTERACTION_LOG.setLevel(logging.INFO)
            _INTERACTION_LOG.propagate = False
            log_path = os.path.join(DATA_DIR, "interactions.log")
            h = logging.handlers.RotatingFileHandler(
                log_path, maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8"
            )
            h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
            _INTERACTION_LOG.addHandler(h)
        except Exception as e:
            print(f"interaction logger init error: {e}")
    return _INTERACTION_LOG

def log_event(direction: str, text: str):
    """direction: 'IN' (user), 'OUT' (bot), 'ERR'. Tronque à 500 chars."""
    try:
        lg = _interaction_logger()
        if lg:
            prefix = {"IN": "👤", "OUT": "🤖", "ERR": "❌"}.get(direction, "?")
            t = (text or "").replace("\n", " ⏎ ")[:500]
            lg.info(f"{prefix} [{direction}] {t}")
    except Exception:
        pass


def _has_hiragana(s: str) -> bool:
    """True si le texte contient au moins un caractère hiragana (U+3040–U+309F)
    ou katakana (U+30A0–U+30FF)."""
    if not s:
        return False
    for c in s:
        cp = ord(c)
        if 0x3040 <= cp <= 0x309F or 0x30A0 <= cp <= 0x30FF:
            return True
    return False

def _romaji_with_hira(romaji: str) -> str:
    """Renvoie 'romaji (hiragana)' via jaconv. Si conversion échoue → juste romaji."""
    if not romaji:
        return romaji
    try:
        import jaconv
        hira = jaconv.alphabet2kana(romaji)
        if hira and hira != romaji:
            return f"{romaji} ({hira})"
    except Exception:
        pass
    return romaji


def _japanese_to_romaji(text: str) -> str:
    """Convertit du texte japonais mixte (kanji + kana) en romaji Hepburn.
    Utilise pykakasi pour les kanji (jaconv ne gère que les kana)."""
    if not text:
        return ""
    try:
        import pykakasi
        kks = pykakasi.kakasi()
        return "".join(item.get("hepburn", "") for item in kks.convert(text))
    except Exception:
        # Fallback jaconv kana-only si pykakasi indispo
        try:
            import jaconv
            return jaconv.kana2alphabet(jaconv.kata2hira(text))
        except Exception:
            return text


# Run de kanji + hiragana adjacents (les okurigana donnent à pykakasi le contexte
# pour la bonne lecture : 来ました → きました et pas らいました).
_KANJI_RUN_RE = re.compile(r"[ぁ-ゖ]*(?:[一-鿿]+[ぁ-ゖ]*)+")

def _strip_kanji_to_hira(text: str) -> str:
    """Remplace les kanji par leur lecture hiragana (via pykakasi).
    Préserve les caractères non-kanji (kana, latin, ponctuation, etc.).
    IMPORTANT : on ne passe à pykakasi QUE les runs kanji/hiragana, jamais le
    texte entier — convert() sur du texte mixte renvoie des chunks 'orig' qui
    se chevauchent et dupliquent des bouts de lignes (leçon du 2026-06-05)."""
    if not text or not any(0x4E00 <= ord(c) <= 0x9FFF for c in text):
        return text
    try:
        import pykakasi
        kks = pykakasi.kakasi()

        def _conv(m):
            run = m.group(0)
            try:
                hira = "".join(c.get("hira") or c.get("orig", "") for c in kks.convert(run))
                return hira or run
            except Exception:
                return run

        return _KANJI_RUN_RE.sub(_conv, text)
    except Exception:
        return text

# ── Grammaire ────────────────────────────────────────────────────────────────────

# Chaque point porte :
#   desc : explication courte (injectée dans la leçon)
#   ex   : UN exemple correct, complet (la leçon doit le RÉUTILISER, pas en inventer)
#   q    : banque de questions curées {question, réponse romaji courte non-ambigüe}.
#          Vérifiées à la main → la Q et sa réponse ne se contredisent jamais
#          (contrairement à la génération libre Groq d'avant).
GRAMMAR_POINTS = [
    {"name": "Particule は (wa)",
     "desc": "Marqueur de THÈME : « quant à… ». Pose le sujet dont on parle.",
     "ex": "Watashi wa gakusei desu. = Je suis étudiant. (litt. « quant à moi, étudiant »)",
     "q": [
         {"q": "Pour marquer le thème « moi » dans « Watashi ___ gakusei desu », quelle particule ?", "a": "wa"},
         {"q": "La particule de thème は se prononce comment en romaji ?", "a": "wa"},
     ]},
    {"name": "Particule を (wo/o)",
     "desc": "Marqueur d'OBJET direct : l'action porte sur ce mot.",
     "ex": "Ringo o tabemasu. = Je mange une pomme.",
     "q": [
         {"q": "« Je mange une pomme » : Ringo ___ tabemasu. Quelle particule d'objet ?", "a": "o"},
         {"q": "Quelle particule marque l'objet direct (le mot que l'action subit) ?", "a": "o"},
     ]},
    {"name": "Particule に (ni)",
     "desc": "Destination, but, moment précis, ET lieu d'EXISTENCE (avec aru/iru).",
     "ex": "Gakkou ni ikimasu. = Je vais à l'école.",
     "q": [
         {"q": "« Je vais À l'école » : Gakkou ___ ikimasu. Particule de destination ?", "a": "ni"},
         {"q": "Pour situer où une chose EXISTE (Heya ni neko ga imasu), quelle particule de lieu ?", "a": "ni"},
     ]},
    {"name": "Particule で (de)",
     "desc": "LIEU où se déroule l'action, ou MOYEN/instrument.",
     "ex": "Densha de ikimasu. = J'y vais en train.",
     "q": [
         {"q": "« J'y vais EN train » (moyen) : Densha ___ ikimasu. Quelle particule ?", "a": "de"},
         {"q": "Pour le LIEU de l'action (Resutoran ___ tabemasu = manger au resto), quelle particule ?", "a": "de"},
     ]},
    {"name": "Particule から (kara)",
     "desc": "ORIGINE, point de départ (lieu ou temps) : « à partir de / depuis ».",
     "ex": "Nihon kara kimashita. = Je viens du Japon.",
     "q": [
         {"q": "« Je viens DU Japon » : Nihon ___ kimashita. Particule d'origine ?", "a": "kara"},
         {"q": "« À partir de 9h » : kuji ___. Quelle particule ?", "a": "kara"},
     ]},
    {"name": "Particule まで (made)",
     "desc": "LIMITE : « jusqu'à » (lieu ou temps).",
     "ex": "Kuukou made ikimasu. = Je vais jusqu'à l'aéroport.",
     "q": [
         {"q": "« JUSQU'À l'aéroport » : Kuukou ___ ikimasu. Quelle particule de limite ?", "a": "made"},
         {"q": "« Jusqu'à 5h » : goji ___. Quelle particule ?", "a": "made"},
     ]},
    {"name": "Particule と (to)",
     "desc": "ET (liste exhaustive : A et B, complet) ou AVEC (accompagnement).",
     "ex": "Tomodachi to ikimasu. = J'y vais avec un ami.",
     "q": [
         {"q": "« AVEC un ami » : Tomodachi ___ ikimasu. Quelle particule ?", "a": "to"},
         {"q": "« Du pain ET du café » (liste complète) : pan ___ koohii. Quelle particule ?", "a": "to"},
     ]},
    {"name": "Particule や (ya)",
     "desc": "ET non-exhaustif : « …, … entre autres » (liste d'exemples, non complète).",
     "ex": "Ringo ya banana o kaimasu. = J'achète des pommes, des bananes (entre autres).",
     "q": [
         {"q": "Pour énumérer SANS être exhaustif (pommes, bananes… entre autres) : Ringo ___ banana. Quelle particule ?", "a": "ya"},
     ]},
    {"name": "Forme polie -masu",
     "desc": "Politesse standard du verbe (présent/futur).",
     "ex": "taberu → tabemasu (je mange) ; nomu → nomimasu (je bois).",
     "q": [
         {"q": "Mets « taberu » (manger) à la forme polie -masu.", "a": "tabemasu"},
         {"q": "Mets « nomu » (boire) à la forme polie -masu.", "a": "nomimasu"},
     ]},
    {"name": "Forme négative -masen",
     "desc": "Négation polie (présent/futur).",
     "ex": "tabemasu → tabemasen (je ne mange pas).",
     "q": [
         {"q": "« Je ne mange pas » (négatif poli de tabemasu) ?", "a": "tabemasen"},
         {"q": "Forme négative polie de « nomimasu » (boire) ?", "a": "nomimasen"},
     ]},
    {"name": "Passé poli -mashita",
     "desc": "Action terminée, polie.",
     "ex": "tabemasu → tabemashita (j'ai mangé).",
     "q": [
         {"q": "« J'ai mangé » (passé poli de tabemasu) ?", "a": "tabemashita"},
         {"q": "Passé poli de « ikimasu » (aller) ?", "a": "ikimashita"},
     ]},
    {"name": "Forme te (て-form)",
     "desc": "Relie des actions, sert aux demandes douces (-te kudasai) et au progressif.",
     "ex": "miru → mite ; « Mite kudasai » = Regardez s'il vous plaît.",
     "q": [
         {"q": "Forme TE de « taberu » (manger) ?", "a": "tabete"},
         {"q": "« Regardez s'il vous plaît » : ___ kudasai (verbe miru à la forme te).", "a": "mite"},
     ]},
    {"name": "Adjectifs en -i",
     "desc": "Se conjuguent seuls (sans desu) : négatif -kunai, passé -katta.",
     "ex": "atsui (chaud) → atsukunai (pas chaud) → atsukatta (il faisait chaud).",
     "q": [
         {"q": "Négatif de l'adjectif « atsui » (chaud) ?", "a": "atsukunai"},
         {"q": "« samui » (froid) au passé (« il faisait froid ») ?", "a": "samukatta"},
     ]},
    {"name": "Adjectifs en -na",
     "desc": "Ont besoin de « na » pour qualifier un nom.",
     "ex": "kirei na hana = une jolie fleur ; shizuka na machi = une ville calme.",
     "q": [
         {"q": "« une jolie fleur » : kirei ___ hana. Quelle syllabe s'ajoute devant le nom ?", "a": "na"},
         {"q": "Relier un adjectif en -na à un nom (shizuka ___ machi = ville calme) : quelle syllabe ?", "a": "na"},
     ]},
    {"name": "Particule interrogative か (ka)",
     "desc": "Placée en fin de phrase, transforme l'affirmation en question.",
     "ex": "Genki desu ka? = Ça va ?",
     "q": [
         {"q": "Pour transformer « Genki desu » en QUESTION, quelle particule à la fin ?", "a": "ka"},
         {"q": "« Vous êtes étudiant ? » : Gakusei desu ___ ?", "a": "ka"},
     ]},
    {"name": "Démonstratifs ko/so/a/do",
     "desc": ("KO = près de MOI, SO = près de TOI, A = loin des deux, DO = question. "
              "Pronom (la chose) : kore/sore/are/dore. + nom : kono/sono/ano/dono + nom. "
              "Lieu : koko/soko/asoko/doko."),
     "ex": "Kore wa hon desu. = Ceci (près de moi) est un livre. | Kono hon = ce livre-ci. | Doko desu ka? = C'est où ?",
     "q": [
         {"q": "Tu montres un objet PRÈS DE TOI : « ___ wa nan desu ka ? » (qu'est-ce que c'est ?). Quel PRONOM démonstratif ?", "a": "kore"},
         {"q": "« CE livre-ci » (proche de toi), démonstratif + nom : « ___ hon ». Quel mot ?", "a": "kono"},
         {"q": "« Lequel ? » (parmi plusieurs) se dit ___ ?", "a": "dore"},
         {"q": "« Où ? / C'est où ? » : ___ desu ka ?", "a": "doko"},
     ]},
    {"name": "Copule desu",
     "desc": "= être (poli), en fin de phrase nominale.",
     "ex": "Watashi wa furansu-jin desu. = Je suis français.",
     "q": [
         {"q": "« Je suis français » : Watashi wa furansu-jin ___. Quelle copule polie (= être) ?", "a": "desu"},
     ]},
    {"name": "Existence aru / iru",
     "desc": "iru → êtres vivants ; aru → objets/abstrait. Polis : imasu / arimasu.",
     "ex": "Neko ga imasu. = Il y a un chat. | Hon ga arimasu. = Il y a un livre.",
     "q": [
         {"q": "« Il y a un chat » (vivant) : Neko ga ___. (forme polie de iru)", "a": "imasu"},
         {"q": "« Il y a un livre » (objet) : Hon ga ___. (forme polie de aru)", "a": "arimasu"},
     ]},
    {"name": "Counters généraux",
     "desc": "Compteur natif générique pour les objets : hitotsu, futatsu, mittsu…",
     "ex": "hitotsu = 1, futatsu = 2, mittsu = 3 (objets).",
     "q": [
         {"q": "Compter « un objet » (compteur natif générique) ?", "a": "hitotsu"},
         {"q": "« deux objets » (compteur natif générique) ?", "a": "futatsu"},
     ]},
    {"name": "tai (envie de)",
     "desc": "Base -masu du verbe sans -masu + -tai = « vouloir faire ».",
     "ex": "taberu → tabetai (je veux manger) ; nomu → nomitai (je veux boire).",
     "q": [
         {"q": "« Je veux manger » à partir de taberu (+ -tai) ?", "a": "tabetai"},
         {"q": "« Je veux boire » à partir de nomu (+ -tai) ?", "a": "nomitai"},
     ]},
]

def _pick_grammar(p: dict) -> dict:
    """Sélection AVEC MÉMOIRE : avance d'un point à chaque nouvelle leçon et ne
    redonne jamais le même point deux fois de suite. Corrige le bug « la même
    leçon (grammaire) proposée 2× de suite » : avant, l'index était figé sur le
    jour calendaire → toute leçon du même jour ressortait le point identique.
    L'index est persisté dans progress.json par l'appelant (save_progress)."""
    n = len(GRAMMAR_POINTS)
    last = p.get("grammar_idx")
    if not isinstance(last, int):
        idx = date.today().toordinal() % n   # 1re fois : départ déterministe
    else:
        idx = (last + 1) % n                 # sinon : point suivant (jamais le même)
    p["grammar_idx"] = idx
    return GRAMMAR_POINTS[idx]

# Compat : ancien nom, sans mémoire (à éviter, gardé si appelé ailleurs).
def _today_grammar() -> dict:
    return GRAMMAR_POINTS[date.today().toordinal() % len(GRAMMAR_POINTS)]

def _generate_grammar_question(grammar: dict, p: dict = None) -> dict:
    """Question de grammaire. Priorité à la BANQUE CURÉE (Q/R vérifiées, jamais
    contradictoires) ; on évite de reposer la même qu'au tour précédent. Groq
    sert uniquement de secours si un point n'a pas de banque.
    Renvoie {'question_text', 'answer', 'topic'} ou None."""
    bank = grammar.get("q") or []
    if bank:
        last_q = (p or {}).get("last_grammar_q")
        choices = [qa for qa in bank if qa["q"] != last_q] or bank
        qa = random.choice(choices)
        if p is not None:
            p["last_grammar_q"] = qa["q"]
        return {"question_text": qa["q"], "answer": qa["a"], "topic": grammar["name"]}

    # ── Secours Groq (point sans banque) ──
    prompt = (
        f"Sujet : grammaire japonaise pour débutant — {grammar['name']}.\n"
        f"Définition : {grammar['desc']}\n\n"
        "Génère UNE seule question pratique courte (niveau débutant N5), avec UNE seule réponse non-ambigüe en romaji.\n"
        "IMPÉRATIF : la réponse attendue doit être EXACTEMENT le mot que la question demande (pas de contradiction).\n\n"
        "Format STRICT (deux lignes, rien d'autre, pas de markdown) :\n"
        "Q: <question en français, max 1 phrase, peut contenir des romaji>\n"
        "A: <réponse attendue en romaji Hepburn, 1-3 mots>"
    )
    try:
        result = ask_groq(
            prompt,
            "Prof de japonais N5. Format strict Q:/A: uniquement.",
            max_tokens=150,
        ).strip()
        lines = [l for l in result.splitlines() if l.strip()]
        q_line = next((l.split(":", 1)[-1].strip() for l in lines if l.lower().startswith("q")), "")
        a_line = next((l.split(":", 1)[-1].strip() for l in lines if l.lower().startswith("a")), "")
        if not q_line or not a_line:
            return None
        return {"question_text": q_line, "answer": a_line, "topic": grammar["name"]}
    except Exception as e:
        print(f"[grammar Q gen] error: {e}")
        return None

# Mots-outils français ignorés lors du matching par mots-clés (l'apprenant
# peut les ajouter/omettre sans que ce soit une erreur : "être en colère" = "en colère").
_FR_FILLER = {
    "etre", "avoir", "cest", "c", "est", "le", "la", "les", "un", "une", "de",
    "des", "du", "d", "l", "a", "au", "aux", "en", "se", "s", "qui", "que",
    "ce", "il", "elle", "on", "y", "ne", "pas", "et", "ou", "mon", "ma", "ton",
    "ta", "son", "sa", "trop", "tres", "faire", "quelque", "chose", "quelqu",
}

def _fr_tokens(s: str) -> list:
    import re as _re
    s = _strip_accents(s.lower())
    s = _re.sub(r"\([^)]*\)", " ", s)      # vire les (parenthèses) d'explication
    s = _re.sub(r"[^a-z0-9]+", " ", s)     # ponctuation/apostrophes → espace
    return [w for w in s.split() if w]

def _fr_content(s: str) -> list:
    """Mots significatifs (hors mots-outils)."""
    return [w for w in _fr_tokens(s) if w not in _FR_FILLER]

def french_match(user: str, correct: str) -> bool:
    """Lenient match for french answers — gère '/' ET ',' comme séparateurs
    d'alternatives (ex: "suffire, être assez" = 2 formulations, pas 1 réponse
    exigeant les deux mots), accents, typos, parenthèses d'explication, et
    mots-outils ajoutés/omis."""
    import re as _re
    if not user or not correct:
        return False
    u = _strip_accents(user.lower().strip())
    u_content = _fr_content(user)
    # Parenthèses d'explication retirées UNE FOIS globalement, AVANT de scinder
    # sur "," / "/" — sinon un exemple du style "oeuvre (série, film, peinture)"
    # se ferait éclater en bouts de phrase incohérents sur la virgule interne.
    correct_bare = _re.sub(r"\([^)]*\)", " ", correct.lower())
    for part in _re.split(r"[/,]", correct_bare):
        p_norm = _strip_accents(part.strip())
        if p_norm and len(u) >= 2:
            if u == p_norm:
                return True
            if len(u) >= 3 and len(p_norm) >= 3 and (u in p_norm or p_norm in u):
                return True
            if SequenceMatcher(None, u, p_norm).ratio() >= 0.82:
                return True
        # Couverture par mots-clés : tous les mots significatifs de la réponse
        # attendue sont retrouvés (fuzzy) dans la réponse de l'apprenant.
        c_content = _fr_content(part)
        if c_content and u_content:
            def _word_hit(cw):
                for uw in u_content:
                    if uw == cw:
                        return True
                    if len(cw) >= 4 and len(uw) >= 4 and (cw in uw or uw in cw):
                        return True
                    if SequenceMatcher(None, uw, cw).ratio() >= 0.82:
                        return True
                return False
            if all(_word_hit(cw) for cw in c_content):
                return True
    return False

def _ai_semantic_check(direction: str, romaji: str, french: str, user_answer: str) -> bool:
    """Dernier recours quand le matching lexical (romaji_match/french_match) a déjà
    échoué : demande à Groq si la réponse est CORRECTE SUR LE SENS malgré une
    formulation/mot différent (synonyme, paraphrase, autre angle) — romaji_match
    et french_match ne comparent que du texte (substring/ratio de caractères),
    ils ne peuvent pas savoir que "assez" = "suffisant" ou "ne pas suffire" =
    "ne pas être suffisant". Best-effort : toute erreur réseau/parsing → False
    (on reste sur le verdict lexical, jamais de faux positif silencieux)."""
    try:
        if direction == "fr_to_jp":
            prompt = (
                f"Mot japonais attendu : '{romaji}' (romaji), qui signifie '{french}' en français.\n"
                f"L'apprenant devait traduire '{french}' en japonais et a répondu : '{user_answer}'.\n"
                "Est-ce que sa réponse est un mot/expression JAPONAIS correct et acceptable pour "
                "ce sens — même si ce n'est pas exactement le mot attendu (synonyme, forme "
                "alternative valide) ? Si ce n'est manifestement pas le bon sens ou pas du "
                "japonais valide, réponds NON."
            )
        else:
            prompt = (
                f"Le mot japonais '{romaji}' signifie '{french}' en français.\n"
                f"L'apprenant devait dire ce que ça signifie et a répondu : '{user_answer}'.\n"
                "Est-ce que sa réponse traduit correctement ce sens — même reformulée "
                "différemment (synonyme, paraphrase, autre angle) ?"
            )
        resp = ask_groq(
            prompt,
            "Tu es un correcteur de japonais strict mais qui reconnaît les synonymes et "
            "paraphrases valides. Réponds UNIQUEMENT par OUI ou NON, rien d'autre.",
            max_tokens=5,
        )
        return resp.strip().upper().startswith("OUI")
    except Exception as e:
        print(f"[ai semantic check] error: {e}")
        return False

def quiz_check(session: dict, answer: str, p: dict) -> tuple:
    q   = session["questions"][session["index"]]
    ans = answer.strip().lower()
    raw_answer = answer.strip()
    via_ai = False

    # Question grammaire : on compare avec romaji_match (lenient) sur la réponse attendue
    if q.get("type") == "grammar":
        ok = romaji_match(ans, q["answer"])
        # Pas de SRS update pour la grammaire (pas un mot du vocab)
    elif q["direction"] == "fr_to_jp":
        ok = romaji_match(ans, q["romaji"])
        if not ok:
            ok = _ai_semantic_check("fr_to_jp", q["romaji"], q["french"], raw_answer)
            via_ai = ok
    else:
        ok = french_match(ans, q["french"])
        if not ok:
            ok = _ai_semantic_check("jp_to_fr", q["romaji"], q["french"], raw_answer)
            via_ai = ok

    session["correct"] += ok
    if not ok:
        # Pour grammaire on track la "topic" en wrong, pour vocab on track le romaji
        session["wrong"].append(q.get("topic") if q.get("type") == "grammar" else q["romaji"])

    # Killchain : streak de bonnes réponses consécutives dans CETTE session
    if ok:
        session["killchain"] = session.get("killchain", 0) + 1
        session["killchain_max"] = max(session.get("killchain_max", 0), session["killchain"])
    else:
        session["killchain"] = 0

    # Bonus tracking : compteur de réponses contenant du hiragana
    # Au quiz-end : bonus si hiragana_answer_count / total >= 0.8
    session.setdefault("hiragana_answer_count", 0)
    if _has_hiragana(raw_answer):
        session["hiragana_answer_count"] += 1

    # SRS update : "hint" si on a aidé pour cette question (uniquement mots, pas grammaire)
    if q.get("type") != "grammar":
        result_for_srs = "hint" if (ok and q.get("hint_used")) else ok
        update_after_quiz(p, q["romaji"], result_for_srs, direction=q["direction"])

    # Feedback avec hiragana en plus du romaji
    if q.get("type") == "grammar":
        fb = f"Correct ! Réponse : {q['answer']}" if ok else f"Raté — Réponse : {q['answer']}"
    elif q["direction"] == "fr_to_jp":
        rh = _romaji_with_hira(q["romaji"])
        fb = f"Correct ! {rh} = {q['french']}" if ok else f"Raté — {q['french']} = {rh}"
    else:
        rh = _romaji_with_hira(q["romaji"])
        fb = f"Correct ! {rh} = {q['french']}" if ok else f"Raté — {rh} = {q['french']}"

    prefix = "✅" if ok else "❌"
    if ok and q.get("hint_used"):
        fb += " 💡"  # marqueur indice utilisé
    if ok and session["killchain"] >= 3:
        chain = session["killchain"]
        if chain >= 20:
            badge = f"🏆 ON FIRE x{chain}"
        elif chain >= 10:
            badge = f"💥 KILLCHAIN x{chain}"
        elif chain >= 5:
            badge = f"🔥 x{chain}"
        else:
            badge = f"🔥 x{chain}"
        fb += f"  ·  {badge}"

    if via_ai:
        fb += "\n💡 Formulation différente mais correcte, acceptée."
    # Détection "presque" : ok mais pas exact après normalisation → mini-leçon
    # (pas de sens si validé par l'IA — c'est une autre formulation, pas un "presque")
    elif ok:
        near_miss_note = _near_miss_note(q, raw_answer)
        if near_miss_note:
            fb += "\n" + near_miss_note

    return ok, f"{prefix} {fb}"


def _near_miss_note(q: dict, raw_answer: str) -> str:
    """Si l'user a tapé une variante acceptée mais pas exacte (ex: きよだい pour
    kyoudai, ou 'kyodai' pour 'kyoudai'), renvoie un petit conseil pédagogique."""
    try:
        if q.get("type") == "grammar":
            return ""  # pas de "direction" sur les questions de grammaire
        if q["direction"] == "fr_to_jp":
            user_text = raw_answer
            user_hira = ""
            if _has_hiragana(raw_answer):
                try:
                    import jaconv
                    user_hira = raw_answer
                    user_text = jaconv.kana2alphabet(jaconv.kata2hira(raw_answer))
                except Exception:
                    pass
            u_norm = romaji_normalize(_strip_accents(user_text.lower().strip()))
            c_norm = romaji_normalize(_strip_accents(q["romaji"].lower().strip()))
            if u_norm == c_norm:
                return ""  # parfait après norm — pas de note
            note = f"💡 Presque ! Tu as écrit '{raw_answer}', exact c'est '{q['romaji']}'"
            # Si user a tapé en hiragana, montrer aussi l'hiragana canonique attendu
            if user_hira:
                try:
                    import jaconv
                    expected_hira = jaconv.alphabet2kana(q["romaji"])
                    note += f"\n   En hiragana : {expected_hira}  (tu as écrit {user_hira})"
                    # Détection spécifique : confusion grand/petit yo, ya, yu
                    small_kana = {"ゃ", "ゅ", "ょ"}
                    big_kana   = {"や", "ゆ", "よ"}
                    user_chars = set(user_hira)
                    expected_chars = set(expected_hira)
                    if (small_kana & expected_chars) and (big_kana & user_chars):
                        note += "\n   ⚠️ Attention : c'est le PETIT ょ/ゃ/ゅ (yō-on contracté), pas le grand よ/や/ゆ."
                    elif (big_kana & expected_chars) and (small_kana & user_chars):
                        note += "\n   ⚠️ Attention : ici c'est le GRAND よ/や/ゆ, pas le petit ょ/ゃ/ゅ."
                except Exception:
                    pass
            return note
        else:
            # jp_to_fr : compare strip-accent user vs strip-accent options
            u_norm = _strip_accents(raw_answer.lower().strip())
            opts = [_strip_accents(part.strip()) for part in q["french"].lower().split("/")]
            if u_norm in opts:
                return ""
            return f"💡 Presque ! Tu as écrit '{raw_answer}', le mot exact c'est '{q['french']}'"
    except Exception:
        return ""

# ── Reward photos ────────────────────────────────────────────────────────────────

_REDDIT_UA = "Sensei-Bot/1.0 (Telegram learning bot)"
_IMG_EXTS  = (".jpg", ".jpeg", ".png", ".webp", ".gif")
_REWARD_LOCK = asyncio.Lock()  # sérialise les rewards pour éviter race conditions
_PROGRESS_LOCK = asyncio.Lock()  # sérialise progress.json : évite que job planifié + message user s'écrasent


def _with_progress_lock(fn):
    """Sérialise un handler/job qui fait load→modif→save sur progress.json.
    Empêche un job planifié (8h/14h/20h) d'écraser une mise à jour user en cours
    (streak/SRS perdus). Marche pour handler(update, context) ET job(bot)."""
    async def _wrapped(*args, **kwargs):
        async with _PROGRESS_LOCK:
            return await fn(*args, **kwargs)
    return _wrapped


# ── Code d'accès (verrou bot) ──────────────────────────────────────────────────
# BOT_PASSCODE vide => désactivé (bot normal). Sinon : tant que verrouillé, le bot
# bloque TOUT ; taper le code déverrouille pour BOT_PASSCODE_TTL_H heures.
# Re-verrouillage auto au redémarrage. NB : ne cache PAS l'historique Telegram déjà reçu.
PASSCODE       = os.getenv("BOT_PASSCODE", "").strip()
PASSCODE_TTL_H = float(os.getenv("BOT_PASSCODE_TTL_H", "6"))
_UNLOCK_UNTIL  = [0.0]

async def _passcode_gate_handler(update, context):
    """Handler prioritaire (group=-1) : bloque tout tant que le code n'est pas saisi."""
    if not PASSCODE:
        return
    import time as _t
    now = _t.time()
    if _UNLOCK_UNTIL[0] > now:
        return  # déverrouillé : laisse les autres handlers tourner
    msg  = update.effective_message
    text = (getattr(msg, "text", "") or "").strip() if msg else ""
    if text == PASSCODE:
        _UNLOCK_UNTIL[0] = now + PASSCODE_TTL_H * 3600
        if msg:
            try:
                await msg.reply_text(f"🔓 Déverrouillé pour {int(PASSCODE_TTL_H)}h.")
            except Exception:
                pass
        raise ApplicationHandlerStop
    if msg:
        try:
            await msg.reply_text("🔒 Bot verrouillé. Tape le code d'accès pour continuer.")
        except Exception:
            pass
    raise ApplicationHandlerStop

# Cache pour le token OAuth Reddit
_reddit_token_cache = {"token": None, "expires_at": 0.0}

async def _reddit_oauth_token():
    """Récupère un access_token OAuth Reddit (script-type app) si configuré."""
    import time as _t
    import base64 as _b64
    now = _t.time()
    if _reddit_token_cache["token"] and now < _reddit_token_cache["expires_at"] - 60:
        return _reddit_token_cache["token"]
    cid     = os.getenv("REDDIT_CLIENT_ID")
    csecret = os.getenv("REDDIT_CLIENT_SECRET")
    user    = os.getenv("REDDIT_USERNAME")
    pw      = os.getenv("REDDIT_PASSWORD")
    if not all([cid, csecret, user, pw]):
        return None
    try:
        creds = _b64.b64encode(f"{cid}:{csecret}".encode()).decode()
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                "https://www.reddit.com/api/v1/access_token",
                headers={"Authorization": f"Basic {creds}", "User-Agent": _REDDIT_UA},
                data={"grant_type": "password", "username": user, "password": pw},
            )
            if r.status_code != 200:
                print(f"Reddit OAuth {r.status_code}: {r.text[:200]}")
                return None
            data = r.json()
            tok = data.get("access_token")
            exp = data.get("expires_in", 3600)
            if tok:
                _reddit_token_cache["token"] = tok
                _reddit_token_cache["expires_at"] = now + exp
            return tok
    except Exception as e:
        print(f"Reddit OAuth error: {e}")
        return None

async def _reddit_fetch_top(subreddit: str, time_range: str = "week", limit: int = 25) -> list:
    # 1) Tentative cookie navigateur (le plus simple pour NSFW, contourne OAuth)
    cookie = os.getenv("REDDIT_COOKIE", "").strip()
    if cookie:
        url = f"https://www.reddit.com/r/{subreddit}/top.json?t={time_range}&limit={limit}&raw_json=1"
        headers = {"Cookie": cookie, "User-Agent": _REDDIT_UA}
        try:
            async with httpx.AsyncClient(timeout=15, headers=headers) as client:
                r = await client.get(url)
                if r.status_code == 200:
                    return r.json().get("data", {}).get("children", [])
                print(f"Reddit cookie r/{subreddit} {r.status_code} — cookie peut-être expiré")
        except Exception as e:
            print(f"Reddit cookie fetch error: {e}")

    # 2) Fallback OAuth (script-type app)
    token = await _reddit_oauth_token()
    if token:
        url = f"https://oauth.reddit.com/r/{subreddit}/top?t={time_range}&limit={limit}&raw_json=1"
        headers = {"Authorization": f"Bearer {token}", "User-Agent": _REDDIT_UA}
    else:
        # 3) Fallback anonyme (SFW seulement)
        url = f"https://www.reddit.com/r/{subreddit}/top.json?t={time_range}&limit={limit}&raw_json=1"
        headers = {"User-Agent": _REDDIT_UA}
    try:
        async with httpx.AsyncClient(timeout=15, headers=headers) as client:
            r = await client.get(url)
            if r.status_code == 403 and not token:
                print(f"Reddit r/{subreddit} 403 (NSFW — configure REDDIT_COOKIE depuis ton navigateur)")
                return []
            if r.status_code != 200:
                print(f"Reddit r/{subreddit} {r.status_code}")
                return []
            return r.json().get("data", {}).get("children", [])
    except Exception as e:
        print(f"Reddit fetch error: {e}")
        return []

async def _reddit_search_top(subreddits: list, query: str, time_range: str = "year", limit: int = 25) -> list:
    """Recherche par mot-clé restreinte au pool REWARD_SUBREDDITS (restrict_sr=on).
    Permet aux thèmes façon rule34 (feet, jasmine, mulan…) de rester pertinents
    même quand le mot-clé n'a aucun rapport avec le NOM des subs configurés
    (ex: 'jasmine' trouvé dans r/disneyporn, pas dans un sub qui s'appellerait 'jasmine')."""
    from urllib.parse import urlencode
    cookie = os.getenv("REDDIT_COOKIE", "").strip()
    pool = "+".join(subreddits)
    params = {"q": query, "restrict_sr": "on", "sort": "top", "t": time_range, "limit": str(limit), "raw_json": "1"}
    url = f"https://www.reddit.com/r/{pool}/search.json?" + urlencode(params)
    headers = {"User-Agent": _REDDIT_UA}
    if cookie:
        headers["Cookie"] = cookie
    try:
        async with httpx.AsyncClient(timeout=15, headers=headers) as client:
            r = await client.get(url)
            if r.status_code != 200:
                print(f"[reddit] search '{query}' dans {pool} HTTP {r.status_code}")
                return []
            return r.json().get("data", {}).get("children", [])
    except Exception as e:
        print(f"[reddit] search error ({query}): {e}")
        return []

_REDGIFS_ID_RE = re.compile(r"redgifs\.com/(?:watch|ifr)/([a-zA-Z0-9]+)", re.I)

async def _reddit_resolve_external_video(url: str) -> str:
    """Résout une URL redgifs postée sur reddit vers son mp4 direct (réutilise le token redgifs)."""
    m = _REDGIFS_ID_RE.search(url)
    if not m:
        return None
    token = await _redgifs_token()
    if not token:
        return None
    try:
        async with httpx.AsyncClient(timeout=15, headers={"Authorization": f"Bearer {token}", "User-Agent": _REDDIT_UA}) as client:
            r = await client.get(f"https://api.redgifs.com/v2/gifs/{m.group(1)}")
            if r.status_code != 200:
                return None
            urls = (r.json().get("gif") or {}).get("urls") or {}
            return urls.get("sd") or urls.get("hd")
    except Exception:
        return None

_VIDEO_EXTS = (".mp4", ".webm", ".mov")

def _reddit_extract_post(post: dict):
    """Return dict avec id, media (liste de {url,type}), title, score, permalink, over_18, subreddit.
    Accepte image(s), galerie, vidéo Reddit native, et vidéo externe (redgifs) — pas de
    restriction au format (règle Rayane 2026-07-05 : ne plus se limiter aux images)."""
    d = post.get("data", {}) or {}
    media = []
    direct = d.get("url") or ""
    direct_low = direct.lower().split("?")[0]
    if d.get("is_gallery") and d.get("media_metadata"):
        for g in d.get("gallery_data", {}).get("items", []):
            mid  = g.get("media_id")
            meta = (d["media_metadata"] or {}).get(mid) or {}
            if meta.get("status") != "valid":
                continue
            u = (meta.get("s") or {}).get("u") or (meta.get("s") or {}).get("gif") or ""
            if u:
                media.append({"url": _html.unescape(u), "type": "photo"})
    elif d.get("is_video") and (d.get("media") or {}).get("reddit_video", {}).get("fallback_url"):
        media.append({"url": d["media"]["reddit_video"]["fallback_url"], "type": "video"})
    elif d.get("post_hint") == "image" or direct_low.endswith(_IMG_EXTS):
        media.append({"url": direct, "type": "photo"})
    elif direct_low.endswith(".gifv"):
        media.append({"url": direct[:-5] + ".mp4", "type": "video"})
    elif direct_low.endswith(_VIDEO_EXTS):
        media.append({"url": direct, "type": "video"})
    elif "redgifs.com" in direct_low:
        media.append({"url": direct, "type": "external_video"})
    return {
        "id": d.get("id"),
        "media": media,
        "title": d.get("title", "") or "",
        "score": d.get("score", 0) or 0,
        "permalink": f"https://reddit.com{d.get('permalink','')}",
        "over_18": bool(d.get("over_18")),
        "subreddit": d.get("subreddit", "") or "",
    }

_TIME_RANGE_FR = {"day": "aujourd'hui", "week": "la semaine", "month": "ce mois", "year": "cette année", "all": "tout temps"}
_TG_VIDEO_MAX  = 48_000_000  # même plafond que redgifs (marge sous les 50MB durs de Telegram)

# Chaque tier reddit a son propre pool de subreddits + mapping thème→sub dédié,
# pour ne pas mélanger les deux univers (personnages/rule34 vs JAV/gif).
_REDDIT_POOL_ENV      = {"photo": "REWARD_SUBREDDITS", "gif": "REDDIT_GIF_SUBREDDITS"}
_REDDIT_THEME_MAP_ENV = {"photo": "REDDIT_THEME_MAP", "gif": "REDDIT_GIF_THEME_MAP"}

def _parse_kv_env(name: str) -> dict:
    raw = os.getenv(name, "")
    out = {}
    for pair in raw.replace(";", ",").split(","):
        pair = pair.strip()
        if ":" not in pair:
            continue
        k, v = pair.split(":", 1)
        if k.strip() and v.strip():
            out[k.strip().lower()] = v.strip()
    return out

def _reddit_theme_map(tier: str = "photo") -> dict:
    """Mapping explicite thème → subreddit dédié (ex REDDIT_THEME_MAP="feet:rule34feet,rape:RapeR34,…").
    Évite la recherche floue par mot-clé (testée : 'one_piece' matchait un post Star
    Wars sans rapport dans r/disneyporn — les mots-clés courts/génériques donnent
    des faux positifs sur la recherche Reddit). Prioritaire sur _reddit_search_top."""
    return _parse_kv_env(_REDDIT_THEME_MAP_ENV.get(tier, "REDDIT_THEME_MAP"))

def _reddit_query_map() -> dict:
    """Mapping optionnel thème → texte de recherche réel (REDDIT_QUERY_MAP="saimin:hypnotized").
    Utile quand le libellé du bouton QCM (mot japonais/romaji, ex 'saimin') ne
    matche rien tel quel sur Reddit (posts en anglais) : le bouton reste 'saimin'
    mais la recherche envoyée à Reddit utilise le mot anglais équivalent."""
    return _parse_kv_env("REDDIT_QUERY_MAP")

_REDDIT_SEARCH_THEMES_ENV = {"photo": "REDDIT_SEARCH_THEMES", "gif": "REDDIT_GIF_SEARCH_THEMES"}

def _reddit_search_themes(tier: str = "photo") -> set:
    """Liste EXPLICITE des thèmes qui doivent chercher un mot-clé dans leur sub mappé
    (au lieu d'un top brut), même si ce sub sert aussi un thème resté en top brut.
    Remplace l'ancienne détection automatique 'sub partagé si >1 thème pointe
    dessus' : testée avec jav+saimin tous deux sur r/JAV, cette détection forçait
    À TORT 'jav' en recherche aussi (chercher 'jav' dans r/JAV remonte des threads
    de discussion en tête, pas le contenu vidéo qualifié du top brut). Liste explicite :
    jav reste en top brut, seul 'saimin' est listé ici → lui seul cherche."""
    raw = os.getenv(_REDDIT_SEARCH_THEMES_ENV.get(tier, "REDDIT_SEARCH_THEMES"), "")
    return {t.strip().lower() for t in raw.replace(";", ",").split(",") if t.strip()}

_REDDIT_QUERY_FALLBACKS_ENV = {"photo": "REDDIT_QUERY_FALLBACKS", "gif": "REDDIT_GIF_QUERY_FALLBACKS"}

def _reddit_query_fallbacks(tier: str = "photo") -> dict:
    """Mapping thème → liste de mots-clés de secours, essayés DANS L'ORDRE si le
    mot-clé principal est épuisé (ex REDDIT_GIF_QUERY_FALLBACKS=
    'hypnotized:brainwashed|mind control|mesmerized|mind break|hypnosis|hypno').
    Si TOUTES les variantes sont aussi épuisées : dernier recours = top brut
    aléatoire du sub mappé (doublons permis), avec mention explicite dans la
    légende. Cascade OPT-IN : seuls les thèmes listés ici en bénéficient (règle
    Rayane 2026-07-05 — pas de comportement changé pour les autres thèmes)."""
    raw = os.getenv(_REDDIT_QUERY_FALLBACKS_ENV.get(tier, "REDDIT_QUERY_FALLBACKS"), "")
    out = {}
    for pair in raw.replace(";", ",").split(","):
        pair = pair.strip()
        if ":" not in pair:
            continue
        k, v = pair.split(":", 1)
        if k.strip() and v.strip():
            out[k.strip().lower()] = [q.strip() for q in v.split("|") if q.strip()]
    return out

def _reddit_build_candidates(posts: list, p: dict, allow_nsfw: bool, image_only_subs: set, ignore_seen: bool = False):
    """Filtre une liste brute de posts Reddit en candidats envoyables (média
    exploitable, nsfw filtré, pas déjà vu sauf ignore_seen=True pour le dernier
    recours). Retourne (candidates, any_valid) — any_valid distingue "pool vide"
    (du contenu existe mais déjà tout envoyé) de "rien trouvé" (thème/sub sec)."""
    seen = set() if ignore_seen else set(p.get("recent_reddit_post_ids", []))
    candidates, any_valid = [], False
    for post in posts:
        info = _reddit_extract_post(post)
        if info["subreddit"].lower() in image_only_subs:
            info["media"] = [m for m in info["media"] if m["type"] == "photo"]
        if not info["media"]:
            continue
        if info["over_18"] and not allow_nsfw:
            continue
        any_valid = True
        if info["id"] in seen:
            continue
        candidates.append(info)
    return candidates, any_valid

async def _reddit_send_candidates(bot, chat_id: int, p: dict, candidates: list, theme_label: str, prefer_video: bool, extra_prefix: str = None) -> bool:
    """Envoie depuis une liste de candidats déjà filtrée (jusqu'à 5 essais avant
    d'abandonner). extra_prefix : texte ajouté en tête de légende (mention
    "pool vide, contenu de secours" quand la cascade de fallback est utilisée)."""
    random.shuffle(candidates)
    if prefer_video:
        candidates.sort(key=lambda info: 0 if info["media"][0]["type"] != "photo" else 1)

    for attempt, pick in enumerate(candidates[:5], 1):
        title_short = pick["title"][:120] + ("…" if len(pick["title"]) > 120 else "")
        caption = f"🎁 r/{pick['subreddit']} — {theme_label}\n{title_short}\n⬆️ {pick['score']} upvotes"
        if extra_prefix:
            caption = f"{extra_prefix}\n\n{caption}"
        media = pick["media"]
        try:
            if len(media) > 1 and all(m["type"] == "photo" for m in media):
                items = [InputMediaPhoto(media=m["url"]) for m in media[:10]]
                items[0] = InputMediaPhoto(media=media[0]["url"], caption=caption)
                await bot.send_media_group(chat_id=chat_id, media=items)
            else:
                m = media[0]
                if m["type"] == "photo":
                    await bot.send_photo(chat_id=chat_id, photo=m["url"], caption=caption)
                else:
                    video_url = m["url"]
                    if m["type"] == "external_video":
                        video_url = await _reddit_resolve_external_video(video_url)
                        if not video_url:
                            raise ValueError("vidéo externe non résolue")
                    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": _REDDIT_UA}) as client:
                        r = await client.get(video_url)
                        if r.status_code != 200:
                            raise ValueError(f"HTTP {r.status_code}")
                        data = r.content
                        if len(data) > _TG_VIDEO_MAX:
                            raise ValueError(f"trop gros ({len(data)//1024} KB)")
                    buf = io.BytesIO(data)
                    buf.name = f"reddit_{pick['id']}.mp4"
                    await bot.send_animation(chat_id=chat_id, animation=buf, caption=caption)
        except Exception as e:
            print(f"[reddit] try {attempt}/5 post {pick['id']} send error: {e}")
            continue

        recent = p.setdefault("recent_reddit_post_ids", [])
        recent.append(pick["id"])
        p["recent_reddit_post_ids"] = recent[-100:]
        return True
    return False

async def _send_reddit_reward(bot, chat_id: int, p: dict, theme: str = None, tier: str = "photo", prefer_video: bool = False) -> bool:
    """theme = mot-clé façon rule34 (feet, jasmine, mulan… pour tier=photo ; jav,
    asian, blowjob, rought, hypnotized pour tier=gif). Si le mapping thème→sub du
    tier associe ce thème à un subreddit précis :
    - thème PAS listé dans _reddit_search_themes(tier) : top brut du sub — déjà
      100% qualifié, chercher un mot-clé réduirait le pool pour rien.
    - thème LISTÉ (ex: mulan/jasmine/disney sur disneyporn, hypnotized sur JAV) :
      recherche du mot-clé (ou son équivalent via _reddit_query_map) DANS ce sub.
      Si _reddit_query_fallbacks(tier) liste des synonymes pour ce thème (ex
      hypnotized→brainwashed|mind control|…) et que le mot-clé principal est
      épuisé, essaie ces synonymes dans l'ordre ; si TOUS épuisés aussi, dernier
      recours = top brut aléatoire du sub mappé (doublons permis) avec mention
      explicite "pool vide" dans la légende.
    Si le thème n'est mappé à rien : recherche par mot-clé dans tout le pool du
    tier (best-effort). Sans theme (surprise) : top aléatoire d'1 sub du pool.
    prefer_video=True (tier gif) : priorise les candidats vidéo/gif sur les
    images, sans les exclure."""
    pool_raw = os.getenv(_REDDIT_POOL_ENV.get(tier, "REWARD_SUBREDDITS")) or ""
    pool = [s.strip().lstrip("r/") for s in pool_raw.replace(",", " ").split() if s.strip()]
    if not pool:
        return False
    allow_nsfw = os.getenv("REWARD_NSFW", "0") == "1"
    time_range = os.getenv("REWARD_TIME_RANGE", "year")
    image_only_subs = {s.strip().lower() for s in os.getenv("REDDIT_IMAGE_ONLY_SUBS", "").replace(";", ",").split(",") if s.strip()}
    fallback_notice = None

    async def _fetch(fetch_coro, ignore_seen=False):
        posts = await fetch_coro()
        if not posts:
            return [], False
        return _reddit_build_candidates(posts, p, allow_nsfw, image_only_subs, ignore_seen=ignore_seen)

    if theme:
        theme_key = theme.strip().lower()
        theme_map = _reddit_theme_map(tier)
        mapped_sub = theme_map.get(theme_key)
        if mapped_sub:
            if theme_key in _reddit_search_themes(tier):
                primary_query = _reddit_query_map().get(theme_key, theme.strip())
                fallback_queries = _reddit_query_fallbacks(tier).get(theme_key, [])
                candidates, any_valid = [], False
                for q in [primary_query] + fallback_queries:
                    candidates, v = await _fetch(lambda q=q: _reddit_search_top([mapped_sub], q, time_range=time_range, limit=25))
                    any_valid = any_valid or v
                    if candidates:
                        break
                if not candidates and fallback_queries:
                    # Toutes les variantes épuisées → dernier recours : top brut
                    # du sub mappé, doublons permis, mention explicite (règle Rayane).
                    candidates, v = await _fetch(lambda: _reddit_fetch_top(mapped_sub, time_range=time_range, limit=25), ignore_seen=True)
                    any_valid = any_valid or v
                    if candidates:
                        fallback_notice = f"🈳 Pool vide pour « {theme.strip()} » (et ses variantes) — contenu aléatoire de r/{mapped_sub} :"
            else:
                candidates, any_valid = await _fetch(lambda: _reddit_fetch_top(mapped_sub, time_range=time_range, limit=25))
                if not candidates:
                    # Top brut épuisé → recherche de secours OPT-IN (ex slime→"tensei
                    # shitara") sur r/rule34, en "tout temps" (t=all — la fenêtre
                    # "année" par défaut ne remonte rien pour ces requêtes de niche,
                    # testé 2026-07-12). Rien ne change pour les thèmes sans fallback
                    # configuré (règle Rayane : explicite/opt-in par thème).
                    fallback_queries = _reddit_query_fallbacks(tier).get(theme_key, [])
                    for q in fallback_queries:
                        candidates, v = await _fetch(lambda q=q: _reddit_search_top(["rule34"], q, time_range="all", limit=25))
                        any_valid = any_valid or v
                        if candidates:
                            fallback_notice = f"🈳 Pool vide pour « {theme.strip()} » — recherche « {q} » sur r/rule34 :"
                            break
        else:
            query = _reddit_query_map().get(theme_key, theme.strip())
            candidates, any_valid = await _fetch(lambda: _reddit_search_top(pool, query, time_range=time_range, limit=25))
    else:
        candidates, any_valid = await _fetch(lambda: _reddit_fetch_top(random.choice(pool), time_range=time_range, limit=25))

    if not candidates:
        if any_valid:
            # Contenu valide existant mais déjà tout envoyé récemment → pool
            # épuisé pour ce thème. On le dit clairement plutôt que de repiocher
            # un doublon en silence (demande explicite Rayane 2026-07-05).
            p["_reward_fail_reason"] = "pool_vide"
        return False

    return await _reddit_send_candidates(bot, chat_id, p, candidates, theme or "random", prefer_video, extra_prefix=fallback_notice)

_redgifs_token_cache = {"token": None, "expires_at": 0.0}

async def _redgifs_token() -> str:
    """Récupère un token temporaire RedGifs (gratuit, sans signup, valide ~1h)."""
    import time as _t
    now = _t.time()
    if _redgifs_token_cache["token"] and now < _redgifs_token_cache["expires_at"] - 60:
        return _redgifs_token_cache["token"]
    try:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": _REDDIT_UA}) as client:
            r = await client.get("https://api.redgifs.com/v2/auth/temporary")
            if r.status_code != 200:
                print(f"[redgifs] auth HTTP {r.status_code}: {r.text[:150]}")
                return None
            tok = r.json().get("token")
            if tok:
                _redgifs_token_cache["token"] = tok
                _redgifs_token_cache["expires_at"] = now + 3000  # 50min de marge
            return tok
    except Exception as e:
        print(f"[redgifs] auth error: {e}")
        return None

async def _eporner_fetch_top(query: str, limit: int = 50, page: int = None) -> list:
    """Recherche eporner.com — pas de clé API requise. Page random 1-3 par défaut,
    avec retry page=1 si la page random retourne 0 (queries rares)."""
    from urllib.parse import urlencode
    if page is None:
        page = random.randint(1, 3)
    params = {
        "query": query,
        "per_page": str(limit),
        "page": str(page),
        "thumbsize": "big",
        "order": "top-monthly",
        "format": "json",
        "lq": "0",
    }
    url = "https://www.eporner.com/api/v2/video/search/?" + urlencode(params)
    try:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": _REDDIT_UA}) as client:
            r = await client.get(url)
            if r.status_code != 200:
                print(f"[eporner] '{query}' HTTP {r.status_code}")
                return []
            data = r.json()
            vids = data.get("videos", []) or []
            # Si page > 1 et résultat vide, retry page 1 (query rare)
            if not vids and page > 1:
                print(f"[eporner] '{query}' page {page} vide, retry page 1")
                return await _eporner_fetch_top(query, limit=limit, page=1)
            return vids
    except Exception as e:
        print(f"[eporner] fetch error ({query}): {e}")
        return []

async def _eporner_extract_mp4(page_url: str) -> str:
    """Scrape la page video eporner pour récupérer l'URL MP4 directe.
    Returns None si extraction échoue (HTML changé, géoblocage, etc.)."""
    if not page_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.eporner.com/"}) as client:
            r = await client.get(page_url)
            if r.status_code != 200:
                return None
            html = r.text
            # Patterns connus pour MP4 dans les pages eporner :
            # 1) sources HTML5 <source src="...mp4"...>
            # 2) JS config "videoUrl": "...mp4..." ou "src":"..."
            # 3) hash-based URLs : https://www.eporner.com/dl/<hash>/...mp4
            import re as _re
            patterns = [
                r'src="(https://[^"]+\.mp4[^"]*)"',
                r"['\"](https?://[^'\"]+\.mp4[^'\"]*)['\"]",
                r'hash:\s*["\']([0-9a-f]+)["\']',
            ]
            for pat in patterns:
                for m in _re.finditer(pat, html):
                    cand = m.group(1)
                    if cand.startswith("http") and ".mp4" in cand:
                        return cand
            return None
    except Exception as e:
        print(f"[eporner] mp4 extract error: {e}")
        return None


async def _send_eporner_reward(bot, chat_id: int, p: dict, theme: str = None) -> bool:
    if theme:
        query = theme.strip()
    else:
        queries_raw = os.getenv("EPORNER_QUERIES", "").strip()
        if not queries_raw:
            print("[eporner] EPORNER_QUERIES vide ou absent")
            return False
        queries = [q.strip() for q in queries_raw.replace(";", ",").split(",") if q.strip()]
        if not queries:
            return False
        query = random.choice(queries)
    print(f"[eporner] query choisi: '{query}'")
    videos = await _eporner_fetch_top(query, limit=50)
    print(f"[eporner] fetched {len(videos)} vidéos")
    if not videos:
        return False

    seen      = set(p.get("recent_eporner_ids", []))
    blacklist = set(p.get("eporner_blacklist", []))
    candidates = [
        v for v in videos
        if v.get("id") and str(v.get("id")) not in seen and str(v.get("id")) not in blacklist
    ]
    if candidates:
        random.shuffle(candidates)
    else:
        # Pool déjà vu → recycle le PLUS ANCIEN d'abord (jamais 2x le récent).
        _order = {vid: i for i, vid in enumerate(p.get("recent_eporner_ids", []))}
        candidates = [v for v in videos if str(v.get("id")) not in blacklist] or list(videos)
        candidates.sort(key=lambda v: _order.get(str(v.get("id")), -1))

    def _blacklist(vid_id: str):
        bl = p.setdefault("eporner_blacklist", [])
        if vid_id not in bl:
            bl.append(vid_id)
        p["eporner_blacklist"] = bl[-500:]

    for attempt, v in enumerate(candidates[:5], 1):
        vid = str(v.get("id"))
        thumb_url = (v.get("default_thumb") or {}).get("src") or ""
        if not thumb_url:
            # fallback : prendre la 1ère thumb du tableau thumbs
            thumbs = v.get("thumbs") or []
            if thumbs and isinstance(thumbs, list):
                thumb_url = thumbs[0].get("src", "") if isinstance(thumbs[0], dict) else ""
        if not thumb_url:
            _blacklist(vid)
            continue

        title = (v.get("title") or "")[:200]
        page_url = v.get("url") or ""
        views = v.get("views") or 0
        rate = v.get("rate") or "0"
        length = v.get("length_min") or ""
        caption_parts = [f"🎁 eporner — top mois '{query}'", f"📺 {title}"]
        if length:
            caption_parts.append(f"⏱ {length} · 👁 {views:,} · ⭐ {rate}%")
        else:
            caption_parts.append(f"👁 {views:,} · ⭐ {rate}%")
        if page_url:
            caption_parts.append(page_url)
        caption = "\n".join(caption_parts)

        try:
            async with httpx.AsyncClient(timeout=20, headers={"User-Agent": _REDDIT_UA}) as client:
                r = await client.get(thumb_url)
                if r.status_code != 200:
                    print(f"[eporner] try {attempt}/5 vid {vid} thumb HTTP {r.status_code}")
                    _blacklist(vid)
                    continue
                data = r.content
                if len(data) > 9_500_000:
                    _blacklist(vid)
                    continue
        except Exception as e:
            print(f"[eporner] try {attempt}/5 vid {vid} dl error: {e}")
            _blacklist(vid)
            continue

        try:
            log_event("OUT", f"[MEDIA eporner/{vid}] {caption}")
            await bot.send_photo(chat_id=chat_id, photo=io.BytesIO(data), caption=caption)
            recent = [x for x in p.get("recent_eporner_ids", []) if x != vid]
            recent.append(vid)
            p["recent_eporner_ids"] = recent[-100:]
            print(f"[eporner] sent vid {vid} ({len(data)//1024} KB)")
            return True
        except Exception as e:
            print(f"[eporner] try {attempt}/5 vid {vid} send error: {e}")
            _blacklist(vid)
            continue
    return False

async def _send_pool_reward(bot, chat_id: int, p: dict) -> bool:
    pool   = p.get("reward_photos", [])
    recent = p.get("recent_reward_photos", [])
    if not pool:
        return False
    available = [x for x in pool if x not in recent] or pool
    choice = random.choice(available)
    try:
        await bot.send_photo(
            chat_id=chat_id,
            photo=choice,
            caption="🎁 Bravo ! Leçon + quiz du jour bouclés 🎌",
        )
        recent.append(choice)
        p["recent_reward_photos"] = recent[-10:]
        return True
    except Exception as e:
        print(f"Pool reward send error: {e}")
        return False

# Sources par FORMAT (règle Rayane) :
#   image + lien    → eporner
#   gif/mini-vidéo  → reddit_gif (pool dédié REDDIT_GIF_SUBREDDITS, ex-redgifs.com direct)
#   image (réel)    → reddit (pool REWARD_SUBREDDITS)
PHOTO_SOURCES = ("reddit",)       # tier "photo" : reddit uniquement, pas de fallback auto (règle Rayane)
GIF_SOURCES   = ("reddit_gif",)   # animés, priorise vidéo/gif (MP4 lus en GIF par Telegram)

# Bonus déclenché quand l'utilisateur répond en hiragana → QCM custom avec
# thèmes JAV ciblés, forcé sur eporner (vraies vidéos).
HIRAGANA_BONUS = {
    "tier": "photo",
    "reason": "bonus hiragana 🎴",
    "themes": [
        "jav schoolgirl",
        "jav humiliation",
        "jav uniform",
        "jav hypno",
    ],
    "force_source": "eporner",
}


# Chaque source a SON propre QCM (pas de mélange) :
#   eporner    → EPORNER_QUERIES (JAV : schoolgirl, hypno…)
#   reddit     → RULE34_TAGS     (feet, rape, one_piece, mulan, jasmine — nom de
#                var historique gardé tel quel, cherchés dans REWARD_SUBREDDITS)
#   reddit_gif → REDGIFS_TAGS    (jav, asian, blowjob, rought — nom de var
#                historique gardé tel quel, cherchés dans REDDIT_GIF_SUBREDDITS)
_SOURCE_ENV = {"eporner": "EPORNER_QUERIES", "reddit_gif": "REDGIFS_TAGS", "reddit": "RULE34_TAGS"}

def _themes_for_source(src: str) -> list:
    """Thèmes du QCM pour UNE source donnée (jamais fusionnés entre sources)."""
    raw = os.getenv(_SOURCE_ENV.get(src, ""), "")
    out, seen = [], set()
    for t in raw.replace(";", ",").split(","):
        t = t.strip()
        if t and t not in seen:
            out.append(t)
            seen.add(t)
    return out

def _resolve_reward_source(reward: dict, p: dict) -> str:
    """Source qui servira CE reward (lecture seule — n'altère pas l'état).
    Respecte force_source, sinon : photo→reddit, gif→alternance reddit_gif↔eporner."""
    if reward.get("force_source"):
        return reward["force_source"]
    if reward.get("tier") == "photo":
        return "reddit"
    last = p.get("last_gif_source")
    if last == "reddit_gif":
        return "eporner"
    if last == "eporner":
        return "reddit_gif"
    return "reddit_gif" if random.random() < 0.5 else "eporner"

def _reward_themes() -> list:
    """Compat (texte /aide) : union de tous les thèmes, tous sources confondues."""
    out, seen = [], set()
    for src in ("eporner", "reddit_gif", "reddit"):
        for t in _themes_for_source(src):
            if t not in seen:
                out.append(t); seen.add(t)
    return out


async def _send_tiered_reward(bot, chat_id: int, p: dict, tier: str, theme: str = None, force_source: str = None) -> bool:
    """Envoie 1 reward d'un tier donné. Si theme fourni, l'utilise comme tag/query.
    Si force_source fourni → uniquement cette source (ex: 'eporner' pour bonus JAV).
    Sinon ordre selon le tier — alternance reddit_gif/eporner pour le tier 'gif'."""
    if force_source:
        sources = [force_source]
    elif tier == "photo":
        sources = list(PHOTO_SOURCES)  # reddit uniquement
    elif tier == "gif":
        # ALTERNANCE 1 gif (reddit_gif) ↔ 1 image+lien (eporner), via last_gif_source
        last = p.get("last_gif_source")
        if last == "reddit_gif":
            sources = ["eporner", "reddit_gif"]   # au tour précédent c'était reddit_gif → eporner maintenant
        elif last == "eporner":
            sources = ["reddit_gif", "eporner"]   # au tour précédent c'était eporner → reddit_gif maintenant
        else:
            sources = ["reddit_gif", "eporner"] if random.random() < 0.5 else ["eporner", "reddit_gif"]
    else:
        sources = list(GIF_SOURCES)
    for src in sources:
        if src == "reddit":
            # src "reddit" == pool photo (REWARD_SUBREDDITS/REDDIT_THEME_MAP) quel que
            # soit le tier d'origine du trigger (ex: reward "gif" redirigé vers "Image"
            # via le QCM libre choix de type) — sinon le thème proposé (pool photo) est
            # cherché dans le mauvais pool/theme-map (gif) et échoue toujours.
            if await _send_reddit_reward(bot, chat_id, p, theme=theme, tier="photo"):
                return True
        elif src == "eporner":
            if await _send_eporner_reward(bot, chat_id, p, theme=theme):
                if tier == "gif":
                    p["last_gif_source"] = "eporner"
                return True
        elif src == "reddit_gif":
            if await _send_reddit_reward(bot, chat_id, p, theme=theme, tier="gif", prefer_video=True):
                if tier == "gif":
                    p["last_gif_source"] = "reddit_gif"
                return True
    # Fallback pool (n'a pas de thème)
    if tier == "photo":
        return await _send_pool_reward(bot, chat_id, p)
    return False


# Les 3 types de récompense choisissables librement (règle Rayane 2026-07-05) :
# à chaque reward SANS force_source imposé (tests et bonus forcent déjà leur
# source), on demande d'abord LE TYPE avant de proposer les thèmes de ce type.
REWARD_TYPE_CHOICES = [
    ("eporner", "🎬 Film (image + lien)"),
    ("reddit_gif", "🎞️ Gif / vidéo"),
    ("reddit", "📸 Image"),
]
SRC_LABEL = dict(REWARD_TYPE_CHOICES)

async def _show_reward_qcm(bot, chat_id: int, pending: list, p: dict):
    """QCM pour le PROCHAIN reward en queue. Un QCM par cadeau.
    Si le reward n'a pas de force_source (cas normal, hors tests/bonus) : demande
    D'ABORD le type (film/gif/image) via _show_type_qcm. Sinon, va direct au QCM
    de thème de la source imposée."""
    if not pending:
        return
    next_r = pending[0]
    if not next_r.get("force_source") and not next_r.get("themes"):
        await _show_type_qcm(bot, chat_id, pending)
        return
    await _show_theme_qcm(bot, chat_id, pending, p)

async def _show_type_qcm(bot, chat_id: int, pending: list):
    """Demande le TYPE de récompense (film/gif/image) — libre choix à chaque fois."""
    next_r = pending[0]
    remaining = len(pending) - 1
    header = f"🎁 Récompense !\nRaison : {next_r.get('reason','-')}"
    if remaining:
        header += f"\n(+ {remaining} autre(s) après celle-ci)"
    text = header + "\n\nChoisis le type :"
    rows = [[InlineKeyboardButton(label, callback_data=f"rwtype|{src}")] for src, label in REWARD_TYPE_CHOICES]
    try:
        await bot.send_message(chat_id=chat_id, text=text, reply_markup=InlineKeyboardMarkup(rows))
    except Exception as e:
        print(f"[reward type qcm] send error: {e}")

async def _show_theme_qcm(bot, chat_id: int, pending: list, p: dict):
    """QCM de thème pour le PROCHAIN reward en queue (force_source déjà connu).
    Les thèmes proposés sont CEUX DE LA SOURCE qui servira ce reward (eporner JAV
    vs reddit/reddit_gif), jamais mélangés. Les themes custom (bonus) priment."""
    if not pending:
        return
    next_r = pending[0]
    src = _resolve_reward_source(next_r, p)
    themes = next_r.get("themes") or _themes_for_source(src)
    if not themes:
        return  # rien à proposer

    remaining = len(pending) - 1
    header = f"🎁 Récompense {SRC_LABEL.get(src, src)}\nRaison : {next_r.get('reason','-')}"
    if remaining:
        header += f"\n(+ {remaining} autre(s) après celle-ci)"
    text = header + "\n\nChoisis ton thème :"

    rows, row = [], []
    for theme in themes:
        row.append(InlineKeyboardButton(theme, callback_data=f"rw|{theme}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton("🎲 Surprise", callback_data="rw|RANDOM")])

    try:
        await bot.send_message(chat_id=chat_id, text=text, reply_markup=InlineKeyboardMarkup(rows))
    except Exception as e:
        print(f"[reward qcm] send error: {e}")


async def on_reward_type_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback : choix du TYPE (film/gif/image) → fixe force_source puis affiche le QCM de thème."""
    q = update.callback_query
    if not q:
        return
    try:
        await q.answer()
    except Exception:
        pass
    if not q.data or not q.data.startswith("rwtype|"):
        return
    chosen_source = q.data.split("|", 1)[1]
    chat_id = q.message.chat_id

    async with _REWARD_LOCK:
        p = load_progress()
        pending = p.get("pending_rewards", [])
        if not pending:
            try:
                await q.edit_message_text("🤷 Plus rien en attente.")
            except Exception:
                pass
            return
        pending[0]["force_source"] = chosen_source
        save_progress(p)
        try:
            await q.edit_message_text(f"Type choisi : {SRC_LABEL.get(chosen_source, chosen_source)}")
        except Exception:
            pass
        await _show_theme_qcm(context.bot, chat_id, pending, p)


async def on_reward_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback : choix de thème → 1 reward envoyé. Si d'autres en queue → QCM suivante."""
    q = update.callback_query
    if not q:
        return
    try:
        await q.answer()
    except Exception:
        pass
    if not q.data or not q.data.startswith("rw|"):
        return
    theme_choice = q.data.split("|", 1)[1]
    chat_id = q.message.chat_id

    async with _REWARD_LOCK:
        p = load_progress()
        pending = p.get("pending_rewards", [])
        if not pending:
            try:
                await q.edit_message_text("🤷 Plus rien en attente.")
            except Exception:
                pass
            return

        # Pop le 1er reward (celui pour lequel l'user vient de cliquer)
        r = pending.pop(0)
        p["pending_rewards"] = pending

        # Source de CE reward + thèmes de cette source uniquement (pas de mélange)
        src = _resolve_reward_source(r, p)
        reward_themes = r.get("themes") or _themes_for_source(src)
        chosen = (
            random.choice(reward_themes) if theme_choice == "RANDOM" and reward_themes
            else None if theme_choice == "RANDOM"
            else theme_choice
        )

        save_progress(p)

        try:
            await q.edit_message_text(f"🎁 Envoi en « {chosen or 'random'} »…")
        except Exception:
            pass

        # Envoi STRICTEMENT sur la source du QCM (force_source) → aucun mélange
        ok = await _send_tiered_reward(
            context.bot, chat_id, p,
            r["tier"],
            theme=chosen,
            force_source=src,
        )
        if ok and not r.get("force", False):
            p["rewards_today"] = p.get("rewards_today", 0) + 1
        if ok:
            p["last_reward_date"] = str(date.today())
        save_progress(p)

        if not ok:
            fail_reason = p.pop("_reward_fail_reason", None)
            save_progress(p)
            try:
                if fail_reason == "pool_vide":
                    text = (
                        f"🈳 Pool vide pour « {chosen or 'random'} ».\n"
                        f"Source : {r.get('force_source') or r['tier']} — "
                        "tout le contenu récent a déjà été envoyé. Réessaie un autre thème."
                    )
                else:
                    text = (
                        f"❌ Aucun résultat pour « {chosen or 'random'} » sur ce reward.\n"
                        f"Source : {r.get('force_source') or r['tier']} — "
                        "tag peut-être trop rare. Réessaie un autre thème."
                    )
                await context.bot.send_message(chat_id=chat_id, text=text)
                log_event("ERR", f"reward send failed: theme={chosen} tier={r['tier']} src={r.get('force_source')} reason={fail_reason or 'unknown'}")
            except Exception:
                pass

        # S'il reste des rewards en queue → afficher la prochaine QCM
        if pending:
            await _show_reward_qcm(context.bot, chat_id, pending, p)


async def queue_rewards(bot, chat_id: int, triggers: list, force: bool = False) -> int:
    """Empile des récompenses dans la queue et propose une QCM (ou envoie direct si pas de thèmes).
    triggers : list of (tier, reason) tuples — ex: [('photo','leçon+quiz'), ('gif','perfect')]
    Returns: nombre de rewards effectivement envoyés (ou queueés)."""
    async with _REWARD_LOCK:
        p = load_progress()
        today = str(date.today())
        if p.get("last_reward_date") != today:
            p["rewards_today"] = 0
            p["pending_rewards"] = []
        if not force and not p.get("today_lesson_done"):
            return 0

        for t in triggers:
            if isinstance(t, tuple):
                tier, reason = t
                entry = {"tier": tier, "reason": reason, "force": force}
            elif isinstance(t, dict):
                entry = dict(t)
                entry.setdefault("force", force)
            else:
                continue
            p.setdefault("pending_rewards", []).append(entry)

        pending = p["pending_rewards"]

        # QCM si : thèmes custom (bonus), ou source imposée avec des thèmes, ou
        # AUCUNE source imposée (cas normal → QCM de type film/gif/image d'abord).
        if pending:
            next_r = pending[0]
            if next_r.get("themes"):
                has_qcm = True
            elif next_r.get("force_source"):
                has_qcm = bool(_themes_for_source(next_r["force_source"]))
            else:
                has_qcm = True  # pas de source imposée → QCM de type toujours affiché
        else:
            has_qcm = False
        if has_qcm:
            save_progress(p)
            await _show_reward_qcm(bot, chat_id, pending, p)
            return len(triggers)

        # Pas de thèmes globaux : on traite chaque reward. Si reward a ses
        # propres themes (bonus hiragana), on affiche le QCM perso ; sinon direct random.
        sent = 0
        remaining = []
        for r in pending:
            if r.get("themes"):
                # Reward avec thèmes custom → on garde en queue pour QCM
                remaining.append(r)
                continue
            ok = await _send_tiered_reward(
                bot, chat_id, p, r["tier"],
                theme=None,
                force_source=r.get("force_source"),
            )
            if ok:
                sent += 1
                if not r.get("force", False):
                    p["rewards_today"] = p.get("rewards_today", 0) + 1
        p["pending_rewards"] = remaining
        if sent:
            p["last_reward_date"] = today
        save_progress(p)
        # Si des rewards custom-theme restent, on affiche un QCM pour le 1er
        if remaining:
            await _show_reward_qcm(bot, chat_id, remaining, p)
        return sent


# ── Command handlers ─────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Bot privé : on ne révèle rien à quelqu'un qui n'est pas autorisé
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        await update.message.reply_text("Ce bot n'est pas public.")
        return
    await safe_send(update.message,
        "🎌 Sensei — Japonais\n\n"
        "/japonais — leçon du jour + quiz d'hier\n"
        "/quiz — quiz rapide\n"
        "/mot <terme> — chercher un mot\n"
        "/rang — ton rang et stats\n"
        "/aide — toutes les commandes\n\n"
        "🎁 Termine leçon + quiz → photo surprise"
    )

async def cmd_japonais(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p     = load_progress()
    vocab = load_vocab()
    chat_id = update.effective_chat.id

    streak_ok = update_streak(p)
    if not streak_ok:
        await safe_send(update.message, "💔 Streak perdu… mais on repart ! 🔥 1 jour")

    # Si une leçon est déjà active aujourd'hui, on la "rotate" : ses mots
    # deviennent la nouvelle prev pour le quiz qui va suivre (= tu vas être
    # quizzé sur ce que tu viens d'apprendre quelques minutes plus tôt).
    same_day_repeat = (
        p.get("today_words")
        and p.get("last_lesson_date") == str(date.today())
        and p.get("today_lesson_done")
    )
    if same_day_repeat:
        p["prev_lesson_words"] = p["today_words"][:]

    # On génère TOUJOURS une nouvelle leçon — multi-leçons par jour OK
    p["today_words"] = []
    today_words = select_words(p, vocab, 5)
    p["today_words"] = [w["romaji"] for w in today_words]
    mark_seen(p, today_words)

    p["weekly_stats"].setdefault("words_learned", 0)
    p["weekly_stats"]["words_learned"] += len([
        w for w in today_words
        if p["words"].get(w["romaji"], {}).get("total_correct", 0) == 0
    ])

    # Annule tout quiz en cours avant de proposer la nouvelle leçon
    if chat_id in quiz_sessions:
        quiz_sessions.pop(chat_id, None)

    intro = stats_line(p)
    if same_day_repeat:
        intro += "\n\n🔁 Nouvelle session — la leçon précédente devient ton quiz."
    await safe_send(update.message, intro)
    try:
        await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    except Exception:
        pass

    grammar_today = _pick_grammar(p)
    lesson = generate_lesson(today_words, p, p.get("last_quiz_results"), grammar=grammar_today)
    await safe_send(update.message, lesson)

    p["today_lesson_done"] = True

    # Quiz combiné : 5 nouveaux + 5 précédents = 10 mots toujours
    # Si overlap (mots déjà vus dans la nouvelle leçon), on pad avec d'autres
    # mots du pool learning/mastered pour garder 10.
    new_romaji = {w["romaji"] for w in today_words}
    prev_romaji = set(p.get("prev_lesson_words", [])) - new_romaji
    prev_words = [v for v in vocab if v["romaji"] in prev_romaji]

    quiz_words = list(today_words) + prev_words

    if len(quiz_words) < 10:
        already = {w["romaji"] for w in quiz_words}
        learning_extras = [
            v for v in vocab
            if v["romaji"] in p.get("words", {})
            and p["words"][v["romaji"]].get("status") in ("learning", "mastered")
            and v["romaji"] not in already
        ]
        random.shuffle(learning_extras)
        quiz_words.extend(learning_extras[:10 - len(quiz_words)])

    random.shuffle(quiz_words)
    quiz_words = quiz_words[:10]

    # +1 question grammaire sur le point de la leçon (banque curée, Groq en secours)
    grammar_q = _generate_grammar_question(grammar_today, p)
    if grammar_q:
        quiz_words.append({"type": "grammar", **grammar_q})

    await asyncio.sleep(1)
    grammar_suffix = " + 1 grammaire 📚" if grammar_q else ""
    if prev_words:
        label = (
            f"📝 Quiz mixte — {len(quiz_words)} questions "
            f"({len(today_words)} nouveaux + {len(prev_words)} précédents{grammar_suffix})"
        )
    else:
        label = f"📝 Quiz — {len(quiz_words)} questions{grammar_suffix}"
    await safe_send(update.message, label)
    await asyncio.sleep(0.5)
    session = quiz_start(chat_id, quiz_words)
    # On rotate prev → today pour la prochaine itération
    p["prev_lesson_words"] = p["today_words"][:]
    await safe_send(update.message, quiz_question_text(session))

    save_progress(p)

async def cmd_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    p     = load_progress()
    vocab = load_vocab()

    learning = [v for v in vocab if v["romaji"] in p.get("words", {}) and p["words"][v["romaji"]].get("status") == "learning"]
    if not learning:
        await safe_send(update.message, "Fais d'abord /japonais pour avoir des mots à réviser !")
        return

    words = random.sample(learning, min(10, len(learning)))
    session = quiz_start(update.effective_chat.id, words)
    await safe_send(update.message, f"🎯 Quiz — {len(words)} mots\nC'est parti !")
    await asyncio.sleep(0.4)
    await safe_send(update.message, quiz_question_text(session))
    save_progress(p)

async def cmd_revision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Session pure pratique : N mots random tirés de tout ton corpus (learning + mastered)."""
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    n = 20
    if context.args:
        try:
            n = max(5, min(50, int(context.args[0])))
        except (ValueError, IndexError):
            pass

    p     = load_progress()
    vocab = load_vocab()
    seen_words = p.get("words", {})

    # On inclut learning ET mastered → vraie révision longue durée
    pool = [
        v for v in vocab
        if v["romaji"] in seen_words
        and seen_words[v["romaji"]].get("status") in ("learning", "mastered")
    ]
    if not pool:
        await safe_send(update.message, "Tu n'as encore aucun mot dans ton corpus. Fais /japonais d'abord !")
        return

    words = random.sample(pool, min(n, len(pool)))
    chat_id = update.effective_chat.id
    # Tue tout quiz en cours
    if chat_id in quiz_sessions:
        quiz_sessions.pop(chat_id, None)
    session = quiz_start(chat_id, words, mode="revision")
    await safe_send(update.message,
        f"📚 Révision — {len(words)} mots\n"
        "Random parmi tes mots learning + mastered.\n"
        "Astuce : tape ? pour un indice si tu bloques. Termine pour gagner un GIF/vidéo 🎬"
    )
    await asyncio.sleep(0.4)
    await safe_send(update.message, quiz_question_text(session))
    save_progress(p)


async def cmd_correct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Corrige une entrée du vocab.
    Syntaxes :
      /correct <romaji> : <nouvelle_trad>
        → met à jour la traduction
      /correct <ancien_romaji> > <nouveau_romaji> : <nouvelle_trad>
        → remplace le romaji ET la traduction
      /correct supprime <romaji>
        → supprime l'entrée
    """
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    args = " ".join(context.args).strip() if context.args else ""
    if not args:
        await safe_send(update.message,
            "Syntaxes :\n"
            "  /correct <romaji> : <nouvelle_trad>\n"
            "  /correct <ancien_romaji> > <nouveau_romaji> : <nouvelle_trad>\n"
            "  /correct supprime <romaji>"
        )
        return

    vocab = load_vocab()

    # Mode suppression
    if args.lower().startswith("supprime "):
        target = args[len("supprime "):].strip().lower()
        removed_entries = [v for v in vocab if v["romaji"].lower() == target]
        if not removed_entries:
            await safe_send(update.message, f"❌ Aucun mot '{target}' trouvé dans le vocab.")
            return
        new_vocab = [v for v in vocab if v["romaji"].lower() != target]
        with open(VOCAB_FILE, "w", encoding="utf-8") as f:
            json.dump(new_vocab, f, ensure_ascii=False, indent=2)

        # Nettoie aussi les stats SRS et la priority_queue — sinon orphelins
        # qui gonflent 🟡/🔴 pour toujours (bug vécu avec "importation").
        p = load_progress()
        words_data = p.setdefault("words", {})
        for entry in removed_entries:
            words_data.pop(entry["romaji"], None)
        p["priority_queue"] = [r for r in p.get("priority_queue", []) if r.strip().lower() != target]
        save_progress(p)

        await safe_send(update.message, f"🗑 Supprimé : {target} ({len(removed_entries)} entrée(s) retirée(s), stats & priority_queue nettoyés)")
        return

    # Mode remplacement de romaji + trad
    if ">" in args:
        parts = args.split(">", 1)
        old_romaji = parts[0].strip().lower()
        rest = parts[1]
        if ":" not in rest:
            await safe_send(update.message, "Format : /correct <ancien> > <nouveau> : <traduction>")
            return
        new_romaji, new_french = rest.split(":", 1)
        new_romaji = new_romaji.strip().lower()
        new_french = new_french.strip()
        if not new_romaji:
            await safe_send(update.message, "Format : /correct <ancien> > <nouveau> : <traduction>")
            return

        # Collision : le nouveau romaji existe déjà sur une AUTRE entrée →
        # un renommage silencieux créerait un doublon exact (2 entrées vocab
        # même romaji, stats SRS mélangées).
        collision = any(v["romaji"].lower() == new_romaji for v in vocab if v["romaji"].lower() != old_romaji)
        if collision:
            await safe_send(update.message, f"❌ '{new_romaji}' existe déjà dans le vocab — choisis un autre romaji ou /correct supprime l'un des deux d'abord.")
            return

        updated = 0
        old_romajis_matched = []
        for v in vocab:
            if v["romaji"].lower() == old_romaji:
                old_romajis_matched.append(v["romaji"])
                v["romaji"] = new_romaji
                v["french"] = new_french
                updated += 1
        if updated == 0:
            await safe_send(update.message, f"❌ Aucun mot '{old_romaji}' trouvé.")
            return
        with open(VOCAB_FILE, "w", encoding="utf-8") as f:
            json.dump(vocab, f, ensure_ascii=False, indent=2)

        # Migre les stats SRS ancien romaji → nouveau (garde l'historique
        # d'apprentissage au lieu de repartir de zéro + laisser un orphelin).
        p = load_progress()
        words_data = p.setdefault("words", {})
        for old_r in old_romajis_matched:
            stats = words_data.pop(old_r, None)
            if stats is not None:
                words_data[new_romaji] = stats
        p["priority_queue"] = [new_romaji if r.strip().lower() == old_romaji else r for r in p.get("priority_queue", [])]
        save_progress(p)

        await safe_send(update.message, f"✏️ Mis à jour : {old_romaji} → {new_romaji} = {new_french} ({updated} entrée(s), stats migrées)")
        return

    # Mode simple : juste la traduction
    if ":" not in args:
        await safe_send(update.message, "Format : /correct <romaji> : <nouvelle_trad>")
        return
    romaji, new_french = args.split(":", 1)
    romaji = romaji.strip().lower()
    new_french = new_french.strip()
    updated = 0
    for v in vocab:
        if v["romaji"].lower() == romaji:
            v["french"] = new_french
            updated += 1
    if updated == 0:
        await safe_send(update.message, f"❌ Aucun mot '{romaji}' trouvé. /nouveau pour l'ajouter.")
        return
    with open(VOCAB_FILE, "w", encoding="utf-8") as f:
        json.dump(vocab, f, ensure_ascii=False, indent=2)
    await safe_send(update.message, f"✏️ {romaji} = {new_french} ({updated} entrée(s) mise(s) à jour)")


async def cmd_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Retourne les N dernières lignes du log d'interactions (default 50, max 200)."""
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    n = 50
    if context.args:
        try:
            n = max(1, min(200, int(context.args[0])))
        except (ValueError, IndexError):
            pass

    log_path = os.path.join(DATA_DIR, "interactions.log")
    if not os.path.exists(log_path):
        await safe_send(update.message, "📜 Aucun log encore. Le bot doit accumuler des interactions d'abord.")
        return
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        await safe_send(update.message, f"❌ Erreur lecture log : {e}")
        return

    tail = lines[-n:]
    if not tail:
        await safe_send(update.message, "📜 Log vide.")
        return

    header = f"📜 Dernières {len(tail)} lignes ({log_path}):\n\n"
    # Telegram cap = 4096 chars/msg, on chunk en plusieurs envois si besoin (max 5)
    chunks = []
    cur = header
    for line in tail:
        if len(cur) + len(line) > 3800:
            chunks.append(cur)
            cur = ""
        cur += line
    if cur.strip():
        chunks.append(cur)
    for chunk in chunks[:5]:
        await safe_send(update.message, chunk)
    if len(chunks) > 5:
        await safe_send(update.message, f"… {len(chunks) - 5} chunk(s) suivant(s) tronqué(s)")


async def cmd_boss(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lance manuellement le Boss du samedi (utile s'il a été reporté)."""
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    chat_id = update.effective_chat.id

    if chat_id in quiz_sessions and quiz_sessions[chat_id].get("active"):
        await safe_send(update.message, "⚠️ Tu as déjà un quiz en cours. Termine-le ou /stop d'abord.")
        return

    p     = load_progress()
    vocab = load_vocab()
    learning = [
        v for v in vocab
        if v["romaji"] in p.get("words", {})
        and p["words"][v["romaji"]].get("status") == "learning"
    ]
    if len(learning) < 5:
        await safe_send(update.message, "Il te faut au moins 5 mots en cours d'apprentissage pour faire un boss. Fais d'abord /japonais.")
        return

    words = random.sample(learning, min(15, len(learning)))
    session = quiz_start(chat_id, words, mode="boss")
    mastered = count_mastered(p)
    rank     = get_rank(mastered)
    await safe_send(update.message,
        f"BOSS ⚔️\n\n{rank['emoji']} {rank['romaji']} — {len(words)} mots\n"
        f">70% = progression de rang\n\nC'est parti !\n\n{quiz_question_text(session)}"
    )
    p["saturday_boss_pending"] = False
    save_progress(p)


async def cmd_nouveau(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    text = " ".join(context.args) if context.args else ""
    if ":" not in text:
        await safe_send(update.message, "Format : /nouveau romaji : traduction\nEx: /nouveau neko : chat")
        return

    parts  = text.split(":", 1)
    romaji = parts[0].strip().lower()
    french = parts[1].strip()

    if not romaji or not french:
        await safe_send(update.message, "Format : /nouveau romaji : traduction\nEx: /nouveau neko : chat")
        return

    vocab = load_vocab()
    existing = next((v for v in vocab if v["romaji"] == romaji), None)
    if existing:
        await safe_send(update.message,
            f"⚠️ '{romaji}' existe déjà : {existing['french']}\n"
            f"Pour changer sa traduction : /correct {romaji} : {french}"
        )
        return

    vocab.append({"romaji": romaji, "french": french, "type": "unknown", "source": "user"})
    with open(VOCAB_FILE, "w", encoding="utf-8") as f:
        json.dump(vocab, f, ensure_ascii=False, indent=2)

    p = load_progress()
    q = p.setdefault("priority_queue", [])
    if romaji not in q:
        q.insert(0, romaji)
    save_progress(p)

    await safe_send(update.message, f"✅ {romaji} ({french}) en priorité !\nApparaîtra dans ta prochaine leçon. 🎯")

async def cmd_connu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return

    chat_id = update.effective_chat.id
    # Si un quiz est actif, le canceler — le user veut marquer des mots, pas continuer le quiz
    if chat_id in quiz_sessions and quiz_sessions[chat_id].get("active"):
        quiz_sessions[chat_id]["active"] = False
        del quiz_sessions[chat_id]

    p           = load_progress()
    today_words = p.get("today_words", [])

    if not today_words:
        await safe_send(update.message, "Fais d'abord /japonais pour avoir des mots à marquer.")
        return

    vocab = load_vocab()
    args_raw = " ".join(context.args).strip() if context.args else ""

    # ── Mode args directs : /connu 1 3, /connu gamman, /connu tout ──
    if args_raw:
        if args_raw.lower() == "tout":
            indices = list(range(len(today_words)))
        else:
            indices = []
            for part in args_raw.split():
                if part.isdigit():
                    n = int(part)
                    if 1 <= n <= len(today_words):
                        indices.append(n - 1)
                else:
                    # Fuzzy-match romaji parmi les mots du jour
                    for i, romaji in enumerate(today_words):
                        if romaji_match(part.lower(), romaji):
                            indices.append(i)
                            break

        if not indices:
            await safe_send(update.message,
                f"Aucun mot trouvé dans la liste du jour pour : {args_raw}\nUtilise /connu sans args pour voir la liste."
            )
            return

        count = 0
        old_mastered = count_mastered(p)
        for idx in sorted(set(indices)):
            romaji = today_words[idx]
            p["words"].setdefault(romaji, {})
            p["words"][romaji]["status"]         = "mastered"
            p["words"][romaji]["correct_streak"] = 3
            count += 1
        new_mastered = count_mastered(p)
        unlock_msgs  = check_unlocks(p, old_mastered, new_mastered)
        # Sécurité : on désarme awaiting_connu au cas où il traînait
        p["awaiting_connu"] = False
        save_progress(p)
        await safe_send(update.message, f"✅ {count} mot(s) marqué(s) comme acquis !")
        for umsg in unlock_msgs:
            await safe_send(update.message, umsg)
        return

    # ── Mode liste : show + await numéros ──
    lines = []
    for i, romaji in enumerate(today_words):
        w = next((v for v in vocab if v["romaji"] == romaji), None)
        if w:
            lines.append(f"{i+1}. {romaji} = {w['french']}")
        else:
            lines.append(f"{i+1}. {romaji} = ?")

    await safe_send(update.message,
        "Mots d'aujourd'hui :\n\n" + "\n".join(lines) +
        "\n\nRéponds avec les numéros à marquer (ex: 1 3) ou tape tout.\n"
        "Astuce : tu peux aussi taper directement /connu 1 3 ou /connu gamman pour gagner un tour."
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
    next_line = f"Prochain rang : {next_rank['emoji']} {next_rank['romaji']} dans {next_rank['min'] - mastered} mots" if next_rank else "Rang maximum atteint !"

    feats = p.get("unlocked_features", [])
    feat_lines = ""
    if "phrases_completes"   in feats: feat_lines += "Phrases complètes\n"
    if "mini_dialogues"      in feats: feat_lines += "Mini-dialogues\n"
    if "mode_immersion"      in feats: feat_lines += "Mode Immersion\n"
    if "traduction_inversee" in feats: feat_lines += "Traduction Inversée\n"

    msg = (
        f"{rank['emoji']} {rank['kanji']} — {rank['romaji']}\n{rank['title']}\n\n"
        f"Maîtrisés : {mastered}\n"
        f"En cours : {learning}\n"
        f"Streak : {p.get('streak', 0)} jours\n"
        f"{next_line}"
    )
    if feat_lines:
        msg += f"\n\nDébloqué :\n{feat_lines}"

    today = str(date.today())
    rewards_today = p.get("rewards_today", 0) if p.get("last_reward_date") == today else 0
    if rewards_today:
        msg += f"\n\n🎁 Récompenses gagnées aujourd'hui : {rewards_today}"

    pool_count = len(p.get("reward_photos", []))
    if pool_count:
        msg += f"\n📦 Pool perso : {pool_count} photos"

    await safe_send(update.message, msg)

async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    chat_id = update.effective_chat.id
    cancelled = []
    if chat_id in quiz_sessions and quiz_sessions[chat_id].get("active"):
        del quiz_sessions[chat_id]
        cancelled.append("quiz")
    p = load_progress()
    if p.get("awaiting_connu"):
        p["awaiting_connu"] = False
        cancelled.append("/connu")
    if p.get("awaiting_production"):
        p["awaiting_production"] = None
        cancelled.append("pratique")
    if p.get("midday_expected"):
        p["midday_expected"] = None
        cancelled.append("micro-quiz")
    save_progress(p)
    if cancelled:
        await safe_send(update.message, f"🛑 Annulé : {', '.join(cancelled)}")
    else:
        await safe_send(update.message, "Rien à annuler.")

async def cmd_mot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    if not context.args:
        await safe_send(update.message, "Format : /mot <romaji ou français>\nEx: /mot neko ou /mot chat")
        return
    query = " ".join(context.args).strip().lower()
    vocab = load_vocab()
    p     = load_progress()
    matches = []
    for v in vocab:
        if romaji_match(query, v["romaji"]) or french_match(query, v["french"]):
            matches.append(v)
    if matches:
        lines = []
        for v in matches[:6]:
            st = p.get("words", {}).get(v["romaji"], {}).get("status")
            mark = " 🟢" if st == "mastered" else (" 🟡" if st == "learning" else "")
            lines.append(f"• {_romaji_with_hira(v['romaji'])} — {v['french']} ({v.get('type','?')}){mark}")
        await safe_send(update.message, "📖 Trouvé :\n" + "\n".join(lines))
    else:
        try:
            await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        except Exception:
            pass
        resp = ask_groq(
            f"Que signifie '{query}' en japonais ? Réponds en 2 lignes max : romaji + hiragana + traduction française. Pas de kanji.",
            "Prof de japonais concis."
        )
        await safe_send(update.message, f"📖 {resp}")

async def cmd_aide(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Bot privé : pas de leak de la liste des commandes à quelqu'un d'extérieur
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    await safe_send(update.message,
        "🎌 Sensei — Commandes\n\n"
        "/japonais — nouvelle leçon (5 mots) + quiz mixte (nouveaux+précédents)\n"
        "    Tu peux enchaîner plusieurs leçons d'affilée pour progresser plus vite\n"
        "/quiz — quiz rapide sur tes mots en cours (10 mots)\n"
        "/revision [N] — session pratique sur N mots aléatoires (def 20, max 50) → 🎬\n"
        "/boss — lancer manuellement le Boss du samedi (si reporté)\n"
        "/logs [N] — voir les N dernières interactions (def 50, max 200)\n"
        "/correct <romaji> : <trad> — corriger la traduction d'un mot\n"
        "/correct <ancien> > <nouveau> : <trad> — remplacer romaji+trad\n"
        "/correct supprime <romaji> — retirer un mot du vocab\n"
        "    Pendant un quiz, tape ? pour avoir un indice (compte comme partiel)\n"
        "/rang — ton rang, streak et stats\n"
        "/mot <terme> — chercher un mot (romaji ou français)\n"
        "/nouveau romaji : trad — ajouter un mot en priorité\n"
        "/connu — marquer mots du jour comme acquis\n"
        "/stop — annuler quiz/action en cours\n"
        "/recompense photo|gif|film — forcer l'envoi d'un type de récompense précis (test)\n"
        "/photo — envoie une photo AVEC /photo en légende pour la mettre au pool\n"
        "/import — importer un JSON (Discord/Reddit export)\n\n"
        "🎤 Réponds aussi par message vocal — je transcris via Whisper\n\n"
        "🎁 Récompenses :\n"
        "  Leçon+quiz → 📷 photo\n"
        "  Quiz sans faute / killchain 10+ / nouveau palier / /revision → 🎬 GIF/vidéo\n"
        "  Stack : si tu débloques plusieurs en même temps, tu cumules\n"
        "🎨 REWARD_THEMES=feet,jasmine,one piece dans Railway → QCM à chaque reward"
    )

async def cmd_recompense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    chat_id = update.effective_chat.id
    args = " ".join(context.args).lower().strip() if context.args else ""

    if "video" in args or "jav" in args:
        await safe_send(update.message, "🎁 Test bonus vidéo JAV…")
        bonus = dict(HIRAGANA_BONUS)
        bonus["reason"] = "test /recompense video"
        triggers = [bonus]
    elif "film" in args or "eporner" in args:
        await safe_send(update.message, "🎁 Test récompense film (image + lien)…")
        triggers = [{"tier": "gif", "reason": "test /recompense film", "force_source": "eporner"}]
    elif "gif" in args:
        await safe_send(update.message, "🎁 Test récompense gif…")
        triggers = [{"tier": "gif", "reason": "test /recompense gif", "force_source": "reddit_gif"}]
    else:
        await safe_send(update.message, "🎁 Test récompense photo…")
        triggers = [{"tier": "photo", "reason": "test /recompense", "force_source": "reddit"}]

    sent = await queue_rewards(context.bot, chat_id, triggers, force=True)
    if not sent:
        await safe_send(update.message,
            "❌ Aucun reward envoyé. Vérifie :\n"
            "• REWARD_THEMES (pour le QCM)\n"
            "• REWARD_SUBREDDITS, REDGIFS_TAGS, EPORNER_QUERIES (sources)\n"
            "• /photo pool\n\n"
            "Logs Railway pour le détail."
        )

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Reçoit un message vocal, le transcrit via Groq Whisper, traite comme texte."""
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    voice = update.message.voice if update.message else None
    audio = update.message.audio if update.message else None
    media = voice or audio
    if not media:
        return

    try:
        try:
            await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        except Exception:
            pass
        file = await media.get_file()
        audio_bytes = bytes(await file.download_as_bytearray())

        # Groq Whisper transcription (le user a déjà GROQ_API_KEY)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: groq_client.audio.transcriptions.create(
                file=("voice.ogg", audio_bytes),
                model="whisper-large-v3",
                language="ja",
            ),
        )
        transcribed = (result.text or "").strip()
    except Exception as e:
        await safe_send(update.message, f"❌ Transcription échouée : {e}")
        return

    if not transcribed:
        await safe_send(update.message, "🎤 J'ai rien capté, retente.")
        return

    # Si Whisper renvoie du japonais (kana/kanji), on convertit en romaji
    # pour matcher avec notre vocab basé romaji. pykakasi gère les kanji
    # contrairement à jaconv qui ne fait que les kana.
    romaji_variant = _japanese_to_romaji(transcribed) or transcribed

    # On affiche les deux versions à l'utilisateur pour transparence
    if romaji_variant != transcribed:
        await safe_send(update.message, f"🎤 « {transcribed} » → {romaji_variant}")
    else:
        await safe_send(update.message, f"🎤 « {transcribed} »")

    # Réinjecter dans le pipeline texte : on simule un update.message.text
    # Le plus propre : appeler handle_message en mutant message.text. PT-Bot
    # construit Message via attrs lazy ; on contourne en passant le texte
    # directement via une variable globale temporaire — non trivial. Plus
    # simple : on duplique la logique critique (quiz answer + free question)
    # ou on délègue à handle_message via setattr.
    # Approche pragmatique : forger un wrapper.
    text_to_use = romaji_variant

    class _SyntheticUpdate:
        def __init__(self, orig, text):
            self._orig = orig
            self._text = text
        @property
        def message(self):
            return self._orig.message
        @property
        def effective_chat(self):
            return self._orig.effective_chat
        @property
        def effective_message(self):
            return self._orig.effective_message
        @property
        def channel_post(self):
            return self._orig.channel_post

    # On peut juste rebrancher manuellement : créer un nouveau "input" texte
    # et appeler la portion de handle_message qui gère le quiz/connu/etc.
    # Le plus simple : appeler _dispatch_text(text_to_use, update, context)
    await _dispatch_text(text_to_use, update, context)


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.photo:
        return

    is_channel_post = update.channel_post is not None

    # ── Channel "Sensei Rewards" : capture auto ──
    if is_channel_post:
        env_channel = os.getenv("REWARDS_CHANNEL_ID")
        p = load_progress()
        configured = env_channel or p.get("rewards_channel_id")

        if not configured:
            # First channel the bot is admin in → auto-register
            p["rewards_channel_id"] = str(msg.chat.id)
            configured = str(msg.chat.id)
            print(f"📌 Channel récompenses auto-détecté : {msg.chat.id} ({msg.chat.title!r})")

        if str(msg.chat.id) != str(configured):
            print(f"Photo ignorée (channel {msg.chat.id} ≠ rewards {configured})")
            return

        file_id = msg.photo[-1].file_id
        photos  = p.setdefault("reward_photos", [])
        if file_id not in photos:
            photos.append(file_id)
            save_progress(p)
            print(f"🎁 Photo capturée depuis le channel : pool={len(photos)}")
        return

    # ── DM direct au bot avec /photo en caption ──
    if str(msg.chat.id) != str(TELEGRAM_CHAT_ID):
        return
    caption = (msg.caption or "").lower()
    if not any(tag in caption for tag in ["/photo", "/recompense", "/récompense"]):
        return
    file_id = msg.photo[-1].file_id
    p       = load_progress()
    photos  = p.setdefault("reward_photos", [])
    if file_id not in photos:
        photos.append(file_id)
    save_progress(p)
    await safe_send(msg, f"🎁 Photo ajoutée ! Pool : {len(photos)} photos")

# ── Import Discord (DCE JSON) ────────────────────────────────────────────────────

import re as _re

async def cmd_import(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    await safe_send(update.message,
        "📥 Import Discord (via DiscordChatExporter)\n\n"
        "1. Installe DCE : https://github.com/Tyrrrz/DiscordChatExporter\n"
        "2. Récupère ton token Discord (DevTools navigateur → Network → Authorization)\n"
        "3. Exporte le channel :\n"
        "   dotnet DiscordChatExporter.Cli.dll export -t <token> -c <channel_id> --format Json -o channel.json\n"
        "   (option : --after 'YYYY-MM-DD' pour les 30 derniers jours)\n"
        "4. Envoie-moi le fichier .json avec /import en légende\n\n"
        "Options de légende :\n"
        "/import → toutes les images de l'export\n"
        "/import top 50 → top 50 par nombre de réactions\n\n"
        "⚠️ Les URLs Discord expirent en 24h — importe dans la journée qui suit l'export."
    )

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.document:
        return
    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        return
    caption = (update.message.caption or "").lower()
    if "/import" not in caption:
        return

    doc = update.message.document
    fname = (doc.file_name or "").lower()
    if not fname.endswith(".json"):
        await safe_send(update.message, "❌ Format attendu : fichier .json (export DCE)")
        return

    await safe_send(update.message, "📥 Lecture du JSON…")
    try:
        file = await doc.get_file()
        raw = bytes(await file.download_as_bytearray())
        data = json.loads(raw)
    except Exception as e:
        await safe_send(update.message, f"❌ JSON invalide : {e}")
        return

    messages = data.get("messages", [])
    # Extract candidates: (msg, list of image URLs, total reactions)
    candidates = []
    for m in messages:
        urls = []
        for a in m.get("attachments", []):
            mime = (a.get("contentType") or "").lower()
            url  = a.get("url") or ""
            if not url:
                continue
            if mime.startswith("image/") or url.lower().split("?")[0].endswith((".jpg",".jpeg",".png",".webp",".gif")):
                urls.append(url)
        if not urls:
            continue
        reactions_count = sum(r.get("count", 0) for r in m.get("reactions", []))
        candidates.append({"urls": urls, "reactions": reactions_count})

    # Optional "top N" filter
    top_match = _re.search(r"top\s+(\d+)", caption)
    if top_match:
        n = int(top_match.group(1))
        candidates.sort(key=lambda x: x["reactions"], reverse=True)
        candidates = candidates[:n]

    image_urls = [u for c in candidates for u in c["urls"]]
    if not image_urls:
        await safe_send(update.message, "Aucune image trouvée dans cet export.")
        return

    await safe_send(update.message, f"📸 {len(image_urls)} images détectées. Import (≈{len(image_urls)}s)…")

    p       = load_progress()
    pool    = p.setdefault("reward_photos", [])
    added   = 0
    failed  = 0
    chat_id = update.effective_chat.id

    for i, url in enumerate(image_urls):
        try:
            sent = await context.bot.send_photo(chat_id=chat_id, photo=url, disable_notification=True)
            fid = sent.photo[-1].file_id
            if fid not in pool:
                pool.append(fid)
                added += 1
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=sent.message_id)
            except Exception:
                pass
        except Exception as e:
            failed += 1
            print(f"Import error [{i}] {url[:80]}…: {e}")
        # Save every 10 to be safe
        if (i + 1) % 10 == 0:
            save_progress(p)
        await asyncio.sleep(0.8)  # Telegram rate limit per chat

    save_progress(p)
    await safe_send(update.message,
        f"✅ Import terminé\n"
        f"Ajoutées : {added} nouvelles photos\n"
        f"Échecs : {failed} (souvent URLs expirées >24h)\n"
        f"Pool total : {len(pool)}"
    )

# ── Message handler ───────────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    if str(update.effective_chat.id) != str(TELEGRAM_CHAT_ID):
        await update.message.reply_text("Non autorisé.")
        return

    text = update.message.text.strip()
    await _dispatch_text(text, update, context)


async def _dispatch_text(text: str, update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Pipeline texte commun, appelé depuis handle_message (typed) et handle_voice (transcribed)."""
    chat_id = update.effective_chat.id
    log_event("IN", text)
    p       = load_progress()

    # ── Quiz actif ──
    if chat_id in quiz_sessions and quiz_sessions[chat_id].get("active"):
        session = quiz_sessions[chat_id]

        # ── Indice : ? ou "indice" pendant le quiz ──
        if text.strip() in ("?", "??", "indice", "/indice"):
            q = session["questions"][session["index"]]
            if q.get("type") == "grammar":
                hint_msg = f"💡 Astuce : {q.get('topic','')}"
            elif q["direction"] == "fr_to_jp":
                target = q["romaji"]
                cut = max(2, len(target) // 2)
                hint = target[:cut] + "…"
                hint_msg = f"💡 Astuce : commence par {hint}"
            else:
                first_part = (q["french"].split("/")[0] if q["french"] else "").strip()
                cut = max(1, len(first_part) // 2)
                hint = first_part[:cut] + "…"
                hint_msg = f"💡 Astuce : {hint}"
            q["hint_used"] = True
            session["hints_used_count"] = session.get("hints_used_count", 0) + 1
            await safe_send(update.message, hint_msg)
            return  # ne pas avancer, on attend la vraie réponse

        old_mastered = count_mastered(p)
        ok, feedback = quiz_check(session, text, p)
        session["index"] += 1
        await safe_send(update.message, feedback)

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
            msg_txt = "Excellent !" if score_pct >= 80 else ("Bien joué !" if score_pct >= 60 else "Continue, ça vient !")

            result = (
                f"{emoji} Quiz terminé !\n\n"
                f"Score : {session['correct']}/{total} ({score_pct}%)\n{msg_txt}"
            )
            if session["wrong"]:
                result += f"\n\nA revoir : {', '.join(session['wrong'])}"

            p["last_quiz_results"] = f"Score {score_pct}% ({session['correct']}/{total}) — Raté: {', '.join(session['wrong']) if session['wrong'] else 'aucun'}"

            await safe_send(update.message, result)

            for umsg in unlock_msgs:
                await asyncio.sleep(0.5)
                await safe_send(update.message, umsg)

            # Calcule les triggers de récompense basés sur la perf DE CETTE session
            # (uniquement si on n'est PAS déjà dans un retry — sinon on hérite).
            mode = session.get("mode", "normal")
            if "pending_triggers" not in session:
                t = []
                if mode == "normal":
                    t.append(("photo", "leçon+quiz"))
                    if total > 0 and session["correct"] == total:
                        t.append(("gif", "quiz sans faute"))
                    if unlock_msgs:
                        t.append(("gif", "nouveau palier"))
                elif mode == "revision":
                    t.append(("gif", "révision complétée"))
                elif mode == "boss":
                    t.append(("photo", "Boss du samedi ⚔️"))
                    t.append(("gif", "Bonus Boss"))

                # Bonuses cross-mode (sauf retry qui hérite)
                if mode in ("normal", "revision", "boss"):
                    if session.get("killchain_max", 0) >= 10:
                        t.append(("gif", f"killchain {session['killchain_max']}x"))

                    # Bonus vidéo JAV : déclenché par ≥80% hiragana OU boss perfect.
                    # Dédup : si les 2 sont vraies, 1 seul bonus avec raison combinée.
                    bonus_reasons = []
                    if total > 0:
                        hira_ratio = session.get("hiragana_answer_count", 0) / total
                        if hira_ratio >= 0.8:
                            pct = int(hira_ratio * 100)
                            bonus_reasons.append(f"hiragana {pct}%")
                    if mode == "boss" and total > 0 and session["correct"] == total:
                        bonus_reasons.append("Boss perfect")
                    if bonus_reasons:
                        bonus = dict(HIRAGANA_BONUS)
                        bonus["reason"] = " + ".join(bonus_reasons)
                        t.append(bonus)

                session["pending_triggers"] = t

            # ── Mode erreurs : relance automatique sur les mots ratés (Anki-like) ──
            wrong_romaji = list(dict.fromkeys(session.get("wrong", [])))
            retry_round  = session.get("retry_round", 0)
            if wrong_romaji and retry_round < 3:
                vocab = load_vocab()
                retry_words = [v for v in vocab if v["romaji"] in wrong_romaji]
                if retry_words:
                    await asyncio.sleep(1)
                    await safe_send(update.message,
                        f"🔁 Rattrapage tour {retry_round + 1}/3 — {len(retry_words)} mot(s) à reprendre"
                    )
                    await asyncio.sleep(0.5)
                    new_session = quiz_start(chat_id, retry_words, mode="retry")
                    new_session["retry_round"] = retry_round + 1
                    # On transmet les triggers à la prochaine session retry
                    new_session["pending_triggers"] = session.get("pending_triggers", [])
                    save_progress(p)
                    await safe_send(update.message, quiz_question_text(new_session))
                    return

            # 🎁 Aucun retry pending → on fire les triggers de la session initiale
            triggers = session.get("pending_triggers", [])
            if triggers:
                save_progress(p)
                await queue_rewards(context.bot, chat_id, triggers)
                p = load_progress()

            sample_q = next((qq for qq in session["questions"] if qq.get("type") != "grammar"), None)
            if sample_q and mode == "normal":
                vocab = load_vocab()
                sample_romaji = sample_q["romaji"]
                sample_word   = next((v for v in vocab if v["romaji"] == sample_romaji), None)
                if sample_word:
                    await asyncio.sleep(1)
                    await safe_send(update.message,
                        f"Pratique de production\n\nFais une phrase en japonais avec {sample_romaji} ({sample_word['french']})\n(Approximatif c'est ok, je corrige !)"
                    )
                    p["awaiting_production"] = sample_romaji
        else:
            await asyncio.sleep(0.3)
            await safe_send(update.message, quiz_question_text(session))

        save_progress(p)
        return

    # ── Micro-quiz 14h ──
    if p.get("midday_expected"):
        midday = p["midday_expected"]
        p["midday_expected"] = None

        ans_raw = text.strip()
        ans = ans_raw.lower()
        ok = False
        expected_romaji = ""
        feedback = ""

        # Type cloze (phrase à trou)
        if isinstance(midday, dict) and midday.get("type") == "cloze":
            expected_romaji = midday["answer"]
            ok = romaji_match(ans, expected_romaji)
            update_after_quiz(p, expected_romaji, ok, direction="fr_to_jp")
            prefix = "✅" if ok else "❌"
            full = midday.get("full", "")
            fr_translation = midday.get("fr_translation", "")
            rh_cloze = _romaji_with_hira(expected_romaji)
            if ok:
                feedback = f"{prefix} Correct ! Le mot était {rh_cloze}\n📝 {full}\n🇫🇷 {fr_translation}"
            else:
                feedback = f"{prefix} Raté — le mot était {rh_cloze}\n📝 {full}\n🇫🇷 {fr_translation}"

        # Type standard (mot ↔ traduction)
        elif isinstance(midday, dict):
            expected_romaji = midday.get("romaji", "")
            expected_french = midday.get("french") or ""
            direction       = midday.get("direction", "fr_to_jp")
            vocab = load_vocab()
            word  = next((v for v in vocab if v["romaji"] == expected_romaji), None)
            if not word:
                save_progress(p)
                return
            if direction == "fr_to_jp":
                ok = romaji_match(ans, expected_romaji)
            else:
                ok = french_match(ans, expected_french or word["french"])
            update_after_quiz(p, expected_romaji, ok, direction=direction)
            prefix = "✅" if ok else "❌"
            rh = _romaji_with_hira(expected_romaji)
            feedback = (
                f"{prefix} Correct ! {rh} = {word['french']}" if ok else
                f"{prefix} Raté — {rh} = {word['french']}"
            )

        # Legacy : ancien format string
        else:
            expected_romaji = midday
            vocab = load_vocab()
            word  = next((v for v in vocab if v["romaji"] == expected_romaji), None)
            if not word:
                save_progress(p)
                return
            ok = romaji_match(ans, expected_romaji)
            update_after_quiz(p, expected_romaji, ok, direction="fr_to_jp")
            prefix = "✅" if ok else "❌"
            rh = _romaji_with_hira(expected_romaji)
            feedback = (
                f"{prefix} Correct ! {rh} = {word['french']}" if ok else
                f"{prefix} Raté — {rh} = {word['french']}"
            )

        await safe_send(update.message, feedback)
        save_progress(p)

        if ok:
            triggers = [("photo", "micro-quiz 14h")]
            if _has_hiragana(ans_raw):
                triggers.append(dict(HIRAGANA_BONUS))
            await queue_rewards(context.bot, chat_id, triggers)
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
        await safe_send(update.message, f"✅ {count} mot(s) marqué(s) comme acquis !")
        for umsg in unlock_msgs:
            await safe_send(update.message, umsg)
        return

    # ── Production practice ──
    if p.get("awaiting_production"):
        romaji              = p["awaiting_production"]
        p["awaiting_production"] = None
        save_progress(p)

        # 1) Demande à Groq UNIQUEMENT la phrase corrigée en romaji (1 ligne)
        corrected_romaji = ask_groq(
            f"L'apprenant a essayé : '{text}' (mot ciblé : '{romaji}').\n"
            "Donne UNIQUEMENT la phrase corrigée en romaji (Hepburn), sans guillemets, "
            "sans préfixe, sans explication. Juste la phrase.",
            "Prof de japonais. Réponds avec uniquement la phrase corrigée en romaji.",
            max_tokens=120,
        ).strip().strip('"').strip("'").splitlines()[0].strip()

        # 2) Convertit romaji → hiragana en local (déterministe, garanti d'afficher qqch)
        try:
            import jaconv
            corrected_hira = jaconv.alphabet2kana(corrected_romaji)
        except Exception:
            corrected_hira = "(conversion auto indisponible)"

        # 3) Si phonétiquement équivalent → "Parfait". Sinon → 2e appel Groq pour
        #    expliquer l'erreur (grammar, particule, ordre, mot manquant, etc.)
        equivalent = _sentences_equivalent(text, corrected_romaji)
        explanation = ""
        if equivalent:
            header = "✅ Parfait, ta phrase est correcte !\n(version Hepburn standard ci-dessous)"
            footer = "Bien joué ! 🎌"
        else:
            header = "✍️ Version corrigée :"
            footer = "Continue, tu progresses ! 💪"
            try:
                explanation = ask_groq(
                    f"L'apprenant a écrit en romaji : '{text}'\n"
                    f"La version correcte est : '{corrected_romaji}'\n\n"
                    "En 1-3 lignes courtes en français, explique ce qui n'allait pas chez l'apprenant : "
                    "grammar, particule (wa/ga/wo/ni), ordre des mots, mot manquant, conjugaison, etc. "
                    "Cite précisément l'erreur. Sois concis, pédagogique, pas de Markdown complexe.",
                    "Prof de japonais. Explication brève et précise.",
                    max_tokens=200,
                ).strip()
            except Exception as e:
                print(f"[production] explanation error: {e}")
                explanation = ""

        parts = [header, f"📝 {corrected_romaji}", f"🇯🇵 {corrected_hira}"]
        if explanation:
            parts.append(f"\n💡 {explanation}")
        parts.append(f"\n{footer}")
        await safe_send(update.message, "\n".join(parts))

        # Bonus hiragana si l'apprenant a écrit en hiragana
        if _has_hiragana(text):
            await queue_rewards(context.bot, chat_id, [dict(HIRAGANA_BONUS)])
        return

    # ── Question japonais libre ──
    save_progress(p)
    try:
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    except Exception:
        pass
    resp = ask_groq(text, "Tu es un prof de japonais. Réponds en français, concis, jamais de kanji, utilise romaji + hiragana. Évite le Markdown complexe.")
    for chunk in [resp[i:i+4000] for i in range(0, len(resp), 4000)]:
        await safe_send(update.message, chunk)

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

        grammar_today = _pick_grammar(p)
        lesson = generate_lesson(words, p, p.get("last_quiz_results"), grammar=grammar_today)
        await safe_send(bot, f"{stats_line(p)}\n\n{lesson}")

        # Quiz combiné : 5 nouveaux + 5 précédents (même logique que cmd_japonais)
        new_romaji = {w["romaji"] for w in words}
        prev_romaji = set(p.get("prev_lesson_words", [])) - new_romaji
        prev_words = [v for v in vocab if v["romaji"] in prev_romaji]
        quiz_words = list(words) + prev_words
        if len(quiz_words) < 10:
            already = {w["romaji"] for w in quiz_words}
            extras = [
                v for v in vocab
                if v["romaji"] in p.get("words", {})
                and p["words"][v["romaji"]].get("status") in ("learning", "mastered")
                and v["romaji"] not in already
            ]
            random.shuffle(extras)
            quiz_words.extend(extras[:10 - len(quiz_words)])
        random.shuffle(quiz_words)
        quiz_words = quiz_words[:10]

        # +1 question grammaire sur le point de la leçon (banque curée, Groq en secours)
        grammar_q = _generate_grammar_question(grammar_today, p)
        if grammar_q:
            quiz_words.append({"type": "grammar", **grammar_q})

        if quiz_words:
            session = quiz_start(int(TELEGRAM_CHAT_ID), quiz_words)
            label = (
                f"📝 Quiz du matin — {len(quiz_words)} mots"
                + (f" ({len(words)} nouveaux + {len(prev_words)} précédents)" if prev_words else "")
            )
            await safe_send(bot, f"{label}\n\n{quiz_question_text(session)}")

        p["prev_lesson_words"] = p["today_words"][:]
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

        # 50% cloze, 50% standard — rotation pour variété pédagogique
        cloze = None
        if random.random() < 0.5:
            cloze = generate_midday_cloze(p, vocab)

        if cloze:
            p["midday_expected"] = cloze
            save_progress(p)
            txt = (
                f"⚡ Micro-quiz 14h — Phrase à trou\n\n"
                f"{cloze['masked']}\n\n"
                f"_({cloze['fr_translation']})_\n\n"
                "Complète la phrase (mot à mettre à la place de ___)"
            )
            await safe_send(bot, txt)
        else:
            q, romaji, french, direction = generate_midday_question(p, vocab)
            p["midday_expected"] = {"type": "standard", "romaji": romaji, "french": french, "direction": direction}
            save_progress(p)
            await safe_send(bot, q)
    except Exception as e:
        print(f"Erreur midday: {e}")

async def push_saturday_boss(bot: Bot):
    try:
        if date.today().weekday() != 5:
            return
        p     = load_progress()
        vocab = load_vocab()

        # Si un quiz est déjà actif (matin pas terminé, /revision en cours, etc.),
        # on NE remplace PAS la session — on reporte le boss. Notification user
        # pour qu'il sache que le boss n'est pas perdu.
        chat_id_int = int(TELEGRAM_CHAT_ID)
        if chat_id_int in quiz_sessions and quiz_sessions[chat_id_int].get("active"):
            await safe_send(bot,
                "⚔️ Boss du samedi en attente — tu as un quiz en cours.\n"
                "Termine-le ou /stop, puis tape /boss pour lancer le boss manuellement."
            )
            p["saturday_boss_pending"] = True
            save_progress(p)
            return

        learning = [v for v in vocab if v["romaji"] in p.get("words", {}) and p["words"][v["romaji"]].get("status") == "learning"]
        if len(learning) < 5:
            return

        words = random.sample(learning, min(15, len(learning)))
        session = quiz_start(chat_id_int, words, mode="boss")

        mastered = count_mastered(p)
        rank     = get_rank(mastered)
        await safe_send(bot,
            f"BOSS DU SAMEDI ⚔️\n\n{rank['emoji']} {rank['romaji']} — {len(words)} mots\n>70% = progression de rang\n\nC'est parti !\n\n{quiz_question_text(session)}"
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

        await safe_send(bot,
            f"Récap de la semaine 📊\n{rank['emoji']} {rank['romaji']}\n\n{recap}"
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

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(TypeHandler(Update, _passcode_gate_handler), group=-1)  # code d'accès (BOT_PASSCODE)
    app.add_handler(CommandHandler("start",    cmd_start))
    app.add_handler(CommandHandler("japonais", cmd_japonais))
    app.add_handler(CommandHandler("quiz",     cmd_quiz))
    app.add_handler(CommandHandler(["revision", "marathon"], cmd_revision))
    app.add_handler(CommandHandler("boss",     cmd_boss))
    app.add_handler(CommandHandler("logs",     cmd_logs))
    app.add_handler(CommandHandler("correct",  cmd_correct))
    app.add_handler(CommandHandler("nouveau",  cmd_nouveau))
    app.add_handler(CommandHandler("connu",    cmd_connu))
    app.add_handler(CommandHandler("rang",     cmd_rang))
    app.add_handler(CommandHandler("stop",     cmd_stop))
    app.add_handler(CommandHandler("mot",      cmd_mot))
    app.add_handler(CommandHandler(["aide", "help"], cmd_aide))
    app.add_handler(CommandHandler(["recompense", "reward"], cmd_recompense))
    app.add_handler(CommandHandler("import",   cmd_import))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, handle_voice))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(CallbackQueryHandler(on_reward_type_callback, pattern=r"^rwtype\|"))
    app.add_handler(CallbackQueryHandler(on_reward_callback, pattern=r"^rw\|"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _with_progress_lock(handle_message)))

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
        log_event("ERR", repr(err))

    app.add_error_handler(error_handler)

    p           = load_progress()
    lesson_hour = p.get("lesson_hour", 8)

    scheduler = AsyncIOScheduler(timezone=TZ)
    scheduler.add_job(_with_progress_lock(push_morning_lesson), "cron", hour=lesson_hour, minute=0, args=[app.bot])
    scheduler.add_job(_with_progress_lock(push_midday_quiz),    "cron", hour=14,          minute=0, args=[app.bot])
    scheduler.add_job(_with_progress_lock(push_saturday_boss),  "cron", day_of_week="sat", hour=20, minute=0, args=[app.bot])
    scheduler.add_job(_with_progress_lock(push_sunday_recap),   "cron", hour=20,          minute=0, args=[app.bot])

    async def on_startup(application):
        scheduler.start()
        print(f"Sensei démarré (TZ={TZ}) — Leçon {lesson_hour}h | Micro-quiz 14h | Boss samedi 20h | Récap dimanche 20h | Data: {DATA_DIR}")
        # Rattrapage : si le bot a raté la leçon du jour (ex: crash/redémarrage à
        # l'heure du cron), on l'envoie maintenant si on est déjà après l'heure.
        async def _catchup_lesson():
            try:
                from zoneinfo import ZoneInfo
                now = datetime.now(ZoneInfo(TZ))
            except Exception:
                now = datetime.now()
            try:
                async with _PROGRESS_LOCK:
                    pc = load_progress()
                    done_today = pc.get("today_lesson_done") and pc.get("last_lesson_date") == str(date.today())
                    if now.hour >= pc.get("lesson_hour", 8) and not done_today:
                        print("[catchup] leçon du jour manquée → envoi de rattrapage")
                        await push_morning_lesson(application.bot)
            except Exception as e:
                print(f"[catchup] erreur: {e}")
        application.create_task(_catchup_lesson())

    app.post_init = on_startup
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
