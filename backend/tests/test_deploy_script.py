# AI-generated: this whole file was written by Claude Code (Claude Opus 5.5), in
# TE-16 (PR #13), TE-64 (PR #16). Every commit to it is co-authored by Claude.
# See "AI Assistance" in README.md.

"""scripts/deploy-cloud-run.sh, run against fake gcloud, docker, curl and git.

The fakes keep a small model of a Cloud Run service in a JSON file:
revisions, the traffic split (spec and resolved status), tags and their URLs,
following gcloud's documented behaviour for --no-traffic, --tag, --to-latest,
--to-revisions and --remove-tags. That lets these tests check the order of
the deploy and what each failure leaves serving, without Google Cloud. They
can't show that real gcloud behaves like the model; the deploy docs list what
was checked against the real service.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_DIR = Path(__file__).resolve().parents[2]
SCRIPT = REPO_DIR / "scripts" / "deploy-cloud-run.sh"
SERVICE_URL = "https://tournament-engine.example"

pytestmark = pytest.mark.skipif(
    not (shutil.which("bash") and shutil.which("jq")),
    reason="the deploy script needs bash and jq",
)

FAKE_GCLOUD = r"""
import json, os, sys

STATE = os.environ["FAKE_STATE"]
with open(STATE) as f:
    state = json.load(f)
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["gcloud", *sys.argv[1:]]) + "\n")

args = sys.argv[1:]
flags = {}
positional = []
for arg in args:
    if arg.startswith("--"):
        key, _, value = arg[2:].partition("=")
        flags[key] = value
    else:
        positional.append(arg)
svc = state["service"]


def save():
    with open(STATE, "w") as f:
        json.dump(state, f)


def resolved_traffic():
    out = []
    for entry in svc["traffic"]:
        entry = dict(entry)
        if entry.get("latestRevision"):
            entry["revisionName"] = svc["latestReady"]
        if entry.get("tag"):
            entry["url"] = "https://%s---%s" % (entry["tag"], svc["url"][len("https://"):])
        out.append(entry)
    return out


def saved_then_waited():
    # Real gcloud makes the change, then waits on Cloud Run's operation, which
    # needs run.operations.get on the project. deny_operations fails that wait.
    save()
    if state.get("deny_operations"):
        sys.exit(
            "ERROR: (gcloud.run.%s) PERMISSION_DENIED: Permission "
            "'run.operations.get' denied on resource "
            "'projects/proj/locations/us-east4/operations/op-1'" % positional[1]
        )
    sys.exit(0)


def remove_tags(tags):
    kept = []
    for entry in svc["traffic"]:
        if entry.get("tag") in tags:
            entry = {k: v for k, v in entry.items() if k != "tag"}
            if not entry.get("percent"):
                continue
        kept.append(entry)
    svc["traffic"] = kept


if positional[:2] == ["run", "jobs"]:
    if positional[2] == "execute" and state.get("fail_migration"):
        sys.exit("ERROR: the execution failed")
    sys.exit(0)

assert positional[:2] in (["run", "services"], ["run", "deploy"]), args

if positional[:3] == ["run", "services", "list"]:
    # The CI deployer has no project-level role, so it can't list services.
    sys.exit("ERROR: (gcloud.run.services.list) PERMISSION_DENIED")

if positional[:3] == ["run", "services", "describe"]:
    if state.get("describe_denied"):
        sys.exit(
            "ERROR: (gcloud.run.services.describe) PERMISSION_DENIED: Permission "
            "'run.services.get' denied on resource"
        )
    if not svc["exists"]:
        # gcloud's real message (checked against a missing service).
        sys.exit(
            "ERROR: (gcloud.run.services.describe) Cannot find service [%s]"
            % positional[3]
        )
    print(json.dumps({
        "spec": {"traffic": svc["traffic"]},
        "status": {
            "url": svc["url"],
            "latestCreatedRevisionName": svc["revisions"][-1] if svc["revisions"] else None,
            "latestReadyRevisionName": svc["latestReady"],
            "traffic": resolved_traffic(),
        },
    }))
    sys.exit(0)

if positional[:2] == ["run", "deploy"]:
    if "no-traffic" in flags:
        if not svc["exists"]:
            sys.exit("ERROR: --no-traffic not supported when creating a new service.")
        # gcloud pins LATEST's traffic to the revision that is LATEST now.
        for entry in svc["traffic"]:
            if entry.get("latestRevision"):
                del entry["latestRevision"]
                entry["revisionName"] = svc["latestReady"]
    name = "%s-%05d" % (svc["name"], len(svc["revisions"]) + 1)
    svc["revisions"].append(name)
    if not svc["exists"]:
        svc["exists"] = True
        svc["traffic"] = [{"latestRevision": True, "percent": 100}]
        svc["public"] = "allow-unauthenticated" in flags
    if name in state.get("fails_to_start", []):
        save()
        sys.exit("ERROR: Revision %s is not ready" % name)
    svc["latestReady"] = name
    if "tag" in flags:
        remove_tags([flags["tag"]])
        svc["traffic"].append({"revisionName": name, "tag": flags["tag"]})
    saved_then_waited()

if positional[:3] == ["run", "services", "update-traffic"]:
    if state.get("update_traffic_denied"):
        sys.exit(
            "ERROR: (gcloud.run.services.update-traffic) PERMISSION_DENIED: "
            "Permission 'run.services.update' denied on resource"
        )
    if "remove-tags" in flags:
        remove_tags(flags["remove-tags"].split(","))
    tags = [e for e in svc["traffic"] if not e.get("percent")]
    if "to-latest" in flags:
        svc["traffic"] = [{"latestRevision": True, "percent": 100}] + tags
    elif "to-revisions" in flags:
        split = [pair.split("=") for pair in flags["to-revisions"].split(",")]
        svc["traffic"] = [
            {"revisionName": rev, "percent": int(pct)} for rev, pct in split
        ] + tags
    latest = svc["revisions"][-1]
    if latest in state.get("fails_to_start", []) and latest != svc["latestReady"]:
        # Real gcloud then waits for the whole service to be Ready, which it
        # can't be while its latest revision never started (seen in TE-64).
        # keep_tags_on_failure: the same error, but nothing was changed.
        if not state.get("keep_tags_on_failure"):
            save()
        sys.exit(
            "ERROR: (gcloud.run.services.update-traffic) The user-provided "
            "container failed to start and listen on the port defined provided "
            "by the PORT=8080 environment variable within the allocated timeout."
        )
    saved_then_waited()

sys.exit("fake gcloud: unexpected command %r" % args)
"""

FAKE_CURL = r"""
import json, os, sys

with open(os.environ["FAKE_STATE"]) as f:
    state = json.load(f)
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["curl", *sys.argv[1:]]) + "\n")
svc = state["service"]
url = sys.argv[-1]
base, _, path = url.partition("/api/")

revision = None
via_tag = False
for entry in svc["traffic"]:
    tag = entry.get("tag")
    if tag and base == "https://%s---%s" % (tag, svc["url"][len("https://"):]):
        revision = entry.get("revisionName") or svc["latestReady"]
        via_tag = True
if base == svc["url"]:
    serving = [e for e in svc["traffic"] if e.get("percent")]
    top = max(serving, key=lambda e: e["percent"])
    revision = top.get("revisionName") or svc["latestReady"]
if revision is None:
    sys.exit("curl: (6) Could not resolve host")

unhealthy = state.get("unhealthy", [])
if revision in unhealthy or (not via_tag and revision + "@service" in unhealthy):
    print('{"status":"unavailable","detail":"The database is unreachable."}')
    sys.stderr.write("curl: (22) The requested URL returned error: 503\n")
    sys.exit(22)
print('{"status":"ok"}')
"""

FAKE_LOGGER = r"""
import json, os, sys

with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps([os.path.basename(sys.argv[0]), *sys.argv[1:]]) + "\n")
if sys.argv[1:3] == ["rev-parse", "--short"]:
    print("abc1234")
"""


@pytest.fixture
def deploy(tmp_path):
    """Run the script with --run against the fakes. Returns (result, state,
    commands) with commands as argument lists in order."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, source in [
        ("gcloud", FAKE_GCLOUD),
        ("curl", FAKE_CURL),
        ("docker", FAKE_LOGGER),
        ("git", FAKE_LOGGER),
    ]:
        path = bin_dir / name
        path.write_text(f"#!{sys.executable}\n{source}")
        path.chmod(0o755)
    state_file = tmp_path / "state.json"
    log_file = tmp_path / "log.jsonl"

    def run(state, *args, **env):
        state_file.write_text(json.dumps(state))
        log_file.write_text("")
        result = subprocess.run(
            ["bash", str(SCRIPT), *args],
            env={
                "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                "HOME": str(tmp_path),
                "FAKE_STATE": str(state_file),
                "FAKE_LOG": str(log_file),
                "PROJECT_ID": "proj",
                "REGION": "us-east4",
                "HEALTH_ATTEMPTS": "2",
                "HEALTH_DELAY": "0",
                **env,
            },
            capture_output=True,
            text=True,
            timeout=60,
        )
        commands = [json.loads(line) for line in log_file.read_text().splitlines()]
        return result, json.loads(state_file.read_text()), commands

    return run


def live_service(**extra):
    """A service with one revision taking all traffic through LATEST, as a
    plain `gcloud run deploy` leaves it."""
    return {
        "service": {
            "name": "tournament-engine",
            "exists": True,
            "url": SERVICE_URL,
            "revisions": ["tournament-engine-00001"],
            "latestReady": "tournament-engine-00001",
            "traffic": [{"latestRevision": True, "percent": 100}],
        },
        **extra,
    }


def serving(state) -> dict[str, int]:
    """Which revisions get traffic, after resolving LATEST."""
    svc = state["service"]
    split: dict[str, int] = {}
    for entry in svc["traffic"]:
        if entry.get("percent"):
            name = entry.get("revisionName") or svc["latestReady"]
            split[name] = split.get(name, 0) + entry["percent"]
    return split


def tags(state) -> set[str]:
    return {e["tag"] for e in state["service"]["traffic"] if e.get("tag")}


def gcloud_steps(commands) -> list[str]:
    """The gcloud commands that change something, in order."""
    steps = []
    for command in commands:
        if command[0] != "gcloud":
            continue
        words = [a for a in command[1:] if not a.startswith("--")]
        if words[2:3] in (["list"], ["describe"]):
            continue
        flags = [
            a.split("=")[0]
            for a in command
            if a.split("=")[0]
            in (
                "--no-traffic",
                "--to-latest",
                "--to-revisions",
                "--remove-tags",
                "--allow-unauthenticated",
            )
        ]
        steps.append(" ".join(w for w in words[:3] if w != "tournament-engine"))
        steps[-1] = " ".join([steps[-1], *flags])
    return steps


def health_urls(commands) -> list[str]:
    return [c[-1] for c in commands if c[0] == "curl"]


CANDIDATE_URL = "https://candidate---tournament-engine.example/api/health/ready"
READY_URL = SERVICE_URL + "/api/health/ready"


def test_a_good_deploy_checks_the_candidate_then_moves_traffic(deploy):
    result, state, commands = deploy(live_service(), "--run")

    assert result.returncode == 0, result.stderr
    assert gcloud_steps(commands) == [
        "run jobs deploy",
        "run jobs execute",
        "run deploy --no-traffic",
        "run services update-traffic --to-latest --remove-tags",
    ]
    # Build and push come first, then migrations, then the service.
    assert [c[:2] for c in commands if c[0] == "docker"] == [
        ["docker", "build"],
        ["docker", "push"],
    ]
    programs = [c[0] if c[0] != "gcloud" else " ".join(c[:3]) for c in commands]
    assert programs.index("docker") < programs.index("gcloud run jobs")
    assert health_urls(commands) == [CANDIDATE_URL, READY_URL]
    assert serving(state) == {"tournament-engine-00002": 100}
    # Traffic follows LATEST again, so a plain deploy later still gets traffic.
    assert state["service"]["traffic"] == [{"latestRevision": True, "percent": 100}]
    assert tags(state) == set()
    assert "Deployed tournament-engine-00002: " + SERVICE_URL in result.stdout


def test_the_image_is_tagged_with_the_commit(deploy):
    result, _, commands = deploy(live_service(), "--run")

    image = "us-east4-docker.pkg.dev/proj/tournament-engine/app:abc1234"
    assert ["docker", "push", image] in commands
    deploys = [c for c in commands if c[:2] == ["gcloud", "run"] and "deploy" in c]
    assert all(f"--image={image}" in c for c in deploys)


def test_an_existing_service_keeps_its_iam_policy(deploy):
    _, _, commands = deploy(live_service(), "--run")

    assert not any("--allow-unauthenticated" in c for c in commands)


def test_a_failed_migration_stops_before_the_service(deploy):
    result, state, commands = deploy(live_service(fail_migration=True), "--run")

    assert result.returncode == 1
    assert "migration job failed" in result.stderr
    assert gcloud_steps(commands) == ["run jobs deploy", "run jobs execute"]
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_revision_that_does_not_start_gets_no_traffic(deploy):
    state = live_service(fails_to_start=["tournament-engine-00002"])

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert "didn't start" in result.stderr
    assert "tournament-engine-00001=100 still serving" in result.stderr
    assert health_urls(commands) == []
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_candidate_that_is_not_ready_gets_no_traffic(deploy):
    state = live_service(unhealthy=["tournament-engine-00002"])

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert "No traffic was moved" in result.stderr
    # Tried HEALTH_ATTEMPTS times on the candidate's URL, never the service's.
    assert health_urls(commands) == [CANDIDATE_URL, CANDIDATE_URL]
    assert gcloud_steps(commands)[-1] == "run deploy --no-traffic"
    assert serving(state) == {"tournament-engine-00001": 100}
    # Left tagged for debugging.
    assert tags(state) == {"candidate"}


def test_the_next_deploy_replaces_a_leftover_candidate(deploy):
    _, state, _ = deploy(live_service(unhealthy=["tournament-engine-00002"]), "--run")
    state["unhealthy"] = []

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 0, result.stderr
    assert gcloud_steps(commands)[2:] == [
        "run services update-traffic --remove-tags",
        "run deploy --no-traffic",
        "run services update-traffic --to-latest --remove-tags",
    ]
    assert serving(state) == {"tournament-engine-00003": 100}
    assert tags(state) == set()


def test_rolls_back_when_the_service_url_is_not_ready_after_the_switch(deploy):
    state = live_service(unhealthy=["tournament-engine-00002@service"])

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert "Traffic is back on tournament-engine-00001=100" in result.stderr
    assert gcloud_steps(commands)[-2:] == [
        "run services update-traffic --to-latest --remove-tags",
        "run services update-traffic --to-revisions",
    ]
    assert "--to-revisions=tournament-engine-00001=100" in commands[-1]
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_rollback_restores_a_traffic_split(deploy):
    state = live_service(unhealthy=["tournament-engine-00003@service"])
    svc = state["service"]
    svc["revisions"].append("tournament-engine-00002")
    svc["latestReady"] = "tournament-engine-00002"
    svc["traffic"] = [
        {"revisionName": "tournament-engine-00001", "percent": 20},
        {"latestRevision": True, "percent": 80},
    ]

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert any(
        "--to-revisions=tournament-engine-00001=20,tournament-engine-00002=80" in c
        for c in commands
    )
    assert serving(state) == {
        "tournament-engine-00001": 20,
        "tournament-engine-00002": 80,
    }


def test_ci_refuses_to_create_the_service(deploy):
    state = live_service()
    state["service"].update(exists=False, revisions=[], latestReady=None, traffic=[])

    result, state, commands = deploy(state, "--run", REQUIRE_EXISTING_SERVICE="1")

    assert result.returncode == 1
    assert "doesn't exist" in result.stderr
    assert not state["service"]["exists"]
    # Stopped before building, migrating or deploying anything.
    assert gcloud_steps(commands) == []
    assert not [c for c in commands if c[0] == "docker"]


def test_stops_before_changing_anything_if_it_cannot_read_the_service(deploy):
    result, state, commands = deploy(
        live_service(describe_denied=True), "--run", REQUIRE_EXISTING_SERVICE="1"
    )

    assert result.returncode == 1
    assert "PERMISSION_DENIED" in result.stderr
    assert "Nothing was changed" in result.stderr
    assert gcloud_steps(commands) == []
    assert not [c for c in commands if c[0] == "docker"]
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_first_deploy_by_hand_creates_a_public_service(deploy):
    state = live_service()
    state["service"].update(exists=False, revisions=[], latestReady=None, traffic=[])

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 0, result.stderr
    assert gcloud_steps(commands)[-1] == "run deploy --allow-unauthenticated"
    assert state["service"]["public"]
    assert health_urls(commands) == [READY_URL]


def test_without_run_it_only_prints(deploy):
    result, state, commands = deploy(live_service())

    assert result.returncode == 0, result.stderr
    # Only git (the image tag and the clean-tree warning), nothing else ran.
    assert {c[0] for c in commands} == {"git"}
    assert "--no-traffic" in result.stdout
    assert "--to-latest" in result.stdout
    assert "/api/health/ready" in result.stdout
    assert "Printed only" in result.stdout
    assert serving(state) == {"tournament-engine-00001": 100}


def test_writes_the_url_for_github_actions(deploy, tmp_path):
    output = tmp_path / "github_output"

    result, _, _ = deploy(live_service(), "--run", GITHUB_OUTPUT=str(output))

    assert result.returncode == 0, result.stderr
    assert output.read_text() == f"url={SERVICE_URL}\n"


def test_a_deploy_gcloud_cannot_wait_for_moves_no_traffic(deploy):
    # Real gcloud makes the change, then waits on the operation; without
    # run.operations.get on the project that wait fails.
    result, state, commands = deploy(live_service(deny_operations=True), "--run")

    assert result.returncode == 1
    assert "run.operations.get" in result.stderr
    assert "DEPLOY FAILED: the new revision didn't start, or gcloud couldn't wait" in (
        result.stderr
    )
    assert "tournament-engine-00001=100 still serving" in result.stderr
    assert health_urls(commands) == []
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_leftover_tag_that_cannot_be_removed_stops_the_deploy(deploy):
    _, state, _ = deploy(live_service(unhealthy=["tournament-engine-00002"]), "--run")
    state.update(unhealthy=[], update_traffic_denied=True)

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert "DEPLOY FAILED: couldn't remove the candidate tag" in result.stderr
    assert "tournament-engine-00001=100 still serving" in result.stderr
    assert gcloud_steps(commands)[-1] == "run services update-traffic --remove-tags"
    assert serving(state) == {"tournament-engine-00001": 100}


def test_a_revision_that_never_started_does_not_block_removing_the_tag(deploy):
    # Production after TE-64: a candidate left tagged by a failed health check,
    # then a later revision that never started, so the service isn't Ready and
    # gcloud's update-traffic fails after it has removed the tag.
    state = live_service(fails_to_start=["tournament-engine-00003"])
    svc = state["service"]
    svc["revisions"] += ["tournament-engine-00002", "tournament-engine-00003"]
    svc["latestReady"] = "tournament-engine-00002"
    svc["traffic"] = [
        {"revisionName": "tournament-engine-00001", "percent": 100},
        {"revisionName": "tournament-engine-00002", "tag": "candidate"},
    ]

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 0, result.stderr
    assert "failed to start" in result.stderr
    assert "carrying on" in result.stderr
    assert gcloud_steps(commands)[2:] == [
        "run services update-traffic --remove-tags",
        "run deploy --no-traffic",
        "run services update-traffic --to-latest --remove-tags",
    ]
    assert health_urls(commands) == [CANDIDATE_URL, READY_URL]
    assert serving(state) == {"tournament-engine-00004": 100}
    assert tags(state) == set()


def test_a_failed_tag_removal_that_left_the_tag_stops_the_deploy(deploy):
    # Same failure from gcloud, but the tag is still there: stop as before.
    _, state, _ = deploy(live_service(unhealthy=["tournament-engine-00002"]), "--run")
    state.update(unhealthy=[], fails_to_start=["tournament-engine-00003"])
    state["service"]["revisions"].append("tournament-engine-00003")
    state["keep_tags_on_failure"] = True

    result, state, commands = deploy(state, "--run")

    assert result.returncode == 1
    assert "DEPLOY FAILED: couldn't remove the candidate tag" in result.stderr
    assert gcloud_steps(commands)[-1] == "run services update-traffic --remove-tags"
    assert serving(state) == {"tournament-engine-00001": 100}
    assert tags(state) == {"candidate"}
