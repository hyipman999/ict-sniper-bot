# ICT SNIPER BOT — Telegram

Bot Telegram de signaux trading ICT pour XAUUSD (Gold) et BTCUSD (Bitcoin).

## Architecture

```
bot.py               → Bot Telegram (menu, licence, flow, commandes admin)
signal_engine.py     → Analyse ICT via API Anthropic (60 bougies M1)
prices.py            → Données marché via Twelve Data (prix + M1 candles)
db.py                → Redis : licences, compteur 10/jour, historique
config.py            → Configuration centralisée
generate_licenses.py → Pré-génération de clés licence
Dockerfile           → Container pour Railway
railway.toml         → Config Railway
```

## Flow d'un signal

```
Utilisateur         Bot Telegram         Twelve Data         Claude Sonnet
    |                    |                    |                    |
    |-- Signal GOLD ---->|                    |                    |
    |-- Capital: $2300 ->|                    |                    |
    |                    |-- prix + 60 M1 --->|                    |
    |                    |<-- OHLCV data -----|                    |
    |                    |-- candles + prix ---------------------->|
    |                    |<-- JSON signal (SL, TP, direction) -----|
    |                    |-- recalcul lot --->|                    |
    |<-- Entry/TP/SL/Lot-|                    |                    |
```

---

## Déploiement Railway (pas-à-pas)

### Étape 1 — Créer les comptes et clés

1. **Bot Telegram** :
   - Ouvre Telegram → cherche `@BotFather`
   - Envoie `/newbot` → choisis un nom → copie le token

2. **Twelve Data** :
   - Inscris-toi sur https://twelvedata.com/register
   - Copie ta clé API depuis le dashboard

3. **Anthropic** :
   - Va sur https://console.anthropic.com
   - **REVOQUE ta clé actuelle** (celle partagée dans le chat)
   - Crée une nouvelle clé → copie-la

4. **Ton Telegram ID** :
   - Ouvre Telegram → cherche `@userinfobot`
   - Envoie `/start` → il te donne ton ID numérique

### Étape 2 — Préparer le repo GitHub

```bash
# Dézippe le projet
unzip ict-sniper-bot.zip
cd ict-sniper-bot

# Init git
git init
git add .
git commit -m "ICT Sniper Bot"

# Push sur GitHub (créer le repo d'abord sur github.com)
git remote add origin https://github.com/TON-USER/ict-sniper-bot.git
git branch -M main
git push -u origin main
```

### Étape 3 — Déployer sur Railway

1. Va sur https://railway.com → "New Project"
2. "Deploy from GitHub repo" → sélectionne `ict-sniper-bot`
3. Railway détecte le Dockerfile automatiquement

### Étape 4 — Ajouter Redis

1. Dans ton projet Railway → "New" → "Database" → **Redis**
2. Redis se connecte automatiquement avec la variable `REDIS_URL`

### Étape 5 — Variables d'environnement

Dans Railway → ton service → "Variables" → ajoute :

```
TELEGRAM_BOT_TOKEN=ton_token_botfather
ANTHROPIC_API_KEY=sk-ant-ta-nouvelle-clé
TWELVE_DATA_API_KEY=ta_clé_twelve_data
ADMIN_TELEGRAM_IDS=ton_telegram_id
REDIS_URL=${{Redis.REDIS_URL}}
```

> `${{Redis.REDIS_URL}}` est une variable Railway qui pointe auto vers ton Redis.

### Étape 6 — Générer les licences

Une fois le bot lancé, envoie-lui dans Telegram :
```
/gen_licenses 200
```
Il te renvoie un fichier `licenses.txt` avec 200 clés prêtes à distribuer.

### Étape 7 — Tester

1. Envoie `/start` au bot
2. Colle une licence
3. Clique Signal GOLD
4. Entre `1000`
5. Tu reçois ton signal ICT

---

## Commandes Telegram

| Commande | Description |
|----------|-------------|
| `/start` | Activer licence ou ouvrir le menu |
| `/help` | Aide |
| `/status` | Signaux restants aujourd'hui |
| `/gen_licenses N` | (Admin) Générer N licences → fichier .txt |

## Coûts estimés

| Service | Coût par signal | 50 users × 10/jour |
|---------|----------------|---------------------|
| Twelve Data | 2 crédits | Free tier OK |
| Claude Sonnet | ~$0.005 | ~$2.50/jour |
| Redis (Railway) | — | Inclus ~$5/mois |
| Railway | — | ~$5/mois (Starter) |
| **Total mensuel** | | **~$85/mois** |

## Sécurité

- Les clés API sont dans les variables Railway, jamais dans le code
- Le lot est recalculé côté serveur (pas confiance aveugle à Claude)
- Le RR est validé (min 1.5) avant envoi
- Licences one-to-one (1 licence = 1 user Telegram)
- Compteur de signaux auto-expire après 25h
