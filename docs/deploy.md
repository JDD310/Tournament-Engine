# Deploying to Google Cloud Run

This runbook takes the app from a clean checkout to a public Cloud Run URL backed by a Neon Postgres database. You run every command yourself, with your own Google Cloud account; nothing in the repo has credentials or account details.

The pieces:

| Piece | What it is |
|---|---|
| Docker image | `Dockerfile` at the repo root: builds the React app, then a slim Python 3.13 image that serves the API and the built frontend on `$PORT` |
| Artifact Registry | Stores the image |
| Secret Manager | Holds the Neon connection strings, so they never appear in the repo, the image, or the service config |
| Cloud Run job `tournament-engine-migrate` | Runs `python -m app.migrate` once per deploy |
| Cloud Run service `tournament-engine` | The public app |
| GitHub Actions job "Deploy to Cloud Run" | Deploys every merge to main once the tests pass |

`scripts/deploy-cloud-run.sh` automates the repeatable part (steps 4, 6 and 7) once the one-time setup is done. See [Deploy script](#deploy-script). After the [automatic deploy setup](#automatic-deploys-github-actions), GitHub Actions runs it on every merge to main.

## Before you start

- A Google account with billing enabled. Cloud Run requires a billing account even when usage stays inside the free tier. Set a budget alert (see [Free tier](#free-tier-what-is-free-and-what-can-cost-money)).
- A Neon project with a database. In the Neon console, **Connect** shows two connection strings for the same database:
  - **Pooled** (host contains `-pooler`, for example `ep-cool-name-123456-pooler.us-east-2.aws.neon.tech`). Goes through Neon's PgBouncer. Use it for the **app**.
  - **Direct** (same host without `-pooler`). Use it for **migrations**.
- Docker Desktop running locally.

The command blocks in this runbook have no comments in them, so they can be pasted into zsh (the macOS default), which doesn't treat `#` as a comment when you type or paste it. Replace values written in capitals, such as `XXXXXX-XXXXXX-XXXXXX`, before running a line.

Set these once in your shell:

| Variable | What it is |
|---|---|
| `PROJECT_ID` | Google Cloud project ID, globally unique (for example `tournament-engine-1234`) |
| `REGION` | Cloud Run and Artifact Registry region. Pick one close to your Neon region (for example Neon `aws-us-east-1` / `aws-us-east-2` with `us-east4` or `us-east1`), since every database query crosses that link. |
| `REPO` | Artifact Registry repository |
| `SERVICE` | Cloud Run service name |
| `JOB` | Cloud Run job that runs the migrations |
| `SA_NAME`, `SA` | Runtime service account the app and the job run as |
| `IMAGE` | Image path, without the tag |

```sh
export PROJECT_ID=your-project-id
export REGION=us-east1
export REPO=tournament-engine
export SERVICE=tournament-engine
export JOB=tournament-engine-migrate
export SA_NAME=tournament-engine-run
export SA="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
export IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/app"
```

## 1. Install and authenticate gcloud

Install the Google Cloud CLI: https://cloud.google.com/sdk/docs/install (on macOS with Homebrew: `brew install --cask google-cloud-sdk`). Then sign in, and let `docker push` use that login:

```sh
gcloud auth login
gcloud auth configure-docker "$REGION-docker.pkg.dev"
```

## 2. Create or select a project and enable the APIs

Create a new project (skip if you already have one), link billing, and make it the default. `gcloud billing accounts list` shows your billing account ID; put it in place of `XXXXXX-XXXXXX-XXXXXX`:

```sh
gcloud projects create "$PROJECT_ID"
gcloud billing accounts list
gcloud billing projects link "$PROJECT_ID" --billing-account=XXXXXX-XXXXXX-XXXXXX
gcloud config set project "$PROJECT_ID"
gcloud config set run/region "$REGION"
```

Enable Cloud Run, Artifact Registry and Secret Manager:

```sh
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
```

## 3. Create the Artifact Registry repository

```sh
gcloud artifacts repositories create "$REPO" \
  --repository-format=docker \
  --location="$REGION" \
  --description="Tournament Engine images"
```

Keep only recent images so storage stays under the free 0.5 GB. Save this as `cleanup-policy.json` (anywhere outside the repo is fine):

```json
[
  {"name": "keep-recent", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 3}},
  {"name": "delete-old", "action": {"type": "Delete"}, "condition": {"olderThan": "7d"}}
]
```

```sh
gcloud artifacts repositories set-cleanup-policies "$REPO" \
  --location="$REGION" --policy=cleanup-policy.json --no-dry-run
```

Keep policies win over delete policies, so the three newest images always stay.

## 4. Build and push the image

Cloud Run runs `linux/amd64`. On an Apple Silicon Mac, `docker build` makes an arm64 image by default, which Cloud Run rejects, so always pass `--platform linux/amd64`:

```sh
export TAG=$(git rev-parse --short HEAD)
docker build --platform linux/amd64 -t "$IMAGE:$TAG" .
docker push "$IMAGE:$TAG"
```

Use a tag per commit rather than only `latest`, so a deploy always names an exact image and a rollback is just redeploying an older tag.

## 5. Store the Neon connection strings in Secret Manager

Two secrets: the pooled URL for the app and the direct URL for migrations. Make sure each ends in `?sslmode=require` (Neon includes it; keep it). `read -s` keeps the value out of your shell history and off the screen. Run these one line at a time: at each `read`, paste the connection string it names and press Enter.

First the **pooled** connection string:

```sh
read -rs POOLED_URL
printf '%s' "$POOLED_URL" | gcloud secrets create database-url --data-file=-
```

Then the **direct** one:

```sh
read -rs DIRECT_URL
printf '%s' "$DIRECT_URL" | gcloud secrets create database-url-direct --data-file=-
unset POOLED_URL DIRECT_URL
```

Create a dedicated runtime service account and let it read only these two secrets (rather than using the default Compute Engine account, which has broad project access):

```sh
gcloud iam service-accounts create "$SA_NAME" --display-name="Tournament Engine (Cloud Run)"

for secret in database-url database-url-direct; do
  gcloud secrets add-iam-policy-binding "$secret" \
    --member="serviceAccount:$SA" \
    --role="roles/secretmanager.secretAccessor"
done
```

To rotate a password later, add a new version (`printf '%s' "$NEW_URL" | gcloud secrets versions add database-url --data-file=-`), redeploy so new instances pick it up, then destroy the old version (`gcloud secrets versions destroy <n> --secret=database-url`).

## 6. Run the migrations

Migrations run **once per deploy, before the new revision takes traffic**, as a Cloud Run job that uses the same image. They are deliberately **not** in the service's start command:

- Cloud Run starts an instance on every cold start and may start several at once when traffic arrives. Migrating in the start command would run Alembic on each of them.
- `python -m app.migrate` takes no lock. On Postgres, two instances upgrading at the same time both try the same DDL: one blocks on the other's locks and then fails ("relation already exists", or a duplicate key on `alembic_version`), so that instance crashes on start. With `max-instances` above 1 that is a real race, not a theory.
- It would also add a Neon round trip (and possibly a Neon wake-up) to every cold start, and an old revision still serving traffic would briefly run against a schema it doesn't know about without any ordering guarantee.

A job gives one run at a known moment, and the deploy only proceeds if it succeeds. (`MIGRATE_ON_START=true` in `.env.example` exists only for the one-container `docker run` case locally; don't set it on Cloud Run.)

Create or update the job to point at the image you just pushed, then run it and wait:

```sh
gcloud run jobs deploy tournament-engine-migrate \
  --image="$IMAGE:$TAG" \
  --region="$REGION" \
  --service-account="$SA" \
  --set-secrets=DATABASE_URL=database-url-direct:latest \
  --args="python,-m,app.migrate" \
  --tasks=1 --max-retries=0 --task-timeout=300s \
  --cpu=1 --memory=512Mi

gcloud run jobs execute tournament-engine-migrate --region="$REGION" --wait
```

The job uses the **direct** Neon URL: PgBouncer in transaction mode (the pooled endpoint) can hand consecutive statements to different server connections, which breaks session state, and Neon recommends direct connections for schema changes. If it was asleep, Neon wakes the compute on connect; that takes a few seconds and is well inside the 300 s task timeout.

If the job fails, read its logs (`gcloud run jobs executions list --job=tournament-engine-migrate --region="$REGION"`, then follow the log link) and **don't** deploy the service.

**Alternative without a job:** run the same image locally against the direct URL. This is fine for a one-off; the deploy script and the automatic deploys use the job.

```sh
read -rs DATABASE_URL && export DATABASE_URL      # the direct URL
docker run --rm -e DATABASE_URL tournament-engine python -m app.migrate
unset DATABASE_URL
```

## 7. Deploy the service

This is the command for the **first** deploy, which creates the service. Later deploys go through the deploy script (by hand or from GitHub Actions), which starts each new revision without traffic and only moves traffic once it passes a check (see [Deploy script](#deploy-script)).

```sh
gcloud run deploy "$SERVICE" \
  --image="$IMAGE:$TAG" \
  --region="$REGION" \
  --service-account="$SA" \
  --set-secrets=DATABASE_URL=database-url:latest \
  --allow-unauthenticated \
  --port=8080 \
  --min-instances=0 \
  --max-instances=2 \
  --cpu=1 \
  --memory=512Mi \
  --concurrency=80 \
  --timeout=60s \
  --cpu-throttling
```

What the settings do:

| Flag | Why |
|---|---|
| `--allow-unauthenticated` | The tournament pages are public. Organizer actions are protected by the admin token, not by Cloud IAM. |
| `--set-secrets=DATABASE_URL=database-url:latest` | Injects the **pooled** Neon URL as the `DATABASE_URL` env var. Only the secret's name is in the service config. |
| `--min-instances=0` | Scales to zero when idle, so an idle app costs nothing. The trade-off is a cold start (a couple of seconds) on the first request after idling. |
| `--max-instances=2` | Caps cost and the number of Neon connections if something hammers the URL. |
| `--cpu=1 --memory=512Mi` | Small and enough for this app. |
| `--cpu-throttling` | Request-based billing: you're billed only while a request is being handled. This is the default; it's spelled out because `--no-cpu-throttling` would bill for the whole instance lifetime. |
| `--timeout=60s` | Plenty for a request even when Neon has to wake up first. The live-updates stream (`/api/tournaments/<id>/live`, TE-11) ends each response after about 45 s to stay inside it, and the browser reconnects. |

### Neon cold starts and Cloud Run startup

Both sides scale to zero, so the first visit after a quiet period can wake both:

- The container starts without touching the database: the SQLAlchemy engine connects lazily, and `/api/health` doesn't query it (see TE-63). So Neon being asleep can't make the container fail Cloud Run's startup check. The default startup probe (a TCP check on the port) is enough; startup takes about a second or two.
- The first request that needs the database waits for Neon to resume, typically under a few seconds. That's well inside `--timeout=60s`. `pool_pre_ping` in `app/db.py` discards connections Neon closed while suspended, so a stale pooled connection doesn't turn into an error.
- Neon's free plan suspends compute after 5 minutes idle. Don't add a keep-alive ping to avoid it: that burns both Neon compute hours and Cloud Run free requests for little benefit.

Optional: to make Cloud Run use the app's own health endpoint, add an HTTP startup probe on `/api/health`, port 8080 (Console: the service, **Edit & deploy new revision**, **Container**, **Health checks**). Keep in mind it only proves the process is up, not that the database is reachable. Don't use `/api/health/ready` as a startup probe: it queries the database, so a slow Neon wake-up could fail a container start.

There are two health endpoints:

| Endpoint | Checks | Used by |
|---|---|---|
| `/api/health` | The process is up. Never touches the database. | Docker `HEALTHCHECK`, an optional startup probe |
| `/api/health/ready` | The database answers and its schema is at this code's newest migration. 503 with a short reason otherwise (details go to the log). | The deploy script, before and after moving traffic |

## 8. Verify

```sh
URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
echo "$URL"
curl -i "$URL/api/health"
curl -i "$URL/api/health/ready"
```

Both should answer `HTTP/2 200` with `{"status":"ok"}` and a `referrer-policy: same-origin` header. `/api/health` only shows the app is running; `/api/health/ready` also reads the database, and answers 503 if it is unreachable or not migrated.

To check that **writes** work, create a tournament and read it back (this needs `jq`, `brew install jq`):

```sh
ID=$(curl -s -X POST "$URL/api/tournaments" -H 'Content-Type: application/json' -d '{"name":"Deploy check","game":"Test","format":"single_elimination"}' | jq -r .id)
echo "$ID"
curl -s "$URL/api/tournaments/$ID/public"
```

Then in a browser:

1. Open `$URL`. The create-tournament page loads.
2. Create a tournament and follow the organizer link. Reload the page on `/t/<id>/manage`: it should load again (deep links are served `index.html`), not show a 404.
3. Open `$URL/t/<id>` on a phone or a private window.
4. Open `$URL/some/missing/page`: the app's own not-found page appears.

If the create request fails with a 500, check the logs: `gcloud run services logs read "$SERVICE" --region="$REGION" --limit=50`. The usual causes are a wrong secret value, a missing `sslmode=require`, or migrations not having run (step 6).

### Rolling back

List the revisions, then send all traffic to the one you want, putting its name in place of `REVISION_NAME`:

```sh
gcloud run revisions list --service="$SERVICE" --region="$REGION"
gcloud run services update-traffic "$SERVICE" --region="$REGION" --to-revisions=REVISION_NAME=100
```

Migrations aren't rolled back automatically. Only roll back the app across a migration if the older code still works with the newer schema. After such a rollback `/api/health/ready` returns 503 ("does not match this version of the app"), which is expected: the older code doesn't know the newer migration.

**Don't `git revert` a migration that has been deployed.** The database stays at that revision, but the reverted code has no file for it, so every later migration job fails with `Can't locate revision identified by '0006'` (for example) and no deploy gets through. It fails safe, since nothing is deployed, but it blocks deploys until fixed. Instead, either:

- revert the behaviour but keep the migration file **and the model changes that go with it** (in `app/models.py`). CI's `test_migrations_match_models` compares the migrated database with the models, so dropping the model columns while the migration still adds them fails the tests. With the migration kept, `/api/health/ready` stays 200; or
- undo the schema change with a new migration, together with the model change.

Pinning traffic to a revision like this means a plain `gcloud run deploy` won't send traffic to its new revision any more. The deploy script moves traffic back to "latest" itself; by hand, run `gcloud run services update-traffic "$SERVICE" --region="$REGION" --to-latest`.

To stop automatic deploys while you sort something out, set the repository variable `DEPLOY_ENABLED` to anything but `true` (see [Automatic deploys](#automatic-deploys-github-actions)).

## Free tier: what is free and what can cost money

Free-tier amounts change; check https://cloud.google.com/free and https://neon.tech/pricing before relying on them. At the time of writing:

**Stays free with the settings above**

- **Cloud Run (service and job), request-based billing:** the monthly free allowance (about 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests) is far more than a demo app uses for normal page loads. With `--min-instances=0` and `--cpu-throttling`, an idle app costs nothing. A migration job run is a few seconds of 1 vCPU. Live updates change this: while any public page is open and visible, its `/live` stream is a request in progress, so an instance stays billed (one instance serves many viewers at once). At 1 vCPU, 180,000 vCPU-seconds is about 50 hours a month of that. The open page also keeps Neon awake and counts against its 5 GB monthly data transfer; see the README's [Live updates decision](../README.md#key-decisions-and-why).
- **Artifact Registry:** 0.5 GB of storage free. The image is about 70 MB compressed, so the cleanup policy (3 newest images) keeps it well under. Pulling the image into Cloud Run in the same region is free.
- **Secret Manager:** 6 active secret versions and 10,000 access operations free per month. Two secrets with one version each, read on instance start, is well within it.
- **Neon free plan:** one project, 0.5 GB storage, a monthly allowance of compute hours with scale-to-zero.
- **Cloud Logging:** the first 50 GiB of logs per month.
- **GitHub Actions:** free for public repositories. Workload Identity Federation costs nothing.

**Can cost money**

- `--min-instances` of 1 or more: an instance stays up all month and is billed for its idle time too (from a few dollars to tens of dollars a month, depending on size).
- `--no-cpu-throttling` (instance-based billing): billed for the instance's whole lifetime, not just requests.
- A high `--max-instances`, or larger `--cpu` / `--memory`, under heavy or abusive traffic.
- Keeping many images in Artifact Registry (beyond 0.5 GB), or pushing to a repo in a different region from the service (cross-region transfer).
- `gcloud run deploy --source .` or `gcloud builds submit`: these build with Cloud Build, which has its own quota. This runbook builds locally to avoid that.
- Internet egress beyond the free amount (1 GiB per month from North America).
- More secret versions than the free 6 (destroy old versions after rotating).
- Going over Neon's free limits (Neon suspends the compute rather than billing you on the free plan).

Set a budget alert so a mistake is noticed early: Console, **Billing**, **Budgets & alerts**, create a budget of, say, $1 with email alerts. A budget alerts; it doesn't stop spending.

## Deploy script

After the one-time setup (steps 1 to 3 and 5), `scripts/deploy-cloud-run.sh` does steps 4, 6 and 7. For a service that already exists it deploys like this, and each failure leaves the previous revision serving:

| Step | If it fails |
|---|---|
| 1. Build and push the image | Nothing has changed. |
| 2. Run the migration job | The upgrade runs in one transaction and rolls back. The service is untouched. |
| 3. Deploy a new revision with `--no-traffic`, tagged `candidate`. First, a `candidate` tag left by an earlier failed deploy is removed. | If the revision doesn't start, no traffic moved. If removing the old tag fails, the deploy stops unless a fresh describe shows the tag gone and the same revisions serving: gcloud also errors there when the service's latest revision never started (an earlier failed deploy), although the tag was removed, and the new revision replaces that one. |
| 4. Check `/api/health/ready` on the candidate's own URL (`https://candidate---...`), up to 6 tries 10 s apart | No traffic moved. The revision keeps the `candidate` tag so you can look at it; the next deploy replaces the tag. Until then the rejected revision is **still publicly reachable** at its `candidate---` URL, against the production database. To take it down sooner: `gcloud run services update-traffic "$SERVICE" --region="$REGION" --remove-tags=candidate`. |
| 5. Move all traffic to the new revision (`--to-latest`) and drop the tag | |
| 6. Check `/api/health/ready` on the service URL | Traffic goes back to the revisions that served before step 5, with the same split. |

**The case in step 3 happened once.** The TE-64 failure tests on December 13, 2026 left a `candidate` tag and a latest revision that never started (image `app:te64-broken`). The next deploy, for PR #14 (run 49163632760, attempt 1), failed at step 3: `update-traffic --remove-tags=candidate` removed the tag but then waited for the whole service to be ready, which the broken revision never was, so gcloud exited with an error and the script stopped. Traffic stayed on `tournament-engine-00002-sem` throughout. Rerunning the job (attempt 2) found no tag and deployed `tournament-engine-00008-yil`. PR #16 then changed the script to describe the service again after such an error and continue only if the tag is gone and the serving split is unchanged; `tests/test_deploy_script.py` reproduces the failure with the fake gcloud.

**Migrations have to work with the previous release.** They run in step 2, so the old revision serves on the new schema until step 5, and again after any rollback. Add columns as nullable or with a default, and remove a column only in a release after the code stopped using it.

If the service doesn't exist yet, step 3 creates it with `--allow-unauthenticated` (step 7 above) and there is nothing to roll back to. For an existing service the script doesn't pass `--allow-unauthenticated`: the public access setting carries over to new revisions, and the GitHub Actions deployer isn't allowed to change IAM.

It reads everything from environment variables, has no account details in it, and by default **only prints** the commands. Add `--run` to run them:

```sh
PROJECT_ID=your-project-id REGION=us-east1 scripts/deploy-cloud-run.sh
PROJECT_ID=your-project-id REGION=us-east1 scripts/deploy-cloud-run.sh --run
```

A `--run` from your machine deploys **your checkout**, including its migrations: they are applied to the production database before any health check. Run it from an up-to-date main (or a commit on top of it that adds no migration).

Run `scripts/deploy-cloud-run.sh --help` for the optional variables (service name, repository, tag, secret names, service account, health check tries). It needs `jq` (`brew install jq`).

## Automatic deploys (GitHub Actions)

The "Deploy to Cloud Run" job in `.github/workflows/tests.yml` runs the deploy script on every push to main (that is, every merged PR):

- It `needs` the three test jobs, so it only runs when all of them pass for that commit. If one fails, the deploy is skipped and the live app stays as it is.
- It stays **skipped until the repository variable `DEPLOY_ENABLED` is `true`**. That lets the workflow be merged before the setup below exists, and it's the switch to pause automatic deploys later.
- One deploy runs at a time and none is cancelled halfway. Every waiting deploy is kept (`queue: max`); when its turn comes, each one that isn't main's newest commit ends with a notice, so the newest commit is the one that deploys.
- It deploys only the commit main points at. Tests for an older commit can finish after a newer one's; deploying the older commit then would put old code on a newer schema, so that run ends with a notice instead.
- It signs in to Google Cloud with **Workload Identity Federation**: GitHub issues the job a short-lived OIDC token, and Google exchanges it for short-lived credentials of a deploy service account. There's no service account key to store, leak or rotate. GitHub only holds the names of the identity provider and the service account, as environment secrets.
- It runs in the GitHub environment `production`, which only accepts deployments from main, and Google only accepts tokens from that environment on main in this repository. A workflow edited on a branch or in a PR can't get the credentials. The two `google-github-actions` steps are pinned to commit SHAs, since they run with those credentials.

### One-time setup

Run these with your own account (a project owner), after steps 1 to 7: the service and the migration job have to exist, because the deployer's roles are granted on them. The commands use the variables from [Before you start](#before-you-start) plus these. Set `GITHUB_REPO` to the repository's `owner/name`; `GITHUB_REPO_ID` is its numeric ID, which stays the same if the repository is renamed or transferred.

```sh
export PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
export GITHUB_REPO=owner/Tournament-Engine
export GITHUB_REPO_ID=$(gh api "repos/$GITHUB_REPO" --jq .id)
export POOL=github-actions
export PROVIDER=tournament-engine
export DEPLOY_SA_NAME=tournament-engine-deploy
export DEPLOY_SA="$DEPLOY_SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
```

**1. Let Google trust GitHub's tokens for this repository, environment and branch only.**

```sh
gcloud services enable sts.googleapis.com iamcredentials.googleapis.com --project="$PROJECT_ID"

gcloud iam workload-identity-pools create "$POOL" \
  --project="$PROJECT_ID" --location=global --display-name="GitHub Actions"

gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" \
  --project="$PROJECT_ID" --location=global --workload-identity-pool="$POOL" \
  --display-name="Tournament Engine deploys" \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id,attribute.ref=assertion.ref,attribute.environment=assertion.environment" \
  --attribute-condition="assertion.repository_id == '$GITHUB_REPO_ID' && assertion.ref == 'refs/heads/main' && assertion.environment == 'production'"
```

**2. Create the deploy service account and give it only what a deploy needs.** In order, the commands below:

1. create the account;
2. let tokens that passed the condition above act as it;
3. let it push images to this one repository;
4. let it deploy and move traffic on the service, and update and run the migration job (granted on those two resources, not the project);
5. create a custom project role with the one permission `run.operations.get`, and give it to the deployer, so gcloud can wait for its changes to finish (see below for why this one has to be on the project);
6. let it start revisions and job runs as the runtime account, and only that one.

```sh
gcloud iam service-accounts create "$DEPLOY_SA_NAME" \
  --project="$PROJECT_ID" --display-name="Tournament Engine deployer (GitHub Actions)"

gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" --project="$PROJECT_ID" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository_id/$GITHUB_REPO_ID"

gcloud artifacts repositories add-iam-policy-binding "$REPO" \
  --project="$PROJECT_ID" --location="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/artifactregistry.writer

gcloud run services add-iam-policy-binding "$SERVICE" \
  --project="$PROJECT_ID" --region="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/run.developer

gcloud run jobs add-iam-policy-binding "$JOB" \
  --project="$PROJECT_ID" --region="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/run.developer

gcloud iam roles create runOperationViewer --project="$PROJECT_ID" \
  --title="Cloud Run operation viewer" --permissions=run.operations.get

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$DEPLOY_SA" \
  --role="projects/$PROJECT_ID/roles/runOperationViewer" --condition=None

gcloud iam service-accounts add-iam-policy-binding "$SA" --project="$PROJECT_ID" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountUser
```

These are the grants Google's Cloud Run docs list for this work: Cloud Run Developer on the service to deploy it ([Deploying](https://cloud.google.com/run/docs/deploying), [Rollbacks and traffic migration](https://cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration)), Cloud Run Developer on the job to update it and manage its executions ([Create jobs](https://cloud.google.com/run/docs/create-jobs), [Manage job executions](https://cloud.google.com/run/docs/managing/job-executions); running it needs Cloud Run Invoker on the job, which Developer includes), and Service Account User on the identity they run as. Because the grants are on the service and the job, delete and recreate either one and you have to grant again; the deploy then fails with a permission error until you do.

Those pages leave out one permission. After `gcloud run deploy` or `gcloud run services update-traffic` changes the service, gcloud waits for Cloud Run's long-running operation (`projects/PROJECT/locations/REGION/operations/ID`) to finish, and reading it needs `run.operations.get`. Operations belong to the project, not to a service or job, so it can't be granted on them: `gcloud iam list-testable-permissions` on the service and the job lists no `run.operations.*` permission. Without it the deploy fails after the change is made, with `Permission 'run.operations.get' denied`. The custom role `runOperationViewer` grants only that permission, on the project. (`roles/run.viewer` on the project would also work, but it can read every Cloud Run service and job.) It is the deployer's only project-level grant.

| Role | On | What it allows |
|---|---|---|
| `roles/artifactregistry.writer` | The `$REPO` repository | Push images and move their tags. It can't delete images or change the repository. |
| `roles/run.developer` | The service `$SERVICE` and the job `$JOB` | Deploy revisions, move traffic, update and run the job. Also, unavoidably with this role: delete the service, the job or revisions, run the job with any command and environment (`run.jobs.runWithOverrides`), and open root shells into running instances (`run.*.sshRoot`). It can't change who may call the service (no `setIamPolicy`), so it can't make the app private or public, and it has no access to other Cloud Run services or jobs. |
| `projects/$PROJECT_ID/roles/runOperationViewer` (custom, only `run.operations.get`) | The project | Read a Cloud Run operation by its name, which is how gcloud waits for a change. An operation's result includes the service or job it changed, so the deployer could read another Cloud Run resource's configuration if it knew a recent operation's ID. It can't list operations, and it can't change anything. |
| `roles/iam.serviceAccountUser` | The runtime account `$SA` only | Cloud Run requires it to run a revision or job as `$SA`. The deployer can't act as any other account. |

What each call in a deploy needs, and where that comes from. This was checked against the gcloud source (SDK 595.0.0), `gcloud iam roles describe` and `gcloud iam list-testable-permissions` on the live service, job and project. Google's API reference doesn't say which permission waiting on an operation checks; `run.operations.get` is the only permission for reading operations, and it's the one named in reports of this failure. Since then the real deployer has used these grants: every push to main from PR #13 (run 49079074427, December 13, 2026) through PR #17 was deployed by it with no permission error. (PR #14's first attempt failed for another reason, described under [Deploy script](#deploy-script).)

| Call | Permission | Granted by |
|---|---|---|
| `google-github-actions/auth` | `iam.serviceAccounts.getAccessToken` on `$DEPLOY_SA` | `roles/iam.workloadIdentityUser` for the provider's tokens |
| `docker push` | Upload to the repository | `roles/artifactregistry.writer` on `$REPO` |
| `gcloud run services describe` | `run.services.get` | Developer on the service |
| `gcloud run jobs deploy` | `run.jobs.get`, `run.jobs.update`, and `iam.serviceAccounts.actAs` on `$SA` | Developer on the job, Service Account User on `$SA` |
| `gcloud run jobs execute --wait` | `run.jobs.run`, then `run.executions.get` while it waits | Developer on the job (executions inherit the job's policy) |
| `gcloud run deploy`, `gcloud run services update-traffic` | `run.services.get`, `run.services.update`, `iam.serviceAccounts.actAs` on `$SA`, then `run.operations.get` while it waits | Developer on the service, Service Account User on `$SA`, `runOperationViewer` on the project |
| gcloud's check that the Cloud Run API is enabled, before `run deploy` and `run jobs deploy` | `serviceusage.services.get` on the project | Not granted: gcloud skips the check when it gets a permission error |
| gcloud's "is the service public" line after `run deploy` | `run.services.getIamPolicy` | Developer on the service (gcloud also skips it on a permission error) |

**What that adds up to: the deployer can read the database URLs and change the production database.** It has no Secret Manager role, but it can run any image (or the migration job with any command) as the runtime account, with the secrets attached, and that account can read them. This is hard to avoid for anything that deploys and migrates. So treat the deploy job as having full access to the production database: anyone who can change what runs in main's deploy job (a merged PR, or a compromised action the job uses) can reach it. What limits that is branch protection on main, the environment's main-only rule, the provider's condition, and the pinned action versions.

The deployer has no key; `gcloud iam service-accounts keys list --iam-account="$DEPLOY_SA" --managed-by=user` should stay empty.

**3. Configure GitHub.** The environment only accepts deployments from main, and the secrets and variables live on it, so only the deploy job sees them.

```sh
gh api -X PUT "repos/$GITHUB_REPO/environments/production" --input - <<'JSON'
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
gh api -X POST "repos/$GITHUB_REPO/environments/production/deployment-branch-policies" \
  -f name=main -f type=branch

gh secret set GCP_WORKLOAD_IDENTITY_PROVIDER --repo "$GITHUB_REPO" --env production \
  --body "projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
gh secret set GCP_DEPLOY_SERVICE_ACCOUNT --repo "$GITHUB_REPO" --env production --body "$DEPLOY_SA"
gh variable set GCP_PROJECT_ID --repo "$GITHUB_REPO" --env production --body "$PROJECT_ID"
gh variable set GCP_REGION --repo "$GITHUB_REPO" --env production --body "$REGION"
```

**4. Turn it on**, last:

```sh
gh variable set DEPLOY_ENABLED --repo "$GITHUB_REPO" --body true
```

The next merge to main deploys. To deploy the current main straight away, re-run its latest workflow run (`gh run list --branch main --limit 1`, then `gh run rerun <id>`); the tests run again first.

### What a failed deploy looks like

The job fails (a red X on the commit in main), its log ends with `DEPLOY FAILED:` and the reason, and the app keeps serving the revisions it served before (see the table under [Deploy script](#deploy-script)). Branch protection doesn't look at this job, so it doesn't block PRs. Fix forward with a new PR, or roll back by hand ([Rolling back](#rolling-back)).

To pause automatic deploys: `gh variable set DEPLOY_ENABLED --repo "$GITHUB_REPO" --body false`.

## Tearing down

```sh
gcloud run services delete "$SERVICE" --region="$REGION"
gcloud run jobs delete "$JOB" --region="$REGION"
gcloud artifacts repositories delete "$REPO" --location="$REGION"
gcloud secrets delete database-url
gcloud secrets delete database-url-direct
gcloud projects remove-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$DEPLOY_SA" \
  --role="projects/$PROJECT_ID/roles/runOperationViewer" --condition=None
gcloud iam roles delete runOperationViewer --project="$PROJECT_ID"
gcloud iam service-accounts delete "$DEPLOY_SA"
gcloud iam workload-identity-pools delete "$POOL" --location=global
gh variable delete DEPLOY_ENABLED --repo "$GITHUB_REPO"
```

A deleted custom role's ID can't be used again for some weeks (Google's docs say up to 44 days). To set the deployer up again within 7 days of deleting it, run `gcloud iam roles undelete runOperationViewer --project="$PROJECT_ID"` instead of `gcloud iam roles create`.

Or delete the whole project: `gcloud projects delete "$PROJECT_ID"`.
