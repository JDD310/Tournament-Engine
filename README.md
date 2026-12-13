# Tournament Engine

Tournament Engine is a web app for creating and running bracket tournaments. Organizers of esports and community events usually track brackets in spreadsheets or on paper, which gets messy fast, especially with Swiss stages where pairings depend on every team's record. Tournament Engine does the bookkeeping: it seeds the bracket, pairs each Swiss round, advances winners when scores are reported, and gives players and spectators a public page to follow results.

**Live app:** https://tournament-engine-918541252491.us-east4.run.app (Google Cloud Run; the database is on Neon's free plan and can take a few seconds to wake up on the first request)

Final project for Modern Technologies. Every merge to `main` deploys to the live app automatically.

## Screenshots

![Home page with the hero, the two formats and an empty public tournament list](docs/screenshots/home.png)

*Home page. No tournament is public yet, so the public tournament list is empty.*

![Empty create form with name, game, format and visibility](docs/screenshots/create.png)

*The create form at `/create`, empty, with Private selected (the default).*

![Organizer page with no teams yet, the Add team form and the Generate Bracket button](docs/screenshots/manage-teams.png)

*Organizer page before any team is added: the empty team list, the Add team form and the Generate Bracket button.*

![Share panel of a private tournament with its public link, Copy link, Download QR code and the QR code](docs/screenshots/share.png)

*Organizer page, Share panel of a private tournament: the public link, Copy link, Download QR code and the QR code, above the Details form.*

![Organizer view of a four-team bracket with both semifinals reported and the final waiting for a score](docs/screenshots/bracket.png)

*Organizer page of a four-team single-elimination bracket: both semifinals reported, the final between Team 4 and Team 2 still to play.*

![Public page of an eight-team Swiss stage after two rounds, with standings and the Live note](docs/screenshots/swiss-standings.png)

*Public page of an eight-team Swiss stage after two rounds: record, Buchholz (BH) and status for each team, its opponents with round 3 still to play, and the Live note.*

![The same Swiss public page on a phone](docs/screenshots/public-phone.png)

*The same public Swiss page on a phone.*

## Features

The documentation was first written for submission in TE-17 (PR #14). After that, more was built and merged on December 13, 2026, before the submission deadline: the shared layout and dark theme (TE-76, PR #15), public/private tournaments with share links and QR codes (TE-12, PR #18), live updates (TE-11, PR #17), and a fix to the deploy script after a failed deploy (PR #16, see [Deploying](#deploying)). TE-76, TE-12 and TE-11 had been moved to a post-submission sprint when TE-17 was planned; they are now part of Sprint 3.

What works today:

- **Create a tournament** with a name, game and format (single elimination or Swiss). No account needed: you get a private organizer link.
- **Teams and seeding:** add, rename, remove and reorder up to 256 teams. Names must be unique (ignoring case and spaces). The team list locks once the bracket or Swiss stage starts.
- **Single-elimination brackets** with standard seeding (1v8, 4v5, 2v7, 3v6 for 8 teams) and automatic byes for the top seeds when the team count isn't a power of two.
- **Score reporting** that advances the winner into the next match and crowns a champion after the final. A score can be corrected, and the winner changed, as long as the next match hasn't been played.
- **Swiss stages** with configurable win and loss thresholds (default 3 and 3): seeded round 1, same-record pairings in later rounds, rematch avoidance, byes for odd counts, and Advanced/Eliminated status.
- **Swiss standings** ordered by status, record, Buchholz tiebreaker (the sum of opponents' current wins) and seed, with each team's opponents listed.
- **Public tournament page** at `/t/<id>`: read-only bracket or Swiss standings, readable on a phone, and a friendly not-found page.
- **Public or private** (TE-12): public tournaments are listed on the home page, newest first; private ones (the default) are not, but anyone with the link can still open them. The organizer page has a share panel with the public link, a Copy link button and a QR code that can be downloaded as a PNG for printing.
- **Live updates** (TE-11): the public page follows a Server-Sent Events stream and shows new scores within a few seconds without a refresh, reconnecting by itself if the connection drops. If live updates can't connect, the page still works and says to refresh. It was tested locally with two app processes sharing one Postgres. On December 13, 2026 the project owner checked it on the deployed app: a public page updated after a score report (TE-47).
- **Shared layout** (TE-76): a dark theme, and the same header and footer on every page. The header's Browse, Formats and Join with code links go to short sections on the home page, and Organizer dashboard to a page that explains how to get back to a tournament; the searchable directory, codes and dashboard themselves are not built yet (TE-78, TE-79, TE-80).

Planned but **not built** (in the post-submission Sprint 4, see [Jira](https://jdd310.atlassian.net/jira/software/projects/TE/summary)):

- Best-of-3/5 series (TE-13). Each match is a single reported score.
- The rest of the redesign (TE-77 to TE-92): the full home page, a searchable directory, join codes, the organizer dashboard, tournament tabs with their own content, and more formats (double elimination, round robin, playoffs).

## Using the app

1. Open the [live app](https://tournament-engine-918541252491.us-east4.run.app) (or http://localhost:8080 when running with Docker) and click **Create tournament** in the header (the form is at `/create`). Pick **Single elimination** or **Swiss**; Swiss also asks how many wins advance a team and how many losses eliminate it. Choose **Public** to list the tournament on the home page, or leave it **Private** (link only); this can be changed later on the organizer page.
2. You land on the **organizer page**. Bookmark it: its URL holds your private organizer token after the `#`, and it's the only way to manage the tournament. Anyone with this link can manage the tournament.
3. Add at least two teams, and use **Up** and **Down** to set the seeds.
4. Click **Generate Bracket** (or **Start Swiss stage**). The team list is now locked.
5. Enter each match's score as it finishes. In single elimination the winner moves on automatically. In Swiss, once every match in a round has a result, generate the next round; the stage ends when every team has advanced or been eliminated.
6. Share the **public link** (`/t/<id>`) with players and spectators: the organizer page's **Share** panel copies it, and its QR code can be downloaded and printed for the venue. Download the QR code from the live site: it encodes the address the page was opened at, so a code made on `localhost` points there.
7. Anyone with the public page open sees new scores within about 5 seconds without refreshing; a small note next to the status says whether live updates are connected. Public tournaments are also listed in the **Browse** section of the home page.

### Using the API

The same actions are available as a JSON API, documented interactively at `/docs` (for example http://localhost:8080/docs). Write requests need the organizer token in an `X-Admin-Token` header. These commands were run against the Docker setup below, in a macOS/Linux shell (on Windows, use WSL or Git Bash); they were last rerun on December 13, 2026 against main at 4e822cf.

Create a tournament and keep its id and organizer token:

```
RESPONSE=$(curl -s -X POST http://localhost:8080/api/tournaments -H 'Content-Type: application/json' -d '{"name":"Friday Night Cup","game":"Rocket League","format":"single_elimination"}')
echo "$RESPONSE"
TID=$(echo "$RESPONSE" | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])')
TOKEN=$(echo "$RESPONSE" | python3 -c 'import json, sys; print(json.load(sys.stdin)["admin_token"])')
```

The response includes the public path and the organizer link:

```json
{"id": "mTwc2xJF", "name": "Friday Night Cup", "game": "Rocket League", "format": "single_elimination",
 "public_path": "/t/mTwc2xJF", "visibility": "private", "status": "setting_up",
 "admin_token": "-A37SqeVT0xL6I0Hl0XpqU2MDIkQNYxrsVaywc1AlyU",
 "admin_path": "/t/mTwc2xJF/manage#token=-A37SqeVT0xL6I0Hl0XpqU2MDIkQNYxrsVaywc1AlyU", "...": "..."}
```

Add three teams and generate the bracket. With three teams the bracket has four slots, so the top seed (Alpha) gets a bye and Bravo plays Charlie:

```
for TEAM in Alpha Bravo Charlie; do curl -s -X POST http://localhost:8080/api/tournaments/$TID/teams -H "X-Admin-Token: $TOKEN" -H 'Content-Type: application/json' -d "{\"name\":\"$TEAM\"}"; echo; done
curl -s -X POST http://localhost:8080/api/tournaments/$TID/bracket -H "X-Admin-Token: $TOKEN"
```

Report Bravo 3, Charlie 1, using the match id from the bracket response (2 in a fresh database). Bravo moves into the final against Alpha:

```
curl -s -X PUT http://localhost:8080/api/tournaments/$TID/matches/2/score -H "X-Admin-Token: $TOKEN" -H 'Content-Type: application/json' -d '{"team1_score":3,"team2_score":1}'
```

Read what the public page shows (tournament, teams, bracket and Swiss stage in one response). The same request without a token, or with a wrong one, on a write endpoint gets a 403:

```
curl -s http://localhost:8080/api/tournaments/$TID/public
```

Tournaments are private (left out of the home page list, but open to anyone with the link) unless created with `"visibility":"public"`. Switch one later with the organizer token, then list the 50 newest public tournaments:

```
curl -s -X PATCH http://localhost:8080/api/tournaments/$TID -H "X-Admin-Token: $TOKEN" -H 'Content-Type: application/json' -d '{"visibility":"public"}'
curl -s http://localhost:8080/api/tournaments
```

Follow the live-update stream the public page uses. It prints the current snapshot, then a new `snapshot` event each time something changes (report a score from another terminal to see one), and the server ends it after about 45 seconds:

```
curl -sN http://localhost:8080/api/tournaments/$TID/live
```

```text
retry: 2000

id: 9fe3f6d1846fd820cde9
event: snapshot
data: {"tournament":{"id":"fHCHRo5W","name":"Friday Night Cup", ...}
```

A Swiss tournament is created with `"format":"swiss"` (optionally `"wins_to_advance"` and `"losses_to_eliminate"`, 1 to 10), and each round is generated with `POST /api/tournaments/<id>/swiss/rounds` and the body `{"round": 1}`, `{"round": 2}` and so on.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 19 (JavaScript), React Router, Vite, qrcode-generator (QR codes), fonts from Google Fonts; tests with Vitest, Testing Library and jsQR (decodes the QR codes in tests); lint with oxlint |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic migrations, networkx (Swiss pairing) |
| Database | PostgreSQL 18 on Neon's free plan (SQLite in memory for the default test run) |
| Containerization | Docker: one multi-stage image (Node 22 builds the frontend, Python 3.13 slim serves everything) |
| CI/CD | GitHub Actions: tests on every PR and push to main, then deploy on main |
| Hosting | Google Cloud Run, images in Artifact Registry, secrets in Secret Manager |
| Project management | Jira (epics, stories, sprints) and Confluence |
| AI tools (development only) | Claude Code. GitHub Copilot was planned but barely used. See [AI Assistance](#ai-assistance). |

## Architecture

```text
Browser ──> Cloud Run: one container
             ├─ FastAPI  /api/...   routers (tournaments, teams, bracket, matches, swiss, public, live)
             │            └─ bracket.py / swiss.py: pure functions for seeding, byes, pairings, standings
             └─ the built React app, served for every other path
                     │
                     └──> PostgreSQL on Neon (tables: tournaments, teams, matches)
```

More detail, including the API table and data model, is in [Architecture and API Notes](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5865474) on Confluence. Every decision with where it was made is in [Development Decisions](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5898241).

### Key decisions and why

- **No accounts; a private organizer link.** Keeps login out of the project so the time goes into the bracket and Swiss logic. The link holds a random token; only its SHA-256 hash is stored, and it's compared in constant time. The token sits in the URL fragment (`#token=`), which browsers never send to the server, so it stays out of request logs (TE-70, raised in the review of PR #1).
- **One container for the API and the frontend.** FastAPI serves the built React files, so there's one Cloud Run service, one origin and no CORS setup.
- **PostgreSQL.** The data is relational: teams belong to tournaments, and each elimination match points at the match its winner moves into. Neon was chosen over Supabase because Neon's free plan scales to zero and wakes on the next request instead of pausing after a week, so a demo link keeps working.
- **Tournament logic as pure functions.** `bracket.py` and `swiss.py` never touch the database, so seeding, bye and pairing rules are unit tested directly; the routers load rows, call them and save the result.
- **One change at a time per tournament.** Every request that changes teams or matches first takes a row lock on the tournament (`SELECT ... FOR UPDATE`). The review of PR #4 found that two seeding requests at once could leave duplicate or missing seeds; Postgres-only tests now cover these races, which is why CI also runs on Postgres.
- **Swiss records are derived, not stored.** Records and standings are recomputed from the matches, so a score correction can't leave a stale record. Pairing is a minimum-cost perfect matching (networkx) that avoids rematches first, then mismatched records. A lone team left in the stage keeps getting byes until it advances; the project owner made that call on PR #10.
- **Live updates that poll the database, in short streams.** The service's request timeout is 60 seconds (`--timeout=60s`), Cloud Run runs up to two instances, and Neon's pooled connection doesn't support `LISTEN/NOTIFY`, so an in-memory publisher would miss viewers on the other instance. Each SSE stream instead re-reads the public snapshot every 5 seconds, sends it only when its hash changes, and ends after about 45 seconds; the browser reconnects with `Last-Event-ID`, so nothing is resent if nothing changed. Streams hold no database connection between reads and are capped at 40 per instance (of its 80 request slots), counting requests that are still opening. Cloud Run only adds a second instance at about 60% of those 80 slots, which 40 streams don't reach, so in practice about 40 people can watch live at once; the rest get the normal page and retry. The page closes its stream while the tab is hidden. The cost: an open, visible public page keeps a Cloud Run instance billed and the Neon database awake, and every poll reads the whole snapshot whether or not it changed (about 3 KB for an 8-team bracket, 10 KB for a 32-team Swiss, 75 KB for a 256-team Swiss). That counts against Neon's free-plan allowance of 5 GB of data transfer a month (roughly 2,400 viewer-hours of an 8-team bracket, 700 of a 32-team Swiss, 90 of a 256-team Swiss), and going over it suspends the database, and so the whole app, until the next billing period. A `version` column checked first on each poll would remove most of that traffic; it isn't built (TE-11).
- **Private means unlisted, and it's the default.** Visibility only decides whether a tournament appears in the home page list; the public page and `/live` work for anyone with the link, as before. Migration 0006 made every existing tournament private, so nothing was listed without its organizer choosing to (TE-12). The QR code is drawn by the app from `qrcode-generator`'s matrix, as an SVG on the page and a canvas for the PNG download, so no image service sees the link.
- **Migrations once per deploy, not at startup.** Alembic takes no lock, so instances starting together would race; the deploy runs them as a separate Cloud Run job (TE-69, TE-14).
- **Safe automatic deploys.** A merge to `main` deploys only after the tests pass, starts the new revision with no traffic, and moves traffic only if `/api/health/ready` confirms the database is reachable and at the app's schema version. GitHub signs in to Google Cloud with Workload Identity Federation, so no service account key exists (TE-16).

## Project Structure

```text
Tournament-Engine/
├── backend/
│   ├── app/              # FastAPI app: main.py, routers/, models.py, schemas.py, bracket.py, swiss.py
│   ├── migrations/       # Alembic migrations 0001 to 0006
│   └── tests/            # pytest suite (SQLite by default, Postgres with TEST_DATABASE_URL)
├── frontend/
│   └── src/              # React pages, components and their Vitest tests
├── docs/deploy.md        # Cloud Run runbook
├── scripts/              # deploy-cloud-run.sh
├── .github/workflows/    # tests.yml: CI and deploy
├── Dockerfile            # Frontend build + Python runtime in one image
├── neon.ts               # Neon project config (not needed to run the app)
└── README.md
```

## Getting Started

### Quick start with Docker (macOS, Windows or Linux)

Needs only Docker (Docker Desktop on macOS and Windows, Docker Engine on Linux) and git. This runs the app and a throwaway Postgres in containers on a private Docker network, so nothing else is installed and no host networking differs between operating systems. The commands are the same in bash, zsh and PowerShell.

```
git clone https://github.com/JDD310/Tournament-Engine.git
cd Tournament-Engine
docker build -t tournament-engine .
docker network create te-net
docker run -d --name te-db --network te-net -e POSTGRES_PASSWORD=te postgres:18-alpine
```

Give Postgres a few seconds to start, then run the app. `MIGRATE_ON_START=true` creates the tables before the server starts:

```
docker run --rm -p 8080:8080 --network te-net -e DATABASE_URL=postgresql://postgres:te@te-db:5432/postgres -e MIGRATE_ON_START=true tournament-engine
```

Open http://localhost:8080. Stop the app with Ctrl+C, then clean up:

```
docker rm -f te-db
docker network rm te-net
```

If the app exits with a connection error right away, Postgres wasn't ready yet; run the same command again.

The image is built from multi-architecture base images (`node:22-alpine`, `python:3.13-slim`), so it builds natively on Intel/AMD and on ARM machines such as Apple Silicon. CI and Cloud Run build and run it on Linux x86-64.

### Docker with your own database

The `Dockerfile` builds one image: a Node stage builds the React app, then a slim Python 3.13 image serves the API and the built frontend together on port `$PORT` (default 8080), as a non-root user.

1. Clone the repo: `git clone https://github.com/JDD310/Tournament-Engine.git`
2. Copy the environment file and add a Postgres connection string: `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`). A Neon URL works as-is. Inside the container `localhost` is the container itself, so for a database on your own machine use `host.docker.internal`: Docker Desktop (macOS, Windows) provides it, and on Linux add `--add-host=host.docker.internal:host-gateway` to the `docker run` command. Don't put quotes around values; `--env-file` keeps them literally.
3. Build and run: `docker build -t tournament-engine .` then `docker run -p 8080:8080 --env-file .env tournament-engine`

The app is then at http://localhost:8080. With `MIGRATE_ON_START=true` (the `.env.example` default) the container runs the migrations before starting, which is fine for a single local container. To run them on their own instead: `docker run --rm --env-file .env tournament-engine python -m app.migrate`.

The image never contains secrets: `DATABASE_URL` comes only from the environment, and the container refuses to start without it.

### Local development

Requires Python 3.12 or 3.13 (CI and the image use 3.13; the pinned psycopg has no wheel for some newer versions, see TE-71), Node 20+, and a Postgres database (a local one, the Docker one above with `-p 5432:5432` added, or a free Neon project).

**Backend** (FastAPI, runs on port 8000):

```
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` and copy with `Copy-Item ..\.env.example .env`.

Set `DATABASE_URL` in `backend/.env`, then create or update the database schema and start the server:

```
alembic upgrade head
uvicorn app.main:app --reload
```

The app does not create tables itself, so run `alembic upgrade head` after cloning and after pulling changes that add migrations. API docs are at http://localhost:8000/docs.

**Frontend** (React + Vite, runs on port 5173 and proxies `/api` to the backend):

```
cd frontend
npm install
npm run dev
```

### Database migrations

The schema is managed with [Alembic](https://alembic.sqlalchemy.org/). Migrations live in `backend/migrations/versions/` and read `DATABASE_URL` the same way the app does. Run these commands from `backend/`:

| Task | Command |
|---|---|
| Apply all migrations | `alembic upgrade head` (or `python -m app.migrate`) |
| Show the current revision | `alembic current` |
| Create a migration after changing `app/models.py` | `alembic revision --autogenerate -m "add best_of to tournaments"` |
| Check that the models and migrations agree | `alembic check` |
| Undo the last migration | `alembic downgrade -1` |
| Print the SQL without connecting | `alembic upgrade head --sql` |

Always read an autogenerated migration before committing it, since Alembic can't detect everything (renames, for example). The backend tests build their schema from the migrations, and `tests/test_migrations.py` fails if a model changes without a matching migration.

**On deploy**, run `python -m app.migrate` before the new version of the app starts serving traffic. Run it once per deploy (for example as a single Cloud Run job or a pre-deploy step), not in each instance's start command: there is no lock, so several instances starting at once would race on the `alembic_version` table. [docs/deploy.md](docs/deploy.md#6-run-the-migrations) sets this up as a Cloud Run job.

### Neon project config

`neon.ts` at the repo root declares the services on the linked Neon project (Postgres and the Realtime preview; the app doesn't use Realtime: live updates poll Postgres instead, see [Key decisions](#key-decisions-and-why)). It's only needed for managing the Neon project, not for running the app. To use it, run `npm install` at the repo root (Node 20.19+), then `neon config plan` to preview changes before `neon deploy` applies them.

The 7-day expiry in `neon.ts` applies to branches created through this config, such as with `neon checkout <name>`. Don't count on it for branches made in the Neon console.

### Tests and linting

From `backend/`:

```
pytest
ruff check .
```

From `frontend/`:

```
npm test
npm run lint
npm run build
```

Backend tests use in-memory SQLite by default. Set `TEST_DATABASE_URL` to run them against Postgres, which also runs the row-lock and snapshot tests that SQLite skips. Always use a separate, throwaway database: the tests drop every table when they finish. pytest refuses to start if `TEST_DATABASE_URL` can reach a database the app is configured with: `DATABASE_URL` from the environment, from `backend/.env`, the repo-root `.env` or the `.env` where pytest runs, or the default `localhost/tournament_engine`. It resolves host, port and database the way libpq does, including query parameters and `PG*` variables, and treats `localhost`, `127.0.0.1`, `::1`, `0.0.0.0` and `host.docker.internal` as the same machine. Beyond those it can't tell that two different host names (or a name and an IP address) are the same server, so don't rely on it alone. The tests also point the app's own `DATABASE_URL` at the test database. For example, with Docker:

```
docker run -d --rm --name te-test-db -e POSTGRES_PASSWORD=te -p 5433:5432 postgres:18-alpine
```

Give it a few seconds to start, then from `backend/`:

```
TEST_DATABASE_URL=postgresql://postgres:te@localhost:5433/postgres pytest --require-postgres
docker stop te-test-db
```

`--require-postgres` fails the run if `TEST_DATABASE_URL` isn't Postgres or if any test was skipped.

On `main` at 4e822cf (CI run 49174278181, December 13, 2026): backend 980 passed and 20 skipped on SQLite, 1000 passed on Postgres 18; frontend 221 passed. When TE-17 was first written (PR #14) the counts were 943/20, 963 and 130; PRs #15 to #18 added the rest.

### Continuous integration

`.github/workflows/tests.yml` runs on every pull request and every push to main, as three test jobs:

| Check | What it runs |
|---|---|
| Backend (SQLite) | `ruff check .` and `pytest` on Python 3.13 |
| Backend (Postgres) | `pytest --require-postgres` against a throwaway Postgres 18 service container (production's major version) |
| Frontend | `npm run lint`, `npm test` and `npm run build` on Node 22 |

The test jobs get no secrets, so they can't reach the production database.

A fourth job, **Deploy to Cloud Run**, runs only for pushes to main and only after all three test jobs pass. It builds the image, runs the migrations, starts the new revision without traffic, checks `/api/health/ready` on it, and only then moves traffic; a failure at any point leaves the previous revision serving. It signs in to Google Cloud with Workload Identity Federation (no stored key) and stays skipped until the repository variable `DEPLOY_ENABLED` is `true`. Setup and details: [docs/deploy.md](docs/deploy.md#automatic-deploys-github-actions). It isn't a required check, so a failed deploy doesn't block PRs.

Branch protection on main requires all three checks to pass before a PR can merge. GitHub matches required checks by job name, so renaming a job means updating this setting too. It is enabled on main. A repo admin set it up with this command, which can be rerun to restore or change it:

```
gh api -X PUT repos/JDD310/Tournament-Engine/branches/main/protection --input - <<'EOF'
{
  "required_status_checks": {
    "strict": true,
    "checks": [
      {"context": "Backend (SQLite)", "app_id": 15368},
      {"context": "Backend (Postgres)", "app_id": 15368},
      {"context": "Frontend", "app_id": 15368}
    ]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null
}
EOF
```

`app_id` 15368 is GitHub Actions, so a status posted by another app or by hand doesn't satisfy the checks, though a job with the same name in any workflow would. `strict` makes a PR branch be up to date with main before it merges, and `enforce_admins` applies the rule to admins too, so nobody can merge past a failing check.

### Deploying

The app runs on Google Cloud Run with the database on Neon. [docs/deploy.md](docs/deploy.md) is the step-by-step runbook (project setup, Artifact Registry, Secret Manager, migrations, deploy, verification and free-tier notes), and `scripts/deploy-cloud-run.sh` automates the repeat deploys. Since December 13, 2026 every merge to main deploys automatically (see [Continuous integration](#continuous-integration)).

The script also failed safely in a case it didn't handle: one automatic deploy stopped early, and production kept serving the previous revision. The TE-64 tests (a deliberately failing health check and an image that never starts) had exercised the safeguards, and had left a `candidate` tag and a never-started revision on the service. The deploy of PR #14 then stopped while removing that tag, before any new revision was deployed, because gcloud waits for the whole service to be ready after changing traffic. The script stops at the first error, so neither the health check nor the rollback ran, and traffic stayed on the previous revision. Rerunning the job deployed PR #14, and PR #16 made the script handle this case on its own, with a test that reproduces it. Details: [docs/deploy.md](docs/deploy.md#deploy-script).

## Git Workflow

- **One Jira ticket, one branch, one pull request.** Branches are named after the ticket, such as `TE-7-swiss-stage-pairings`, and cut from `main`. PRs #1 to #19 ([list](https://github.com/JDD310/Tournament-Engine/pulls?q=is%3Apr)) were squash-merged, so `main` has one commit per PR. That isn't quite one per ticket: TE-17 (documentation) has several PRs, and #9 (the Neon config) has no ticket.
- **Commit messages say what and why.** The subject names the ticket and the change (`TE-16: Address review feedback - check the service with describe, before any change`), and the body gives the reason. Example: 590e15d explains that the deploy account can no longer list services, so the script checks the one service with `describe`.
- **Code review on every feature PR.** Each PR description says what changed and how it was tested, usually mapped to the ticket's acceptance criteria. A reviewer posts inline comments tagged blocking, suggestion or question with a verdict. On feature PRs, blocking comments were fixed before merge, with a reply naming the commit; some optional suggestions were left unanswered or as follow-ups. Some fixes were reviewed again (for example on PRs #4, #10 and #12), but not all: the last fixes on #13 and #17 were merged without a second review. For example, [PR #4](https://github.com/JDD310/Tournament-Engine/pull/4) (a blocking race condition), [PR #10](https://github.com/JDD310/Tournament-Engine/pull/10) (two blocking pairing and layout issues, four fix commits) and [PR #13](https://github.com/JDD310/Tournament-Engine/pull/13) (two reviews that requested changes). The reviews were done by Claude Code, see below. The documentation PR (#14) and the small deploy-script fix (#16) were merged without a separate review. The second documentation PR (#19) was reviewed but merged before its review fixes, which a follow-up PR applied.
- **Protected `main`.** Since PR #12, `main` only accepts merges whose three CI checks pass on an up-to-date branch, for admins too. Merging is the project owner's decision, and a merge deploys to production.

## Project Management

- **Jira:** [Tournament-Engine board](https://jdd310.atlassian.net/jira/software/projects/TE/summary): four epics (the fourth, Site Layout & Design, was added on December 12), user stories with acceptance criteria, subtasks and sprints.
- **Confluence** (space TE):
  - [Project Overview](https://jdd310.atlassian.net/wiki/spaces/TE/overview): the proposal, technology choices and alternatives
  - [Architecture and API Notes](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5865474)
  - [Development Decisions](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5898241)
  - [Progress Log](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5931009)
  - [AI Tool Evaluation](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5799938)
  - [Retrospectives](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5996545): one per sprint plus the project retrospective

| Sprint | Planned dates | When the work happened | Goal | Outcome |
|---|---|---|---|---|
| Sprint 1: MVP Core | Nov 14 – Nov 22 | Nov 22 | Single-elimination tournament end to end, first deploy to Cloud Run | Done (TE-4, 5, 6, 9, 10, 14). TE-69 and TE-70, raised in the review of PR #1, were done alongside Sprint 1 but aren't in any sprint in Jira. |
| Sprint 2: Swiss & Production Ready | Nov 23 – Dec 6 | Dec 12 – Dec 13 | Swiss pairings and standings, tests on PRs, automatic deployment | Done (TE-7, 8, 15, 16) |
| Sprint 3: Polish & Launch | Dec 7 – Dec 13 | Dec 13 | Live updates, sharing/QR codes, series play, final documentation | Documentation (TE-17), then the shared layout (TE-76), public/private sharing with QR codes (TE-12) and live updates (TE-11), moved back from Sprint 4 once merged. TE-11 is Done; the project owner checked live updates on the deployed app on December 13 (TE-47). Series play (TE-13) not built. |
| Sprint 4: Post-Submission | not started | | Work not required for the submission | TE-13 and the rest of the redesign (TE-77 to TE-92), plus follow-up fixes |

## AI Assistance

The app itself has no AI features. Development was done with **Claude Code** (Anthropic's coding agent, running Claude Opus 5.5), and it wrote essentially all of the code. GitHub Copilot was in the original plan but was barely used, and nothing in the repository is attributed to it.

### How much was AI-generated

Every commit from the first line of code (November 22) onward carries a `Co-Authored-By: Claude Opus 5.5` trailer, and every PR description ends with "Generated with Claude Code". The only commits without it are the repo setup and README links from November 14, a two-line `.gitignore` change, and a merge of `main` into PR #16's branch that changed no code of its own. So rather than marking a few sections, **every source file starts with a comment saying the whole file was written by Claude Code**, listing the tickets and PRs that wrote it (taken from that file's git history). To check the history yourself:

```
git log --format='%h %s  [%(trailers:key=Co-Authored-By,valueonly,separator=; )]'
```

Config files that can't hold comments (`package.json`, lockfiles, `.oxlintrc.json`) are covered by this section, as is this README, which Claude Code also wrote.

### How it was used

The project owner created the proposal and the original Jira epics and stories, with acceptance criteria, before any code was written (November 14); the layout epic and its stories (TE-75 onward) were added on December 12. Then, for each ticket:

1. A Claude Code **implementer** agent, in its own git worktree, read the ticket, branched from `main`, wrote the code and tests, ran them, and opened a PR mapping each acceptance criterion to the change.
2. A separate Claude Code **reviewer** agent read the diff and the ticket, ran the tests (on Postgres when it mattered), and posted inline review comments with a verdict.
3. The implementer fixed the blocking comments and most others; the reviewer checked some of those fixes again, not all.
4. The owner made the product and infrastructure decisions the agents raised and merged the PR.

Both agents post from the owner's GitHub account (GitHub doesn't let an author approve their own PR), so the reviews appear as comments by the owner. They are AI reviews, not reviews by a second person.

### Specific examples

| Where | What Claude Code did |
|---|---|
| [PR #1](https://github.com/JDD310/Tournament-Engine/pull/1) (TE-4) | Built the first slice: FastAPI app, models, hashed organizer token, React create and manage pages, tests. Its review pointed out that `create_all` never alters a deployed schema and that the token in the query string would reach server logs; both became tickets (TE-69, TE-70) and were fixed the same evening. |
| [PR #4](https://github.com/JDD310/Tournament-Engine/pull/4) (TE-5) | Review found a blocking race: two seeding requests at once could leave duplicate or missing seeds. The fix, a row lock before any change, became the pattern for every later write, with Postgres-only concurrency tests. |
| [PR #10](https://github.com/JDD310/Tournament-Engine/pull/10) (TE-7) | Designed Swiss pairing as a minimum-cost perfect matching with ranked costs (rematches, record mismatch, movement between record groups), with a 488-line pairing test file. Review found that groups receiving a "floating" team weren't paired top half against bottom half, and that the standings broke words on a phone; both were fixed. It raised the lone-team question to the owner instead of guessing. |
| [PR #12](https://github.com/JDD310/Tournament-Engine/pull/12) (TE-15) | Wrote the CI workflow (SQLite, Postgres and frontend jobs) and a guard that refuses to run tests against the app's database. Review found a bypass in the guard; the fix closed 11 bypasses found with fake hosts. |
| [PR #13](https://github.com/JDD310/Tournament-Engine/pull/13) (TE-16) | Wrote the deploy job, the no-traffic candidate deploy with rollback, the `/api/health/ready` check and tests of the deploy script against a fake `gcloud` (18 today). Review found the deploy account also needed `run.operations.get` by reading how `gcloud` waits on operations. |
| This documentation (TE-17) | Wrote this README, the Confluence pages and the AI-generated markers from the git history, PR reviews and Jira, and ran the Docker steps and API examples above to check them. A later docs PR (#19) updated them for PRs #15 to #18; it was merged before its review fixes, which a follow-up PR applied. |
| [PR #15](https://github.com/JDD310/Tournament-Engine/pull/15) (TE-76) | Built the dark theme, shared header and footer, and new routes from the design canvas linked in the ticket. Since it couldn't look at the result, it wrote a test that computes the WCAG contrast ratio of the theme's main text and background pairs (a hand-written list, which missed the skip link's hover colour), and left a 9-point checklist for a person to check by eye. The reviewer checked in a throwaway copy that the skip link and header links never drop the organizer token from the URL. |
| [PR #16](https://github.com/JDD310/Tournament-Engine/pull/16) (TE-64 follow-up) | Diagnosed the failed deploy of PR #14 from the job log (gcloud removed the tag, then failed waiting for a revision that never started), taught the fake `gcloud` to behave the same way, and showed the new test failing on the old script before fixing it. |
| [PR #17](https://github.com/JDD310/Tournament-Engine/pull/17) (TE-11) | Designed live updates around production's limits: two instances, Neon's pooler and the 60-second timeout. Review found a blocking bug: requests that arrived together all got past the 40-stream cap (120 at once all got 200). Review also showed that Neon's 5 GB monthly transfer limit could take the whole app down. The fix counts streams that are still opening, and polls every 5 s instead of 2 s. |
| [PR #18](https://github.com/JDD310/Tournament-Engine/pull/18) (TE-12) | Added visibility with migration 0006 and the share panel. QR codes are drawn by the app, and a test decodes them back to the exact URL with jsQR. The reviewer applied 0006 to a throwaway Postgres holding an existing tournament to check that it became private. |

### Limitations and lessons learned

- **Reviews also caught the reviewer's own mistakes.** On PR #13 the reviewer suggested narrowing the deploy account's role; its next review found that this removed a permission the deploy needed and corrected it before anything was deployed.
- **Visual checks need a person.** Tests can't show layout, so the agents handed those checks to a person. The phone-width check on PR #10 used a headless browser; after the owner asked the agents not to use one, each UI PR (#15, #17, #18) instead lists exactly what to check in a browser and on a phone. On December 13, 2026 the project owner checked three of those things on the deployed app: the layout at phone width (no sideways page scroll), live updates on a public page after a score report, and scanning the QR code with a phone. All three passed.
- **Decisions stayed with the owner.** Questions the agents couldn't settle (a Swiss team left alone, whether Buchholz should affect pairing, turning on branch protection and automatic deploys) went to the owner.
- **Small record-keeping slips.** One commit message (8f62a41, PR #9) says `neon.ts` imports a package it doesn't.
- **A fake can't model everything.** The deploy script's tests use a fake `gcloud`, which didn't model gcloud waiting for the whole service to be ready after a traffic change. When a real deploy hit that case (PR #14), production kept serving, and PR #16 added the case to the fake and the fix to the script.
- **Follow-ups from review.** A few optional review suggestions are left as follow-ups: on PR #18, saving from a stale organizer tab can switch a tournament's visibility back, and the "Link copied" message may not be announced to screen readers; on PR #15, the skip link's hover colour.
- **Same model on both sides.** The implementer and reviewer can share blind spots.

The full write-up is the [AI Tool Evaluation](https://jdd310.atlassian.net/wiki/spaces/TE/pages/5799938) on Confluence.

## License

MIT, see [LICENSE](LICENSE).
