# KuroAI

API unifiée pour plusieurs fournisseurs de modèles d’IA. Le projet fournit l’authentification, les organisations, les projets et les clés API.

## Démarrage

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Documentation OpenAPI: `http://localhost:8000/docs`  
Health check: `http://localhost:8000/api/v1/health`

## Base de données

```powershell
docker compose exec api alembic upgrade head
```

## Authentification

1. `POST /api/v1/auth/register` crée un compte.
2. `POST /api/v1/auth/login` reçoit `username` (email) et `password`, puis retourne un JWT.
3. Envoyer `Authorization: Bearer <access_token>` aux routes protégées.

Une clé API est retournée en clair uniquement par `POST /api/v1/api-keys`. KuroAI ne stocke ensuite que son hash SHA-256. Les clés API sont associées à un projet.

## Routage multi-providers

`POST /api/v1/chat/completions` accepte un payload compatible OpenAI et sélectionne automatiquement le provider à partir de `model`. Les credentials se configurent avec `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` et `GEMINI_API_KEY`; ils ne sont jamais inclus dans le code.

Les modèles actifs sont exposés par `GET /api/v1/models`. La réponse de chat reste au format `chat.completion` pour tous les providers.

## SDK

Les clients Python et TypeScript sont disponibles dans `sdk/kuro-python` et `sdk/kuro-js`. Ils ne sont pas encore publiés sur PyPI ou npm. Depuis la racine du dépôt :

```bash
python -m pip install ./sdk/kuro-python
npm install ./sdk/kuro-js
```

Consulter les README de chaque SDK pour les exemples, le streaming et les prérequis de publication. Les embeddings OpenAI sont associés à un projet, vérifient une règle de prix d’entrée en FCFA par million de tokens, contrôlent le solde puis enregistrent l’usage et débitent le wallet. Les providers qui ne prennent pas en charge les embeddings les refusent.

## Usage et facturation

Après chaque appel de chat, KuroAI enregistre les tokens, la latence, le statut et les coûts dans `usage_logs`, y compris lorsqu’un provider échoue. Les appels authentifiés par clé API sont automatiquement associés à leur projet.

- `GET /api/v1/usage?page=1&page_size=50`
- `GET /api/v1/usage/summary`
- `GET /api/v1/projects/{id}/analytics`

Le multiplicateur de facturation client est configurable avec `CUSTOMER_PRICE_MULTIPLIER`.

## Wallet FCFA

Chaque organisation possède automatiquement un wallet en FCFA. Les routes disponibles sont :

- `GET /api/v1/wallet`
- `GET /api/v1/wallet/summary`
- `GET /api/v1/wallet/transactions?page=1&page_size=50`
- `POST /api/v1/wallet/debit`
- `POST /api/v1/wallet/mobile-money/initiate`
- `POST /api/v1/wallet/mobile-money/webhook`

Les intégrations MTN MoMo, Moov Money et Orange Money ne sont pas encore des paiements opérateurs en production. Les appels réels aux APIs opérateurs, leurs credentials et leurs signatures webhook restent à intégrer.

## Tests

```powershell
pytest
ruff check .
```
