# Guide des ressources — Formation IA

---

## 🌐 Général — Utiles dans tous les projets

Ces skills et outils servent de base à presque tout. À configurer en premier.

---

### ⚙️ setup
**Ce que ça fait dans Claude Code :** La configuration initiale de tout l'écosystème. Il t'interviewe sur ton business, génère ton fichier CLAUDE.md, et remplace tous les placeholders `YOUR_*` dans chaque skill avec tes vraies valeurs.

**Exemple :** La première fois que tu installes la formation, tu fais `/setup`. Claude te pose 20 questions et configure automatiquement tous les autres skills avec tes infos.

---

### 🏗️ my-business
**Ce que ça fait dans Claude Code :** Génère ton fichier CLAUDE.md en t'interviewant sur ton business. Claude lira ce fichier automatiquement dans chaque conversation pour ne jamais perdre le contexte de qui tu es et ce que tu fais.

**Exemple :** Tu réponds à des questions sur ce que tu vends, à qui, pour quel prix. Il génère un fichier de référence permanent.

---

### 🧠 build-my-business
**Ce que ça fait dans Claude Code :** Version ultra-complète de `my-business`. Claude joue le rôle d'un consultant business et t'interviewe en 8 sections sur tout ton business (identité, clients, offres, parcours client, marketing, outils, voix de marque, objectifs). À la fin, il génère automatiquement 3 fichiers :
- `CLAUDE.md` — ton identité business chargée à chaque conversation
- `reference/business-context.md` — tous les détails approfondis
- `reference/voice-guide.md` — ton style d'écriture et ta voix de marque

**Exemple :** Tu passes 10 minutes à répondre à ses questions. Après ça, dans chaque nouvelle conversation Claude connaît ton business, ton client idéal, ton parcours de vente, tes outils, et comment tu parles — sans que tu aies besoin de réexpliquer à chaque fois.

---

### ⚙️ n8n
**Ce que ça fait dans Claude Code :** Permet à Claude de construire et configurer des automatisations n8n directement — il écrit le code des workflows, connecte les outils entre eux, corrige les erreurs, et teste que tout fonctionne.

**Exemple :** Tu veux qu'un formulaire rempli → crée une ligne Airtable → envoie un SMS. Claude construit le workflow complet à ta place.

---

### 🔧 mcp-builder
**Ce que ça fait dans Claude Code :** Construit des "ponts" entre Claude et n'importe quelle API externe. Si un outil n'est pas encore supporté par Claude, ce skill crée la connexion en Python ou TypeScript.

**Exemple :** Tu veux que Claude puisse chercher des emails pro sur Hunter.io. Le skill crée le pont — après ça, Claude peut l'utiliser comme n'importe quel outil natif.

---

### 🏗️ build-page
**Ce que ça fait dans Claude Code :** Génère une page web complète (HTML/CSS/JS) sans que tu écrives une ligne de code. Il te pose quelques questions et livre une page avec formulaire de capture, bouton, et design propre — prête à mettre en ligne.

**Exemple :** Tu veux une page pour collecter des emails B2B. Tu réponds à 5 questions, il génère la page entière.

---

### 📧 manage-email
**Ce que ça fait dans Claude Code :** Se connecte directement à ta boîte Gmail, lit tous tes emails des dernières 48h, les trie en 3 piles (opportunités business, important, spam), et rédige les réponses à ta place.

**Exemple :** 60 emails non lus. Claude te sort un rapport : *"2 partenariats potentiels, 1 facture urgente, 57 newsletters"* — et les réponses sont déjà rédigées.

---

### 💬 respond-to-leads
**Ce que ça fait dans Claude Code :** Gère ton pipeline de prospects de A à Z. Il lit les nouveaux leads dans ton CRM, rédige un message personnalisé pour chacun, envoie le SMS ou email, et met à jour le statut : Nouveau → Contacté → Rendez-vous pris.

**Exemple :** 5 personnes remplissent ton formulaire. Claude envoie un SMS à chacun dans la minute, et le lendemain il te prépare les messages de relance pour ceux qui n'ont pas répondu.

---

### ☀️ morning
**Ce que ça fait dans Claude Code :** Briefing automatique du matin. Il lit tes emails importants, récupère les news IA du jour, tes tâches prioritaires, et les stats de tes comptes — tout en 2 minutes.

**Exemple :** Tu ouvres Claude le matin, tu tapes `/morning`. Tout ce que tu dois savoir pour la journée est là.

---

### 💬 summarize
**Ce que ça fait dans Claude Code :** Résume n'importe quel contenu : une URL, un article, une vidéo, un document ou du texte collé. Il produit un résumé structuré avec les points clés.

**Exemple :** Tu donnes un article long sur le tourisme B2B au Japon. Claude te sort les 5 points essentiels en bullet points.

---

### 🧹 cleanup
**Ce que ça fait dans Claude Code :** Fait un audit complet de ton espace de travail. Cherche les fichiers inutiles, les références cassées, les doublons, et te donne une liste claire de ce qu'il faut supprimer.

**Exemple :** Après 3 mois d'utilisation, Claude fait le bilan et te dit exactement quoi nettoyer.

---

### 🛠️ skill-creator
**Ce que ça fait dans Claude Code :** Crée, modifie ou organise d'autres skills. Si tu as un besoin spécifique non couvert par la formation, il écrit le skill personnalisé avec toutes les instructions nécessaires.

**Exemple :** Tu veux un skill qui prospecte des agences de voyage B2B au Japon. Tu décris ce que tu veux, il crée le skill complet.

---

---

## 📣 Publicité & Agence

Pour créer, lancer et analyser des campagnes publicitaires Meta.

---

### 🔍 scrape-ads
**Ce que ça fait dans Claude Code :** Lit ta liste de concurrents dans Airtable, lance le scraping de leurs pubs Facebook/Instagram via Apify, télécharge les vidéos, les transcrit avec Whisper, analyse l'angle de chaque pub, et range tout dans Airtable.

**Exemple :** Tu veux savoir ce que tes concurrents publient. Claude récupère 50 pubs par concurrent avec le texte, la vidéo, la durée, et te dit *"80% utilisent la preuve sociale comme angle"*.

---

### 🎯 ad-brief
**Ce que ça fait dans Claude Code :** Prend toutes les pubs collectées par `scrape-ads` dans Airtable et génère un rapport stratégique en 8 sections : résumé exécutif, analyse par concurrent, angles les plus utilisés, et liste priorisée des pubs à créer.

**Exemple :** Après 200 pubs scrapées, tu lances `/ad-brief`. Claude te sort : *"les pubs qui tournent depuis 30+ jours convertissent. Voici les 5 formats à copier en priorité."*

---

### ✍️ script-ads
**Ce que ça fait dans Claude Code :** Écrit les scripts de tes publicités vidéo dans la structure Problème → Agitation → Solution → CTA, optimisée pour Meta et TikTok.

**Exemple :** *"Tu veux voyager au Japon mais tu sais pas par où commencer → c'est frustrant de perdre du temps à chercher → notre agence s'occupe de tout → réserve un appel gratuit."*

---

### 📋 ad-order
**Ce que ça fait dans Claude Code :** Génère un document de brief publicitaire structuré pour un client. Il lit les infos du client dans ton CRM et produit un brief complet avec les créatifs à produire, le ciblage, et la répartition du budget.

**Exemple :** Tu onboardes un nouveau client. Claude lit sa fiche Airtable et génère le document de brief prêt à envoyer à ton équipe créa.

---

### 🚀 launch-ads
**Ce que ça fait dans Claude Code :** Lance des campagnes publicitaires Meta directement depuis Claude, sans ouvrir le Business Manager. Il crée la campagne, les ad sets, et les annonces via l'API Meta.

**Exemple :** Tu lui donnes le visuel, le texte, le budget, la cible. Claude crée tout dans ton compte Meta en 2 minutes.

---

### 🛠️ meta-ads-setup
**Ce que ça fait dans Claude Code :** Configure le serveur MCP Meta Ads étape par étape. C'est un setup unique à faire une seule fois pour que `launch-ads` puisse fonctionner.

**Exemple :** Avant de lancer des pubs depuis Claude, tu fais ce setup une fois. Il te guide pour connecter ton compte Meta.

---

### 🧑‍💼 onboard
**Ce que ça fait dans Claude Code :** Gère l'onboarding complet d'un nouveau client pour une agence pub. Il collecte toutes les infos business, configure le tracking, crée la structure de projet, et prépare la première campagne.

**Exemple :** Tu signes un nouveau client. Tu lances `/onboard`, Claude remplit sa fiche CRM et te sort un document de lancement prêt.

---

### 💌 my-pitch
**Ce que ça fait dans Claude Code :** Génère des messages de prospection à froid personnalisés. Il lit les infos de ta cible et rédige un DM ou email adapté à son secteur avec une accroche pertinente et une proposition claire.

**Exemple :** Tu veux prospecter des agences de voyage. Claude rédige un message personnalisé pour chaque prospect, adapté à son contexte.

---

---

## 🕵️ Veille & Intelligence concurrentielle

Pour analyser tes concurrents sur toutes les plateformes.

---

### 🏢 competitor-research
**Ce que ça fait dans Claude Code :** Part de ton secteur, fait des recherches web, trouve 10 concurrents, récupère leurs logos, sites, réseaux sociaux et leurs IDs Facebook Ads, puis remplit un tableau Airtable complet — tout seul.

**Exemple :** Tu lui dis *"agences de voyage Japon B2B"*. Il te construit un tableau avec 10 concurrents, leurs liens, leurs pages Facebook Ads, prêts à être analysés ou scrapés.

---

### 📊 competitor-analyst
**Ce que ça fait dans Claude Code :** Analyse les contenus de tes concurrents et compare avec les tiens. Il détecte les écarts : ce qu'ils font que tu ne fais pas, les hooks qui marchent chez eux, les sujets qui performent.

**Exemple :** Il analyse 100 vidéos d'un concurrent et te dit : *"leurs vidéos qui commencent par une question font 3x plus de vues. Toi tu ne l'as jamais fait."*

---

### 📊 youtube-competitor-analysis
**Ce que ça fait dans Claude Code :** Scrape les chaînes YouTube de tes concurrents, détecte leurs vidéos qui ont surperformé (2x+ leur moyenne), récupère les 30 premières secondes de chaque transcript, et range tout dans Supabase + Airtable.

**Exemple :** Tu veux savoir quelles vidéos d'un concurrent cartonnent. Claude scrape sa chaîne et te sort les 10 vidéos outliers avec l'accroche exacte de chacune.

---

---

## 🎬 Contenu & Vidéo

Pour créer, analyser et publier du contenu vidéo.

---

### 📅 daily-content-researcher
**Ce que ça fait dans Claude Code :** Scrape en direct X, Reddit, GitHub Trending et les news, lit chaque résultat, l'évalue selon tes critères (filmable ? intéressant pour ton audience ?), et te sort un Top 10 des sujets à filmer aujourd'hui — sans répéter ce qu'il t'a déjà proposé hier.

**Exemple :** Chaque matin : *"Voici 10 sujets chauds du moment adaptés à ton audience, classés par potentiel viral."*

---

### 💡 content-ideator
**Ce que ça fait dans Claude Code :** Prend une idée dans ta liste Airtable, fait une recherche approfondie sur le sujet, et la transforme en 5 angles de vidéos différents adaptés à ton audience.

**Exemple :** Idée de base : *"erreurs au Japon"*. Il te génère : version choc, conseil pratique, histoire vraie, liste, débat — 5 vidéos différentes d'une seule idée.

---

### ✍️ content-scripter
**Ce que ça fait dans Claude Code :** Écrit les scripts de tes vidéos. Il lit ton style, tes références de hooks qui marchent, et produit un script complet avec accroche, développement et call-to-action.

**Exemple :** Tu lui donnes *"pourquoi voyager au Japon en automne"*. Il te sort un script de 60 secondes avec l'accroche, les 3 points clés, et le CTA final.

---

### 📈 content-analyst
**Ce que ça fait dans Claude Code :** Analyse tes propres vidéos publiées et te fait un rapport hebdomadaire rapide : quels hooks ont marché, quels formats performent, par plateforme.

**Exemple :** *"Tes Reels avec une question en accroche ont fait +40% de vues cette semaine."*

---

### 🔬 shortform-analysis
**Ce que ça fait dans Claude Code :** Version ultra-complète de `content-analyst` — 12 sections d'analyse. Il plonge dans toutes tes données et génère même un brief pour ton scripteur.

**Exemple :** À faire une fois par mois pour une vue complète et détaillée de ce qui marche vraiment dans ton contenu.

---

### 🔬 analyze-content
**Ce que ça fait dans Claude Code :** Traite des vidéos en masse : les télécharge, les transcrit avec Whisper, extrait les hooks, les analyse visuellement avec Gemini, et enregistre tout dans Supabase + Airtable pour construire une base de données de contenu.

**Exemple :** Tu veux analyser 50 vidéos de concurrents d'un coup. Claude les transcrit toutes, extrait les hooks, et les range dans ta base de données.

---

### 🔁 repurpose
**Ce que ça fait dans Claude Code :** Prend un seul contenu (vidéo, article, newsletter) et le transforme en plusieurs formats adaptés à chaque plateforme, avec le ton et la longueur ajustés.

**Exemple :** Une vidéo YouTube de 10 minutes devient : un fil Twitter, un post LinkedIn, une caption Instagram, et une newsletter — en une seule commande.

---

### 📥 video-downloader
**Ce que ça fait dans Claude Code :** Télécharge des vidéos depuis YouTube, TikTok, Instagram, Twitter. Utilisé en amont de `video-transcriber` ou `analyze-content`.

**Exemple :** Tu donnes un lien TikTok d'un concurrent. Claude télécharge la vidéo sur ton ordi pour pouvoir la traiter ensuite.

---

### 📝 video-transcriber
**Ce que ça fait dans Claude Code :** Transforme n'importe quel fichier vidéo local en texte complet grâce à Whisper.

**Exemple :** Une interview de 20 minutes devient un texte intégral en quelques secondes, prêt à être analysé ou réutilisé.

---

### 🔎 video-analyzer
**Ce que ça fait dans Claude Code :** Regarde une vidéo (URL ou fichier local) et produit une analyse stratégique complète : durée de l'accroche, structure narrative, rythme, placement du CTA, style visuel.

**Exemple :** Tu donnes une vidéo d'un concurrent qui a fait 2M de vues. Claude te dit : *"accroche de 2 secondes avec choc visuel, structure Problème-Solution, CTA à 1min15."*

---

### 📤 post-content
**Ce que ça fait dans Claude Code :** Gère la publication d'une vidéo sur toutes tes plateformes en une seule fois. Il transcrit, écrit les captions dans ton style, te montre un aperçu pour validation, puis publie sur Instagram, TikTok, YouTube, Twitter, Threads, LinkedIn — et archive dans Dropbox.

**Exemple :** Tu as une vidéo prête. Claude écrit 6 captions adaptées à chaque plateforme, tu valides, il publie partout.

---

### 🎞️ post-record
**Ce que ça fait dans Claude Code :** Gère tout ce qui se passe juste après que tu as filmé. Il scan ton dossier OBS, identifie les vidéos brutes, les associe aux bonnes fiches Airtable, les uploade sur Dropbox, et met le statut à "En montage".

**Exemple :** Tu finis une session de tournage avec 3 vidéos. Tu lances `/post-record`, tout est rangé et ton pipeline est mis à jour automatiquement.

---

### ✂️ remotion-editor
**Ce que ça fait dans Claude Code :** Monte tes vidéos par le code sans que tu ouvres un logiciel de montage. Il ajoute des sous-titres animés, insère du b-roll, applique des zooms, et rend la vidéo finale.

**Exemple :** Tu as une vidéo de toi qui parle. Claude ajoute les sous-titres, insère des captures d'écran au bon moment, et te livre la vidéo montée.

---

---

## 📱 Mobile & Notifications

Pour rester connecté à Claude depuis ton téléphone.

---

### 📱 telegram *(skill créé custom)*
**Ce que ça fait dans Claude Code :** Pont complet entre Claude Code et ton téléphone via Telegram — dans les deux sens.

**Mode 1 — Notifications (Claude → téléphone) :** N'importe quel skill peut t'envoyer une alerte sur Telegram. Nouveau lead, scraping terminé, briefing du matin — tout arrive sur ton téléphone sans que tu ouvres ton ordi.

**Mode 2 — Bot bidirectionnel (téléphone → Claude) :** Un bot Python (`bot.py`) tourne en arrière-plan sur ton ordi. Tu lui envoies des messages depuis Telegram, il répond avec Claude. Il lit ton `CLAUDE.md` pour connaître ton business et propose des commandes rapides.

**Commandes disponibles depuis ton téléphone :**
- `/brief` → briefing rapide du matin
- `/leads` → résumé des leads du jour
- `/email sujet` → rédige un email
- `/post sujet plateforme` → rédige un post réseaux sociaux
- `/relance infos` → message de relance prospect
- Message libre → pose n'importe quelle question à Claude

**Fichiers inclus dans le skill :**
- `bot.py` — le bot Python complet
- `requirements.txt` — dépendances à installer
- `.env.example` — template de configuration

**Installation en 3 étapes :**
1. `pip install -r requirements.txt`
2. Copier `.env.example` → `.env` et remplir les 3 clés (Telegram token, Chat ID, Anthropic API key)
3. `python3 bot.py` pour démarrer

---

---

## 🖼️ Images & Visuels

Pour créer et retoucher des images avec l'IA.

---

### 🖼️ nano-banana
**Ce que ça fait dans Claude Code :** Permet à Claude de piloter l'outil de génération d'images Nano Banana (basé sur Gemini). Il fouille dans une bibliothèque de 6000 prompts testés, te propose les 3 meilleurs pour ta demande, tu choisis, et il lance la génération + te livre l'image — sans que tu ouvres un terminal.

**Exemple :** Tu dis *"photo produit de mon t-shirt sur fond blanc"*. Claude cherche le meilleur prompt dans la bibliothèque, lance la commande, et te sort l'image finale. La bibliothèque contient 269 prompts spécialement dédiés aux photos e-commerce.
