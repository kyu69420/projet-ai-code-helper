# Rapport de projet — Autonomous Code Helper (Code Helper)

**Application web d’assistance au développement avec agent local et chat IA optionnel**

| Champ | Valeur |
|--------|--------|
| **Projet** | Autonomous Code Helper / Code Helper |
| **Type** | Prototype applicatif full-stack (React + FastAPI) |
| **Auteur / équipe** | Projet personnel / académique |
| **Date** | Mai 2026 |
| **Version documentée** | État actuel du dépôt `my-app` |

---

## Résumé exécutif

**Autonomous Code Helper** est une application web conçue pour accompagner les développeurs dans la correction rapide de fragments de code et, de manière optionnelle, dans des échanges conversationnels assistés par un grand modèle de langage (LLM). Le système repose sur une architecture en deux couches : une interface utilisateur réactive développée avec **React 19** et **Vite 8**, et un serveur **FastAPI** en Python qui orchestre soit un **moteur de correction déterministe** (règles et motifs sur Python et JavaScript), soit un **flux de chat compatible OpenAI** lorsque une clé API est configurée.

L’objectif pédagogique et technique du projet est de démontrer les composantes d’un assistant de code « autonome » : extraction de code à partir de textes mixtes, journalisation simulée d’outils (PatchEngine, TestRunner), streaming de réponses, persistance locale de l’historique, et contrat API structuré entre frontend et backend. Le rapport décrit le contexte, les choix d’architecture, le fonctionnement détaillé, les limites actuelles et une feuille de route réaliste vers une solution de production.

**Mots-clés :** assistant de code, FastAPI, React, correction automatique, streaming NDJSON, LLM OpenAI-compatible, prototype full-stack.

---

## Table des matières

1. Introduction et contexte  
2. Problématique et objectifs  
3. Périmètre fonctionnel  
4. Architecture du système  
5. Moteur agent et logique de correction  
6. Intégration LLM (chat conversationnel)  
7. Interface utilisateur  
8. Contrat API et flux de données  
9. Stack technique et déploiement local  
10. Qualité, limites et risques  
11. Perspectives et feuille de route  
12. Conclusion  
13. Annexes  

---

## 1. Introduction et contexte

### 1.1 Genèse du projet

Les environnements de développement modernes intègrent de plus en plus des assistants capables de proposer des corrections, d’expliquer des erreurs ou de planifier des tâches sur un dépôt de code. Ces outils s’appuient généralement sur des modèles de langage volumineux et sur une orchestration d’« outils » (recherche dans les fichiers, exécution de tests, application de patchs). Le projet **Autonomous Code Helper** s’inscrit dans cette lignée tout en adoptant une approche **progressive** : une première version opérationnelle sans dépendance obligatoire à un LLM, complétée par une couche conversationnelle activable via variables d’environnement.

Le dépôt `my-app` matérialise une application structurée comme un produit réel : séparation frontend / backend, documentation (`README.md`, `docs/ARCHITECTURE.md`, cahier des charges), scripts de build et livrables de présentation (démo vidéo, plan de soutenance 15 minutes).

### 1.2 Public cible

| Profil | Attente |
|--------|---------|
| Développeur débutant ou en formation | Corriger rapidement des snippets Python/JS, comprendre les changements proposés |
| Développeur expérimenté | Tester un flux API, évaluer l’extensibilité vers des outils réels |
| Évaluateur / jury | Vérifier la couverture des exigences (UI, API, agent, documentation) |

### 1.3 Positionnement

Contrairement à un simple correcteur en ligne, l’application présente une **expérience agentique** : panneau d’activité des outils, comparaison avant/après du code, liste des modifications, mémoire de session et statistiques. La correction reste toutefois **conservative** : seules des transformations jugées sûres par des règles explicites sont appliquées ; en l’absence de motif reconnu, l’utilisateur est invité à fournir le message d’erreur complet.

---

## 2. Problématique et objectifs

### 2.1 Problématique

Lors de l’apprentissage ou du débogage rapide, un développeur dispose souvent d’un **extrait de code** et d’un **message d’erreur** (console navigateur, traceback Python), mais peu de temps pour restructurer manuellement la syntaxe (anciennes formes `print`, `except` Python 2, assignation dans une condition JavaScript, etc.). Les assistants génériques peuvent halluciner des correctifs ; un moteur local à règles offre, pour des cas fréquents, une réponse **prévisible et traçable**.

Par ailleurs, le même canal de communication (chat) doit pouvoir accueillir des **questions générales** lorsqu’un LLM est configuré, sans forcer l’utilisateur à quitter l’application.

### 2.2 Objectifs principaux

1. **Corriger** des extraits Python ou JavaScript à partir de la tâche et/ou d’une zone code dédiée.  
2. **Exposer** une API HTTP documentée (`/health`, `/api/agent/run`, `/api/agent/run/stream`).  
3. **Fournir** une interface obligatoire : chat, panneaux latéraux, thèmes, exemples rapides, import de fichiers.  
4. **Streamer** les réponses textuelles pour une perception de réactivité (NDJSON).  
5. **Supporter** optionnellement un LLM compatible OpenAI (cloud, LM Studio, proxy local).

### 2.3 Objectifs secondaires

- Supports de démonstration et de soutenance (`docs/VIDEO_DEMO_SCRIPT.md`, `docs/PRESENTATION_15_MIN.md`).  
- Scaffolding pour une évolution multi-outils (CodeSearch, PlanBuilder) déjà modélisé dans le code agent.  
- Persistance navigateur (historique messages, thème clair/sombre, couleur d’accent).

---

## 3. Périmètre fonctionnel

### 3.1 Fonctionnalités implémentées

**Saisie et envoi**

- Champ message (tâche, erreur, question) et zone code ; envoi si au moins l’un des deux est renseigné.  
- Message par défaut « Corrige ce code. » si seul le code est fourni.  
- Exemples en un clic (Python `print` ancien style, JS `if` / `console.log`, ReferenceError, `except` Python 2).  
- Import de fichiers (extensions : `.py`, `.js`, `.ts`, `.jsx`, `.tsx`, `.txt`, `.json`, `.css`, `.html`, `.md`, `.csv`).

**Traitement backend**

- Fusion intelligente tâche + code : blocs Markdown, paramètre `code`, heuristiques sur lignes assimilables au code.  
- Chemin **fix_code** : application de règles, retour `original_code`, `fixed_code`, `changes`, `tool_logs`.  
- Chemin **need_code** : invitation à coller du code si rien n’est extractible.  
- Chemin **chat** local : réponses courtes pour salutations sans snippet.  
- Chemin **chat_llm** : si `OPENAI_API_KEY` est définie et qu’aucun code n’est détecté, streaming des tokens du modèle.

**Interface**

- Affichage progressif du texte assistant via `fetch` + lecture du flux NDJSON.  
- Panneau activité outils, avant/après avec copie, liste des modifications, mémoire (sessions récentes), statistiques.  
- Indicateur de disponibilité API et état LLM (`/health`).  
- Thèmes clair/sombre et accents (violet, turquoise, corail) ; stockage `localStorage`.  
- Action « Effacer l’historique ».

### 3.2 Hors périmètre (version actuelle)

| Élément | Statut |
|---------|--------|
| Exécution réelle de tests (pytest, jest) | Non — TestRunner statique / métadonnées |
| Recherche dans un dépôt (CodeSearch) | Non — catalogue déclaratif uniquement |
| Édition de fichiers sur disque | Non |
| Authentification, quotas, rate limiting | Non |
| Base de données serveur, sync multi-appareils | Non |
| Plan multi-étapes affiché selon intent debug/feature | Partiel — scaffolding non branché sur `run()` |

### 3.3 Écart documentation / code

Le README initial et `docs/ARCHITECTURE.md` décrivent une classification d’intention (`debug`, `feature`, `refactor`, `analyze`) et un plan généré dynamiquement. Dans l’implémentation actuelle de `AutonomousCodeAgent.run()`, le chemin nominal fixe **`goal = "fix_code"`** avec **`plan = []`**. Les méthodes `_infer_goal`, `_build_plan` et `_select_tools` préparent une évolution future. Ce rapport reflète le **comportement effectif** du code au moment de la rédaction.

---

## 4. Architecture du système

### 4.1 Vue d’ensemble

L’application suit une architecture **client-serveur** classique :

```
┌─────────────────────────────────────────────────────────────┐
│  Navigateur (React 19 + Vite)                               │
│  • Chat, saisie code, panneaux latéraux                     │
│  • localStorage (messages, thème)                           │
│  • fetch → POST /api/agent/run/stream (NDJSON)              │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP (CORS localhost:5173)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Backend FastAPI (Python, port 8000)                        │
│  • run_orchestrator : routage fix_code vs LLM vs need_input │
│  • AutonomousCodeAgent (agent_model.py)                     │
│  • stream_chat_completion (llm_chat.py) si clé API          │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 Modules principaux

| Module | Fichier | Rôle |
|--------|---------|------|
| UI | `src/App.jsx`, `App.css` | Interaction, streaming, persistance locale |
| Point d’entrée UI | `src/main.jsx` | Montage React |
| API | `backend/server.py` | Routes, CORS, orchestration, générateur NDJSON |
| Agent | `backend/agent_model.py` | Extraction, correction, format de réponse |
| Chat LLM | `backend/llm_chat.py` | Client HTTP streaming OpenAI-compatible |
| Build frontend | `vite.config.js` | Bundling production → `dist/` |

### 4.3 Principes de conception

- **Séparation des responsabilités** : la logique métier reste côté Python ; le frontend se limite à la présentation et à l’assemblage des payloads conversationnels (`toConversationApiPayload`).  
- **Contrat JSON stable** : champs `goal`, `plan`, `tool_logs`, `tools_used`, `result_summary`, `response_text`, `original_code`, `fixed_code`, `changes`.  
- **Dégradation gracieuse** : si le backend est injoignable, message explicite invitant à lancer `python backend/server.py`.  
- **Extensibilité** : ajout du LLM sans casser le chemin de correction locale (priorité au code détecté).

---

## 5. Moteur agent et logique de correction

### 5.1 Classe AutonomousCodeAgent

Le cœur métier est implémenté dans `backend/agent_model.py`. La classe maintient un **catalogue d’outils** (`CodeSearch`, `PlanBuilder`, `PatchEngine`, `TestRunner`) sous forme de métadonnées ; seuls **PatchEngine** et **TestRunner** sont référencés dans `tools_used` sur le chemin de correction actuel.

### 5.2 Extraction du code

Ordre de priorité pour `_merge_code_inputs` :

1. Premier bloc de code dans une clôture Markdown ` ``` `  
2. Chaîne fournie dans le champ `code` de la requête  
3. Lignes de la tâche ressemblant au code (mots-clés `def`, `import`, `console.`, indentation, etc.)  
4. Bloc contigu maximisant le ratio de lignes « code-like »

Cette chaîne permet à l’utilisateur de coller une erreur **et** le snippet dans un seul champ, ou d’utiliser la zone code séparée.

### 5.3 Détection de langage

Des heuristiques distinguent JavaScript et Python (`_snippet_looks_like_javascript`, `_snippet_looks_like_python`) pour éviter d’appliquer des règles Python (deux-points en fin de ligne de contrôle) sur du JS contenant `if (`.

### 5.4 Règles de correction (exemples)

**Communes**

- Normalisation des tabulations en espaces.  
- Suppression des espaces en fin de ligne.

**JavaScript**

- Point-virgules sur déclarations `const` / `let` / `var` évidentes.  
- `if (x = y)` → `if (x === y)` (assignation accidentelle en condition).  
- `==` → `===` (égalité stricte).  
- `console.log foo` → `console.log(foo)`.  
- Si la tâche contient `ReferenceError: ident is not defined`, tentative de `console.log("ident")` pour un appel littéral non défini.

**Python**

- Deux-points manquants sur lignes `def`, `if`, `for`, etc. (hors lignes à allure JS).  
- `except Exception, e:` → `except Exception as e:`.  
- `print hello` → `print(hello)` (forme fonction Python 3).  
- Contexte `NameError: name 'x' is not defined` → guillemets dans `print("x")` si applicable.

### 5.5 Journalisation et transparence

Chaque modification alimente la liste `changes` (notes textuelles). Les `tool_logs` décrivent l’action de PatchEngine et la vérification statique de TestRunner. Si aucune règle ne s’applique, le message assistant encourage à fournir l’erreur complète — comportement **honnête** plutôt qu’une modification spéculative.

---

## 6. Intégration LLM (chat conversationnel)

### 6.1 Activation

Variables d’environnement (documentées dans le README) :

- `OPENAI_API_KEY` — obligatoire pour activer le LLM  
- `OPENAI_BASE_URL` ou `OPENAI_API_BASE` — endpoint compatible (défaut : `https://api.openai.com`)  
- `OPENAI_CHAT_MODEL` — défaut `gpt-4o-mini`

La route `GET /health` renvoie `llm_configured` et `llm_model` pour que l’interface affiche l’état.

### 6.2 Comportement du module llm_chat.py

- Prompt système en français, ton factuel, rappel de ne pas simuler d’actions hors chat.  
- Historique tronqué à ~56 000 caractères (`clip_messages`).  
- Appel `POST {base}/v1/chat/completions` avec `stream: true` via **httpx**.  
- Parsing des lignes SSE `data: {...}` et extraction des deltas `content`.

### 6.3 Routage dans server.py

La fonction `run_orchestrator` applique la règle :

1. Si du **code extractible** existe → `agent.run()` (correction locale, prioritaire).  
2. Sinon, si **LLM activé** → préparation `chat_llm_pending` avec historique `messages`.  
3. Sinon, tâche textuelle seule → nouvel essai agent ou `need_input`.

Le endpoint stream émet des événements `{"type":"text","content":"..."}` puis `{"type":"complete","payload":{...}}`. Pour le LLM, les deltas sont **réels** ; pour la correction locale, le texte est découpé mot à mot avec un délai simulé (~22 ms) pour homogénéiser l’expérience utilisateur.

---

## 7. Interface utilisateur

### 7.1 Structure de l’écran

L’interface (`src/App.jsx`) organise :

- **Zone principale** : fil de chat avec défilement automatique, indicateur de chargement (« … »), badges d’état API/LLM.  
- **Zone de saisie** : message, textarea code, boutons envoyer / effacer / importer.  
- **Panneau latéral** : logs outils (tronqués à l’affichage), comparaison code source vs corrigé, boutons copier, modifications, mémoire, compteurs.

### 7.2 Expérience utilisateur

- **Exemples rapides** : réduisent la friction pour une démo ou un premier test.  
- **Thèmes** : `data-theme` et `data-accent` sur `document.documentElement`, persistés.  
- **Toasts** : retour visuel sur actions (copie réussie, etc.).  
- **Accessibilité** : `aria-label` sur champs clés, input fichier masqué visuellement (`.sr-only`).

### 7.3 Persistance côté client

Clés `localStorage` :

- `code-helper-messages-v1` — historique du chat  
- `code-helper-theme` — `light` / `dark`  
- `code-helper-accent` — `violet`, `turquoise`, `corail`

Aucune synchronisation serveur : la confidentialité des snippets reste locale tant que l’utilisateur n’envoie pas de requête au backend (et, le cas échéant, au fournisseur LLM).

---

## 8. Contrat API et flux de données

### 8.1 Endpoints

| Méthode | Chemin | Description |
|---------|--------|-------------|
| GET | `/health` | Santé + `llm_configured`, `llm_model` |
| POST | `/api/agent/run` | Réponse JSON complète (y compris LLM non streamé) |
| POST | `/api/agent/run/stream` | Flux NDJSON |

### 8.2 Corps de requête (AgentRequest)

```json
{
  "task": "ReferenceError: hello is not defined",
  "code": "console.log(hello)",
  "messages": [
    { "role": "user", "content": "Bonjour" },
    { "role": "assistant", "content": "Bonjour !" }
  ]
}
```

Limites Pydantic : `task` ≤ 4000 caractères, `code` ≤ 200 000 caractères, tours de chat ≤ 48 000 caractères chacun.

### 8.3 Exemple de réponse (correction)

```json
{
  "goal": "fix_code",
  "plan": [],
  "tool_logs": [
    { "type": "tool", "title": "PatchEngine", "details": "..." },
    { "type": "tool", "title": "TestRunner (statique)", "details": "..." }
  ],
  "tools_used": ["PatchEngine", "TestRunner"],
  "result_summary": "Code mis à jour avec des corrections automatiques prudentes.",
  "response_text": "Voici la proposition de code...",
  "original_code": "console.log(hello)",
  "fixed_code": "console.log(\"hello\")",
  "changes": ["Quoted undefined identifier `hello` in console.log()."]
}
```

### 8.4 Séquence type (streaming)

1. L’utilisateur valide message et/ou code.  
2. Le frontend ajoute le message utilisateur et une bulle assistant vide.  
3. `fetch(STREAM_URL)` lit le corps en streaming, parse ligne par ligne le JSON.  
4. Événements `text` : concaténation dans la dernière bulle assistant.  
5. Événement `complete` : mise à jour des panneaux (`tool_logs`, `changes`, codes, mémoire, stats).  

CORS autorise `http://localhost:5173` et `http://127.0.0.1:5173`.

---

## 9. Stack technique et déploiement local

### 9.1 Technologies

| Couche | Choix | Justification |
|--------|-------|---------------|
| UI | React 19, Vite 8 | Écosystème mature, HMR rapide, build optimisé |
| API | FastAPI, Uvicorn | Typage Pydantic, async, documentation OpenAPI implicite |
| HTTP client LLM | httpx | Streaming async natif |
| Qualité JS | ESLint 10 | Règles hooks React |

**Dépendances Python** (`requirements.txt`) : `fastapi`, `uvicorn`, `httpx`.

### 9.2 Commandes de lancement

**Frontend**

```bash
npm install
npm run dev
```

URL : http://localhost:5173

**Backend**

```bash
python -m pip install -r requirements.txt
python backend/server.py
```

URL : http://127.0.0.1:8000

**Option LLM (Windows)**

```bat
set OPENAI_API_KEY=votre_cle
set OPENAI_CHAT_MODEL=gpt-4o-mini
python backend/server.py
```

### 9.3 Build production

`npm run build` produit les assets statiques dans `dist/`, servables par tout hébergeur de fichiers ; le backend reste un processus Python distinct (pas de monolithe intégré dans cette version).

---

## 10. Qualité, limites et risques

### 10.1 Points forts

- Réponses **déterministes** et **explicables** sur le chemin correction.  
- Architecture claire, documentée, adaptée à une soutenance ou une revue de code.  
- Double mode (local + LLM) avec priorité intelligente au code.  
- UX soignée : streaming, thèmes, exemples, indicateurs de santé API.

### 10.2 Limites techniques

| Limite | Impact |
|--------|--------|
| Règles par motifs | Faux négatifs fréquents sur code non couvert |
| Pas d’AST complet | Risque de transformations inadaptées sur cas ambigus |
| Outils simulés | Pas de valeur sur un vrai dépôt multi-fichiers |
| Pas d’auth | Usage local uniquement ; exposition réseau déconseillée |
| Historique LLM tronqué | Perte de contexte sur longues sessions |

### 10.3 Risques

- **Confidentialité** : envoi de code vers un LLM tiers si clé cloud utilisée.  
- **Dépendance réseau** : échec du chat si API indisponible.  
- **Dette documentaire** : README partiellement obsolète sur l’absence de LLM — à harmoniser avec `CAHIER_DES_CHARGES.md`.

### 10.4 Critères d’acceptation (rappel)

1. Snippet `print hello` (Python) → `print(...)` lorsque les règles s’appliquent.  
2. JS avec `if (x = 5)` ou `console.log hello` → corrections ou message « aucun correctif » cohérent.  
3. Sans code extractible → `need_code` sans erreur 500.  
4. Après flux stream, UI alignée sur le `payload` final.  
5. `GET /health` → `{"status":"ok",...}`.

---

## 11. Perspectives et feuille de route

### 11.1 Court terme

- Brancher `_infer_goal` et `_build_plan` sur `run()` pour réafficher un plan selon l’intention.  
- Score de confiance par règle appliquée ; désactivation si confiance faible.  
- Identifiants de requête et corrélation dans les logs outils.

### 11.2 Moyen terme

- Connecteurs réels : recherche ripgrep / index symboles, exécution pytest/jest en sandbox.  
- Génération de patchs unified diff sur fichiers.  
- Tests automatisés (pytest backend, tests composants React).

### 11.3 Long terme

- Persistance PostgreSQL ou Redis pour sessions et mémoire longue.  
- Authentification OAuth, quotas par utilisateur.  
- Observabilité (OpenTelemetry), déploiement conteneurisé (Docker Compose).  
- Espaces équipe et politiques de rétention des snippets.

---

## 12. Conclusion

Le projet **Autonomous Code Helper** démontre la mise en œuvre d’un **assistant de code full-stack** combinant une interface moderne et un backend structuré. La valeur immédiate réside dans la **correction locale traçable** de snippets Python et JavaScript fréquemment rencontrés en formation, complétée par un **chat IA optionnel** lorsque les prérequis réseau et contractuels sont réunis.

Les fondations (contrat API, streaming, modularité agent / LLM, documentation) sont suffisantes pour une évolution vers un produit plus ambitieux, à condition d’investir dans des **exécuteurs d’outils réels**, la **sécurité** et la **qualité** (tests, analyse syntaxique robuste). Pour un contexte académique ou de portfolio, le livrable actuel illustre de manière convaincante la chaîne complète : de la saisie utilisateur à la réponse structurée, en passant par l’orchestration et la transparence des actions de l’agent.

---

## 13. Annexes

### Annexe A — Structure du dépôt

```text
my-app/
  backend/
    agent_model.py      # Moteur de correction
    llm_chat.py         # Client LLM streaming
    server.py           # API FastAPI
  src/
    App.jsx             # Interface principale
    App.css
    main.jsx
    index.css
  docs/
    ARCHITECTURE.md
    CAHIER_DES_CHARGES.md
    RAPPORT_PROJET.md   # Ce document
    PRESENTATION_15_MIN.md
    VIDEO_DEMO_SCRIPT.md
  scripts/
    md_to_docx.py
  requirements.txt
  package.json
  README.md
```

### Annexe B — Scénario de démonstration recommandé

1. Démarrer backend et frontend ; vérifier le voyant API vert sur `/health`.  
2. Exemple « JS + ReferenceError » : montrer le streaming, les `changes`, la copie du code corrigé.  
3. Exemple Python `except` ancien style : illustrer la migration de syntaxe.  
4. (Optionnel) Configurer `OPENAI_API_KEY` et poser une question sans code : montrer le flux LLM.  
5. Basculer thème sombre et accent turquoise ; mentionner la persistance au rechargement.

### Annexe C — Références internes

- `README.md` — guide d’installation et API  
- `docs/ARCHITECTURE.md` — description technique  
- `docs/CAHIER_DES_CHARGES.md` — spécifications détaillées  
- `docs/PRESENTATION_15_MIN.md` — plan de soutenance  

---

*Fin du rapport — Autonomous Code Helper — Mai 2026*
