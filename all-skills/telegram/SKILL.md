---
name: telegram
description: Send notifications, alerts, and reports to Telegram. Use when you want to receive updates on your phone — morning briefing, new lead alert, scrape completed, email summary, or any automated message. Mobile-first bridge between Claude Code and your phone.
allowed-tools: Bash
---

# Telegram — Mobile Notifications depuis Claude Code

Envoie des messages, alertes et rapports directement sur ton téléphone via un bot Telegram. Ce skill est le pont mobile entre Claude Code (sur ton ordi) et toi (partout ailleurs).

**Ce que tu peux envoyer :** texte, rapports formatés en Markdown, fichiers, images.
**Ce que tu ne peux PAS faire avec ce skill :** piloter Claude depuis Telegram (ça nécessite un serveur séparé — voir section Aller plus loin).

---

## Setup (à faire une seule fois)

### Étape 1 — Crée ton bot

1. Ouvre Telegram sur ton téléphone
2. Cherche **@BotFather**
3. Envoie `/newbot`
4. Choisis un nom (ex: `Mon Assistant IA`)
5. Choisis un username (ex: `monassistant_bot`)
6. BotFather te donne un **token** → copie-le, tu en as besoin

### Étape 2 — Récupère ton Chat ID

1. Envoie n'importe quel message à ton nouveau bot
2. Lance cette commande dans le terminal en remplaçant `TON_TOKEN` :

```bash
curl -s "https://api.telegram.org/botTON_TOKEN/getUpdates" | python3 -m json.tool
```

3. Dans la réponse, trouve `"chat": {"id": XXXXXXXXX}` — c'est ton **Chat ID**

### Étape 3 — Configure CLAUDE.md

Ajoute ces lignes dans ton `CLAUDE.md` :

```
## Telegram Config
Bot Token: TON_TOKEN
Chat ID: TON_CHAT_ID
```

---

## Config

Read these from the project's `CLAUDE.md`:

| Clé | Valeur |
|-----|--------|
| Bot Token | `telegram_bot_token` |
| Chat ID | `telegram_chat_id` |

---

## Commandes disponibles

### Envoyer un message texte simple

```bash
curl -s -X POST "https://api.telegram.org/bot{TOKEN}/sendMessage" \
  -H "Content-Type: application/json" \
  -d '{
    "chat_id": "{CHAT_ID}",
    "text": "Ton message ici",
    "parse_mode": "Markdown"
  }'
```

### Envoyer un rapport formaté (Markdown)

```bash
curl -s -X POST "https://api.telegram.org/bot{TOKEN}/sendMessage" \
  -H "Content-Type: application/json" \
  -d '{
    "chat_id": "{CHAT_ID}",
    "text": "*Titre du rapport*\n\n- Point 1\n- Point 2\n- Point 3",
    "parse_mode": "Markdown"
  }'
```

### Envoyer une image

```bash
curl -s -X POST "https://api.telegram.org/bot{TOKEN}/sendPhoto" \
  -F "chat_id={CHAT_ID}" \
  -F "photo=@/chemin/vers/image.png" \
  -F "caption=Description de l'image"
```

### Envoyer un fichier (PDF, CSV, etc.)

```bash
curl -s -X POST "https://api.telegram.org/bot{TOKEN}/sendDocument" \
  -F "chat_id={CHAT_ID}" \
  -F "document=@/chemin/vers/fichier.pdf" \
  -F "caption=Description du fichier"
```

---

## Cas d'usage — Combinaisons avec d'autres skills

### 📬 Alerte nouveau lead (avec `respond-to-leads`)
Quand un nouveau lead arrive dans Airtable, envoie une alerte immédiate sur ton téléphone.

```
*🔔 Nouveau lead !*

Nom : Jean Dupont
Email : jean@example.com
Source : Landing page Japon
Heure : 14h32

👉 Ouvre Claude pour répondre.
```

### ☀️ Briefing du matin (avec `morning`)
À la fin du skill `/morning`, envoie le résumé sur Telegram pour le lire depuis ton téléphone.

```
*☀️ Briefing du 17 avril*

📧 Emails importants : 3
🔔 Nouveaux leads : 2
📰 News IA du jour : [résumé]
✅ Priorité du jour : lancer la campagne Japon
```

### 🕵️ Fin de scraping (avec `scrape-ads`)
Quand le scraping des pubs concurrentes est terminé, notifie-toi.

```
*✅ Scraping terminé*

Concurrent : Agence Tokyo Travel
Pubs récupérées : 47
Nouvelles pubs : 12
Vidéos transcrites : 8

Résultats dans Airtable.
```

### 📊 Rapport de leads du soir
Envoie un bilan quotidien à 19h via n8n + ce skill.

```
*📊 Bilan du jour*

Leads reçus : 5
Contactés : 5 ✅
Rendez-vous pris : 2 🎯
En attente : 3 ⏳
```

---

## Workflow complet

### Step 1 — Lire la config

Lire `telegram_bot_token` et `telegram_chat_id` depuis `CLAUDE.md`.

Si manquants → arrêter et afficher les instructions de setup ci-dessus.

### Step 2 — Construire le message

Formater le contenu en Markdown Telegram :
- `*texte*` = **gras**
- `_texte_` = *italique*
- `` `texte` `` = `code inline`
- `\n` = saut de ligne

### Step 3 — Envoyer

Lancer la commande `curl` correspondante au type de contenu (texte, image, fichier).

### Step 4 — Vérifier l'envoi

La réponse API doit contenir `"ok": true`. Si `"ok": false`, afficher l'erreur.

---

## Mode Bidirectionnel — Piloter Claude depuis Telegram

Ce skill envoie des messages **vers** ton téléphone. Pour envoyer des commandes **depuis** ton téléphone vers Claude, utilise le bot Python inclus dans ce dossier.

### Fichiers inclus

```
telegram/
├── SKILL.md          ← ce fichier
├── bot.py            ← le bot Python bidirectionnel
├── requirements.txt  ← dépendances Python
└── .env.example      ← template des variables d'environnement
```

---

### Installation du bot (une seule fois)

**Étape 1 — Installe les dépendances**
```bash
cd all-skills/telegram
pip install -r requirements.txt
```

**Étape 2 — Crée ton fichier .env**
```bash
cp .env.example .env
```
Remplis les 3 valeurs dans `.env` :
```
TELEGRAM_BOT_TOKEN=  ← depuis BotFather
TELEGRAM_CHAT_ID=    ← depuis getUpdates (voir setup ci-dessus)
ANTHROPIC_API_KEY=   ← depuis console.anthropic.com
```

**Étape 3 — Lance le bot**
```bash
python3 bot.py
```

Le bot tourne en arrière-plan. Il lit ton `CLAUDE.md` automatiquement pour connaître le contexte de ton business.

---

### Commandes disponibles depuis Telegram

| Commande | Ce que ça fait |
|----------|----------------|
| `/brief` | Briefing rapide du matin |
| `/leads` | Résumé des leads du jour |
| `/email sujet` | Rédige un email sur le sujet donné |
| `/post sujet plateforme` | Rédige un post réseaux sociaux |
| `/relance infos prospect` | Message de relance personnalisé |
| Message libre | Pose n'importe quelle question à Claude |

**Exemples depuis ton téléphone :**
- `/email relance agence Tokyo Travel, pas répondu depuis 5 jours`
- `/post voyage Japon automne Instagram`
- `Donne-moi 3 idées d'accroche pour ma pub agence Japon`

---

### Lancer le bot en arrière-plan (pour qu'il tourne en permanence)

```bash
# Lancer en arrière-plan et garder actif même si tu fermes le terminal
nohup python3 bot.py > bot.log 2>&1 &

# Voir les logs
tail -f bot.log

# Arrêter le bot
pkill -f bot.py
```

---

## Troubleshooting

| Problème | Solution |
|----------|----------|
| `{"ok":false,"error_code":401}` | Token invalide — vérifie `CLAUDE.md` |
| `{"ok":false,"error_code":400,"description":"Bad Request: chat not found"}` | Chat ID incorrect ou tu n'as pas encore envoyé de message au bot |
| Message non reçu | Vérifie que tu as envoyé au moins 1 message au bot avant (Telegram bloque sinon) |
| Markdown cassé | Échappe les caractères spéciaux : `.`, `!`, `-`, `(`, `)` avec un `\` |
