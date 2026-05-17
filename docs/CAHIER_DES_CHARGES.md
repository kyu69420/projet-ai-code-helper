# Cahier des charges — Autonomous Code Helper (Code Helper)

**Référence document** — aligné sur l’état du dépôt (code, README et architecture).

| Champ | Valeur |
|--------|--------|
| **Nom du projet** | Autonomous Code Helper / « Code Helper » |
| **Type** | Application web prototype : aide à la correction de code avec agent local (sans LLM) |
| **Portée décrite** | Version actuelle (React + FastAPI Python) |

---

## 1. Contexte et objectifs

### 1.1 Contexte

Application **full-stack** destinée à illustrer ou prototyper un **assistant de code « autonome »** avec interface obligatoire, orchestration conceptuelle d’outils et retour structuré. Le moteur actuel applique des **corrections déterministes** (règles et motifs) sur des extraits **Python** ou **JavaScript**, **sans appel à un grand modèle de langage** et sans exécution réelle de tests sur le système de fichiers.

### 1.2 Objectifs principaux

- Permettre à l’utilisateur de **soumettre une tâche et/ou du code** et d’obtenir un **code corrigé**, une **liste de changements** et un **texte de réponse** (chat).
- Exposer une **API HTTP** claire pour l’agent.
- Fournir une **interface** : chat, panneau activité outils, comparaison avant/après, mémoire de session, statistiques, thèmes, **streaming** de la réponse texte.

### 1.3 Objectifs secondaires

- Support démo / présentation (voir `docs/ARCHITECTURE.md`, `docs/VIDEO_DEMO_SCRIPT.md`, `docs/PRESENTATION_15_MIN.md`).
- Base évolutive vers LLM et outils réels (recherche, patch fichiers, tests).

---

## 2. Parties prenantes et utilisateurs

| Rôle | Besoin principal |
|------|-------------------|
| **Utilisateur final (développeur)** | Corriger rapidement des snippets, voir avant/après, copier le résultat |
| **Intégrateur / frontend** | Consommer l’API, gérer CORS et URLs locales |
| **Mainteneur produit** | Roadmap LLM, persistance, sécurité |

---

## 3. Périmètre fonctionnel

### 3.1 Dans le périmètre (implémenté)

- Saisie **message / erreur** + **zone code** ; envoi si au moins l’un des deux est renseigné.
- **Import de fichier** (extensions acceptées dans l’UI : `.py`, `.js`, `.ts`, `.jsx`, `.tsx`, `.txt`, `.json`, `.css`, `.html`, `.md`, `.csv`) — contenu concaténé au textarea.
- **Exemples en un clic** (Python ancien style, JS, erreurs typiques).
- Appel **`POST`** en **streaming NDJSON** vers `/api/agent/run/stream` ; affichage progressif du `response_text`.
- À la fin du flux : mise à jour de **tool_logs**, **changes**, **fixed_code**, **original_code**, **mémoire** (sessions récentes), **statistiques**.
- **Persistance navigateur** (localStorage) : messages du chat, thème (clair/sombre), couleur d’accent (violet, turquoise, corail).
- Action **Effacer l’historique** du chat (réinitialisation + suppression clé stockage messages).
- Backend : **`GET /health`** ; **`POST /api/agent/run`** (réponse JSON complète en une fois).
- Agent : fusion tâche + code (bloc Markdown, paramètre `code`, ou lignes assimilées au code dans la tâche) ; chaîne **`_fix_code`** avec journal des modifications ; dictionnaire de réponse structuré pour l’API et l’UI.

### 3.2 Hors périmètre ou non réalisé

- Connexion à un **LLM** externe ou local.
- **Exécution réelle** de recherche dans le projet (CodeSearch) ou de PlanBuilder sur le disque ; **TestRunner** = validation statique / métadonnées simulées — **pas** d’exécution réelle de suite de tests.
- **Authentification**, quotas, limitation de débit (rate limiting).
- **Base de données** serveur ; historique synchronisé multi-appareils.

### 3.3 Écart documentation / comportement effectif

Le README et `docs/ARCHITECTURE.md` évoquent un **plan** selon l’objectif (debug / feature / refactor / analyze), **au moins deux outils** dans un sens large, et une **interaction dynamique** de clarification pour requêtes vagues. Dans le code actuel :

- `AutonomousCodeAgent.run()` fixe **`goal = "fix_code"`** avec **`plan` vide** sur le chemin nominal.
- Les méthodes `_infer_goal`, `_build_plan`, `_select_tools` et le catalogue **CodeSearch / PlanBuilder** servent de **scaffolding** pour une évolution future.
- L’interface actuelle ne met pas en œuvre un flux explicite « requête trop vague → questions de clarification ».

Ce document décrit le **comportement réel** du code ; la documentation marketing / pédagogique peut être mise à jour ultérieurement pour refléter la même vérité.

---

## 4. Spécifications fonctionnelles détaillées

### 4.1 Frontend (`src/App.jsx`, styles associés)

| ID | Exigence | Détail |
|----|----------|--------|
| F1 | Point d’entrée flux | URL : `http://127.0.0.1:8000/api/agent/run/stream` |
| F2 | Condition d’envoi | Envoyable si (tâche non vide OU code non vide) ET agent non en cours |
| F3 | Message utilisateur affiché | Si tâche vide à l’envoi : « Corrige ce code. » |
| F4 | État chargement | Dernière bulle assistant vide avec « … » ; indicateur de correction en flux |
| F5 | Erreur réseau / backend | Message indiquant le backend injoignable et la commande `python backend/server.py` |
| F6 | Panneau latéral | Activité outils (troncature affichage), avant/après avec boutons copier, liste des modifications, mémoire (sessions récentes limitées), statistiques |
| F7 | Accessibilité | `aria-label` sur champs pertinents ; fichier import masqué visuellement avec `.sr-only` |

**Statistiques affichées (dérivées de l’état React) :**

- Échanges : nombre d’entrées dans `memory`
- Logs outils : nombre d’éléments dans `toolLogs`
- Corrections : entrées `memory` dont `goal === 'fix_code'`

### 4.2 Backend (`backend/server.py`)

| ID | Exigence | Détail |
|----|----------|--------|
| B1 | Framework | FastAPI — titre API : « Autonomous Code Helper API » |
| B2 | CORS | Origines autorisées : `http://localhost:5173`, `http://127.0.0.1:5173` |
| B3 | Corps de requête | Modèle `AgentRequest` : `task` ≤ 4000 caractères, `code` ≤ 200 000 caractères |
| B4 | `GET /health` | Réponse : `{ "status": "ok" }` |
| B5 | `POST /api/agent/run` | Délégation à `agent.run(task, code)` ; retour objet JSON |
| B6 | `POST /api/agent/run/stream` | Flux **application/x-ndjson** : événements `type: text` puis `type: complete` avec `payload` identique au résultat de `run()` ; délai simulé entre fragments du `response_text` |

### 4.3 Moteur agent (`backend/agent_model.py`)

| ID | Exigence | Détail |
|----|----------|--------|
| A1 | Absence de code extractible | `goal`: `need_code` ; message invitant à coller du code ; champs résultats vides ou minimaux |
| A2 | Chemin nominal correction | `goal`: `fix_code` ; `tools_used`: `["PatchEngine", "TestRunner"]` ; `plan`: liste vide |
| A3 | Extraction du code | Priorité : bloc code Markdown ; sinon chaîne `code` ; sinon heuristiques sur la tâche |
| A4 | Langages ciblés | Heuristiques JavaScript vs Python ; corrections **conservatives** |
| A5 | Règles types | Normalisation espaces/tabulations ; fins de ligne nettoyées ; JS : `===`, assignment dans condition, formes `console.log` ; Python : `:` sur lignes de contrôle, syntaxe `except` Python 3, `print(...)` |
| A6 | Contexte d’erreur dans la tâche | Détection `ReferenceError: … is not defined` / `NameError: name '…' …` pour ajuster certains appels littéraux |
| A7 | Champs sortie utilisés par l’UI | Notamment `response_text`, `original_code`, `fixed_code`, `changes`, `tool_logs`, `result_summary`, `tools_used`, `goal` |

---

## 5. Spécifications techniques

### 5.1 Stack

| Couche | Technologies |
|--------|----------------|
| Frontend | React 19, Vite 8, ESLint |
| Backend | Python, FastAPI, Uvicorn |
| Dépendances Python déclarées | `requirements.txt` : `fastapi`, `uvicorn` |

### 5.2 Exécution locale

| Composant | Commande | URL typique |
|-----------|----------|-------------|
| Frontend | `npm install` puis `npm run dev` | `http://localhost:5173` |
| Backend | `pip install -r requirements.txt` puis `python backend/server.py` | `http://127.0.0.1:8000` |

### 5.3 Structure du dépôt (principale)

```text
my-app/
  backend/
    agent_model.py
    server.py
  src/
    App.jsx
    App.css
    main.jsx
    index.css
  docs/
    ARCHITECTURE.md
    CAHIER_DES_CHARGES.md
    VIDEO_DEMO_SCRIPT.md
    PRESENTATION_15_MIN.md
  requirements.txt
  package.json
```

---

## 6. Contrat API (réponse agent — principaux champs)

L’objet JSON retourné par `run()` (et inclus dans `payload` en fin de stream) inclut notamment :

- `goal`
- `plan`
- `tool_logs` (liste d’objets avec au minimum `title`, `details`, parfois `type`)
- `tools_used`
- `result_summary`
- `response_text`
- `original_code`
- `fixed_code`
- `changes` (liste de chaînes décrivant les modifications)

Exemple minimal de requête synchrone :

```http
POST /api/agent/run
Content-Type: application/json

{"task": "ReferenceError: hello is not defined", "code": "console.log(hello)"}
```

---

## 7. Exigences non fonctionnelles

| Domaine | Cible actuelle |
|--------|-----------------|
| **Performance** | Traitement synchrone léger ; streaming avec délais artificiels ; pas d’SLA chiffré |
| **Fiabilité** | Dégradation gracieuse si le backend est indisponible |
| **Sécurité** | Usage local ; pas d’authentification ; limites de taille sur le corps de requête |
| **Compatibilité client** | Navigateurs supportant Streams `fetch` et `localStorage` |
| **Maintenabilité** | Séparation frontend / backend ; logique agent isolée dans `agent_model.py` |

---

## 8. Critères d’acceptation (indicatif)

1. Un snippet Python type `print hello` produit une sortie avec syntaxe `print(...)` lorsque les règles s’appliquent, avec journal de changements cohérent.
2. Pour du JS présentant des motifs pris en charge (ex. `if (x = 5)`, `console.log foo`), les corrections ou messages « aucun correctif » respectent les règles implémentées.
3. Sans code extractible, la réponse ne provoque pas d’erreur serveur et invite à fournir du code (`need_code`).
4. Après un flux réussi, l’interface reflète les champs du `payload` final (outils, modifications, avant/après).
5. `GET /health` répond `{ "status": "ok" }` lorsque le serveur tourne.

---

## 9. Livrables associés au projet

- Code source application et API.
- `README.md` : prise en main, API, limitations, roadmap.
- `docs/ARCHITECTURE.md` : vue d’ensemble technique.
- Supports : `docs/VIDEO_DEMO_SCRIPT.md`, `docs/PRESENTATION_15_MIN.md`.
- **Ce document** : `docs/CAHIER_DES_CHARGES.md`.

---

## 10. Roadmap indicative

**Court terme**

- Classification d’intention plus robuste et score de confiance.
- Identifiants de tâche et chronologie pour l’observabilité.

**Moyen terme**

- Intégration d’un LLM (cloud ou local).
- Connecteurs réels : recherche dans le codebase, exécution de tests, génération de patchs sur fichiers.

**Long terme**

- Mémoire persistée (ex. Redis, PostgreSQL).
- Espaces projet / équipe.
- Durcissement sécurité et télémétrie production.

---

## 11. Glossaire

- **NDJSON** : Newline-delimited JSON — une ligne JSON par événement.
- **Agent local** : logique dans `AutonomousCodeAgent` sans LLM dans la version décrite par ce document.
- **Streaming** : endpoint `/api/agent/run/stream` émettant des lignes JSON successives jusqu’à l’objet complet final.

---

*Document généré à partir du code et de la documentation du dépôt ; à faire évoluer si le comportement ou le périmètre change.*
