#!/usr/bin/env bash
# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5),
# in TE-14 (PR #8), TE-16 (PR #13), TE-64 (PR #16). Every commit to it is
# co-authored by Claude. See "AI Assistance" in README.md.

# Build, push, migrate and deploy Tournament Engine to Cloud Run.
#
# Does steps 4, 6 and 7 of docs/deploy.md. The one-time setup (project, APIs,
# Artifact Registry repo, secrets, service account) must already be done. The
# GitHub Actions deploy job runs this on every merge to main
# (.github/workflows/tests.yml); you can also run it by hand.
#
# The order, and what a failure at each step leaves behind:
#
#   1. Build and push the image.         Nothing has changed yet.
#   2. Run the migrations (Cloud Run     The upgrade runs in one transaction and
#      job, direct Neon URL).            rolls back; the service is untouched.
#   3. Deploy a new revision with no     If it doesn't start, the revisions that
#      traffic, tagged "candidate".      were serving keep serving.
#   4. Check /api/health/ready on the    Fails: no traffic was moved. The
#      candidate's own URL.              candidate keeps its tag for debugging.
#   5. Move all traffic to the new revision.
#   6. Check /api/health/ready on the    Fails: traffic goes back to the
#      service URL.                      revisions that were serving before.
#
# Migrations are not rolled back. A migration has to keep working with the
# previous release's code, which serves on the new schema from step 2 until
# step 5, and again after any rollback.
#
# If the service doesn't exist yet, step 3 is a plain first deploy (public,
# with --allow-unauthenticated) followed by step 6, and there is nothing to
# roll back to.
#
# By default this only PRINTS the commands. Pass --run to execute them.
# Nothing account-specific is stored here: everything comes from env vars.
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: PROJECT_ID=... REGION=... scripts/deploy-cloud-run.sh [--run]

Without --run the commands are printed, not executed.

Required:
  PROJECT_ID        Google Cloud project ID
  REGION            Cloud Run / Artifact Registry region, e.g. us-east1

Optional (defaults in brackets):
  REPO              Artifact Registry repository [tournament-engine]
  SERVICE           Cloud Run service name [tournament-engine]
  JOB               Cloud Run migration job name [tournament-engine-migrate]
  SA                Runtime service account
                    [tournament-engine-run@$PROJECT_ID.iam.gserviceaccount.com]
  TAG               Image tag [git short SHA]
  APP_SECRET        Secret with the pooled Neon URL [database-url]
  MIGRATE_SECRET    Secret with the direct Neon URL [database-url-direct]
  MAX_INSTANCES     [2]
  CANDIDATE_TAG     Traffic tag for the new revision before it gets traffic
                    [candidate]
  HEALTH_PATH       Readiness path to check [/api/health/ready]
  HEALTH_ATTEMPTS   Tries before a check fails [6]
  HEALTH_DELAY      Seconds between tries [10]
  HEALTH_TIMEOUT    Seconds per try [30]
  REQUIRE_EXISTING_SERVICE
                    1 to refuse to create the service (CI sets this) [0]
USAGE
}

EXECUTE=0
case "${1:-}" in
    --run) EXECUTE=1 ;;
    -h | --help) usage; exit 0 ;;
    "") ;;
    *) usage >&2; exit 2 ;;
esac

: "${PROJECT_ID:?Set PROJECT_ID (see --help)}"
: "${REGION:?Set REGION (see --help)}"
REPO="${REPO:-tournament-engine}"
SERVICE="${SERVICE:-tournament-engine}"
JOB="${JOB:-tournament-engine-migrate}"
SA="${SA:-tournament-engine-run@$PROJECT_ID.iam.gserviceaccount.com}"
TAG="${TAG:-$(git rev-parse --short HEAD)}"
APP_SECRET="${APP_SECRET:-database-url}"
MIGRATE_SECRET="${MIGRATE_SECRET:-database-url-direct}"
MAX_INSTANCES="${MAX_INSTANCES:-2}"
CANDIDATE_TAG="${CANDIDATE_TAG:-candidate}"
HEALTH_PATH="${HEALTH_PATH:-/api/health/ready}"
HEALTH_ATTEMPTS="${HEALTH_ATTEMPTS:-6}"
HEALTH_DELAY="${HEALTH_DELAY:-10}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-30}"
REQUIRE_EXISTING_SERVICE="${REQUIRE_EXISTING_SERVICE:-0}"
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/app:$TAG"
WHERE=(--project="$PROJECT_ID" --region="$REGION")

cd "$(dirname "$0")/.."

if [ -n "$(git status --porcelain)" ]; then
    echo "warning: the working tree has uncommitted changes; tag $TAG won't match the image contents" >&2
fi

if [ "$EXECUTE" = 1 ] && ! command -v jq >/dev/null; then
    echo "error: jq is needed to read the service's traffic (brew install jq)" >&2
    exit 1
fi

run() {
    printf '+'
    printf ' %q' "$@"
    printf '\n'
    if [ "$EXECUTE" = 1 ]; then
        "$@"
    fi
}

fail() {
    echo >&2
    echo "DEPLOY FAILED: $*" >&2
    exit 1
}

describe_service() {
    gcloud run services describe "$SERVICE" "${WHERE[@]}" --format=json
}

# Which revisions get traffic in a describe_service JSON, as REVISION=PERCENT,...
serving_split() {
    jq -r '[.status.traffic[]? | select((.percent // 0) > 0)]
        | group_by(.revisionName)
        | map("\(.[0].revisionName)=\(map(.percent) | add)")
        | join(",")'
}

# How many traffic entries in a describe_service JSON hold the candidate tag.
tag_count() {
    jq -r --arg tag "$CANDIDATE_TAG" '[.spec.traffic[]? | select(.tag == $tag)] | length'
}

# Retries, because the first request may wait for a cold start and for Neon
# to wake up. --fail-with-body prints the 503's reason.
check_ready() {
    local url="$1$HEALTH_PATH" attempt
    printf '+ curl --fail-with-body -sS --max-time %q %q\n' "$HEALTH_TIMEOUT" "$url"
    [ "$EXECUTE" = 1 ] || return 0
    for attempt in $(seq 1 "$HEALTH_ATTEMPTS"); do
        if curl --fail-with-body -sS --max-time "$HEALTH_TIMEOUT" "$url"; then
            echo
            return 0
        fi
        echo
        echo "  not ready ($attempt/$HEALTH_ATTEMPTS)" >&2
        if [ "$attempt" -lt "$HEALTH_ATTEMPTS" ]; then
            sleep "$HEALTH_DELAY"
        fi
    done
    return 1
}

# Before changing anything: does the service exist? describe rather than
# list, because the CI deployer's role is on the service, not the project, so
# it can't list services. Only gcloud's not-found message means "doesn't
# exist"; any other error (no permission, wrong project) stops here.
if [ "$EXECUTE" = 1 ]; then
    if describe_error=$(gcloud run services describe "$SERVICE" "${WHERE[@]}" --format='value(metadata.name)' 2>&1 >/dev/null); then
        service_exists=1
    elif grep -qF "Cannot find service [$SERVICE]" <<<"$describe_error"; then
        service_exists=0
    else
        printf '%s\n' "$describe_error" >&2
        fail "couldn't read service $SERVICE in $PROJECT_ID/$REGION (see the error above). Nothing was changed."
    fi
else
    echo "# (assuming the service exists; a first deploy is a plain public deploy)"
    service_exists=1
fi
if [ "$service_exists" = 0 ] && [ "$REQUIRE_EXISTING_SERVICE" = 1 ]; then
    fail "service $SERVICE doesn't exist in $PROJECT_ID/$REGION. Create it once by hand (docs/deploy.md, step 7). Nothing was changed."
fi

# Step 4: build for Cloud Run's platform (needed on Apple Silicon) and push.
run docker build --platform linux/amd64 -t "$IMAGE" .
run docker push "$IMAGE"

# Step 6: migrate once, with the direct Neon URL, before the new revision.
run gcloud run jobs deploy "$JOB" "${WHERE[@]}" \
    --image="$IMAGE" \
    --service-account="$SA" \
    --set-secrets="DATABASE_URL=$MIGRATE_SECRET:latest" \
    --args="python,-m,app.migrate" \
    --tasks=1 --max-retries=0 --task-timeout=300s \
    --cpu=1 --memory=512Mi
run gcloud run jobs execute "$JOB" "${WHERE[@]}" --wait ||
    fail "the migration job failed, so the service was not touched. Read the job's logs: gcloud run jobs executions list --job=$JOB --project=$PROJECT_ID --region=$REGION"

# Step 7: deploy with free-tier settings and the pooled Neon URL. Not
# --allow-unauthenticated on an existing service: its IAM policy carries over
# to new revisions, and the CI deployer isn't allowed to change it.
DEPLOY_FLAGS=(
    "${WHERE[@]}"
    --image="$IMAGE"
    --service-account="$SA"
    --set-secrets="DATABASE_URL=$APP_SECRET:latest"
    --port=8080
    --min-instances=0 --max-instances="$MAX_INSTANCES"
    --cpu=1 --memory=512Mi
    --concurrency=80 --timeout=60s
    --cpu-throttling
)

if [ "$service_exists" = 0 ]; then
    run gcloud run deploy "$SERVICE" "${DEPLOY_FLAGS[@]}" --allow-unauthenticated ||
        fail "the first revision of $SERVICE didn't start."
    service_url=$(describe_service | jq -r '.status.url')
    check_ready "$service_url" ||
        fail "$service_url$HEALTH_PATH isn't ready. This was the first deploy, so there was nothing to roll back to."
    echo "Deployed: $service_url"
    exit 0
fi

# Which revisions serve now, as REVISION=PERCENT,... for a rollback.
if [ "$EXECUTE" = 1 ]; then
    before=$(describe_service)
    service_url=$(jq -r '.status.url' <<<"$before")
    previous=$(serving_split <<<"$before")
    stale_tag=$(tag_count <<<"$before")
    echo "Serving now: ${previous:-nothing}"
else
    service_url="<service URL>"
    previous="<revisions serving now>"
    stale_tag=0
fi

# A candidate left over from a failed deploy still holds the tag.
# gcloud makes the change, then waits for the whole service to be Ready. If
# the service's latest revision is one that never started (an earlier failed
# deploy), that wait fails although the tag is gone: the deploy below replaces
# that revision, so carry on, but only if the tag really is gone and the same
# revisions still serve.
if [ "$stale_tag" != 0 ]; then
    if ! run gcloud run services update-traffic "$SERVICE" "${WHERE[@]}" --remove-tags="$CANDIDATE_TAG"; then
        recheck=$(describe_service) &&
            [ "$(tag_count <<<"$recheck")" = 0 ] &&
            [ "$(serving_split <<<"$recheck")" = "$previous" ] ||
            fail "couldn't remove the $CANDIDATE_TAG tag left by an earlier deploy (see gcloud's error above). The migrations have run; no traffic was moved: ${previous:-the previous revisions} still serving."
        echo "The $CANDIDATE_TAG tag is gone and $previous still serves, so gcloud's error above was only its wait for the service; carrying on." >&2
    fi
fi

# gcloud makes the change, then waits for Cloud Run's operation to finish,
# which needs run.operations.get on the project (docs/deploy.md). So a
# failure here can also mean the revision exists but gcloud couldn't wait.
run gcloud run deploy "$SERVICE" "${DEPLOY_FLAGS[@]}" --no-traffic --tag="$CANDIDATE_TAG" ||
    fail "the new revision didn't start, or gcloud couldn't wait for it (see gcloud's error above). No traffic was moved: ${previous:-the previous revisions} still serving."

if [ "$EXECUTE" = 1 ]; then
    after=$(describe_service)
    revision=$(jq -r '.status.latestCreatedRevisionName' <<<"$after")
    candidate_url=$(jq -r --arg tag "$CANDIDATE_TAG" \
        '[.status.traffic[]? | select(.tag == $tag) | .url][0] // empty' <<<"$after")
    [ -n "$candidate_url" ] ||
        fail "revision $revision has no $CANDIDATE_TAG URL. No traffic was moved: $previous still serving."
else
    revision="<new revision>"
    candidate_url="<$CANDIDATE_TAG URL>"
fi

check_ready "$candidate_url" ||
    fail "revision $revision isn't ready at $candidate_url$HEALTH_PATH. No traffic was moved: $previous still serving. The revision keeps the $CANDIDATE_TAG tag so you can look at it; the next deploy replaces it."

# --to-latest rather than pinning the revision, so a later plain
# `gcloud run deploy` (docs/deploy.md, step 7) still sends traffic to its
# new revision.
run gcloud run services update-traffic "$SERVICE" "${WHERE[@]}" --to-latest --remove-tags="$CANDIDATE_TAG" ||
    fail "couldn't move traffic to $revision. Check which revision serves: gcloud run services describe $SERVICE --project=$PROJECT_ID --region=$REGION"

if ! check_ready "$service_url"; then
    if [ -z "$previous" ]; then
        fail "$service_url$HEALTH_PATH isn't ready after moving traffic to $revision, and no revision was serving before, so there is nothing to roll back to."
    fi
    echo "Rolling back to $previous" >&2
    run gcloud run services update-traffic "$SERVICE" "${WHERE[@]}" --to-revisions="$previous" ||
        fail "$revision isn't ready and the ROLLBACK FAILED. Roll back by hand: gcloud run services update-traffic $SERVICE --project=$PROJECT_ID --region=$REGION --to-revisions=$previous"
    fail "$service_url$HEALTH_PATH isn't ready after moving traffic to $revision. Traffic is back on $previous."
fi

if [ "$EXECUTE" = 1 ]; then
    echo "Deployed $revision: $service_url"
    if [ -n "${GITHUB_OUTPUT:-}" ]; then
        echo "url=$service_url" >>"$GITHUB_OUTPUT"
    fi
else
    echo
    echo "Printed only. Re-run with --run to execute."
fi
