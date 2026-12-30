#!/usr/bin/env python3
"""Ollie watch - the 15-minute caretaker for the build and play-test CI.

Run by .github/workflows/ollie-watch.yml. One pass:
  * a run in flight -> say where each job is;
  * a run that died without ever getting a runner -> dispatch a fresh one;
  * a run that finished -> read the play-test log, screenshots and latest
    release, and record the verdict;
  * write the picture into one rolling issue ("Ollie watch") and into
    watch-status/status.md + status.json (published to the `watch` release),
    commenting on the issue only when the run state changes so the phone gets
    one ping per event.

Stdlib only. Needs GH_TOKEN (actions: write, contents: write, issues: write)
and GITHUB_REPOSITORY.
"""

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.github.com"
WORKFLOW = "build.yml"
ISSUE_TITLE = "Ollie watch"
STATE_MARKER = "<!-- ollie-watch-state: "
STATUS_DIR = Path("watch-status")
REQUEST_TIMEOUT = 60
MAX_LOOP_RUNS = 5              # newest runs examined per pass
MAX_LOG_BYTES = 512 * 1024     # run.log is a few KB; the cap guards outside data
MAX_SHOTS_LISTED = 5           # screenshot links that fit on the issue cleanly

TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
REPO = os.environ.get("GITHUB_REPOSITORY", "")


def utc_stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def request(url, method="GET", body=None, accept="application/vnd.github+json",
            timeout=REQUEST_TIMEOUT, limit=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": accept, "User-Agent": "ollie-watch"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(limit) if limit else resp.read()


def api(path, method="GET", body=None, optional=False):
    try:
        raw = request(API + path, method=method, body=body)
    except urllib.error.HTTPError as exc:
        detail = f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:240]}"
        if optional:
            print(f"optional call failed: {method} {path} -> {detail}")
            return None
        raise SystemExit(f"{method} {path} -> {detail}")
    except urllib.error.URLError as exc:
        if optional:
            print(f"optional call failed: {method} {path} -> {exc.reason}")
            return None
        raise SystemExit(f"{method} {path} -> {exc.reason}")
    return json.loads(raw.decode() or "{}")


def job_state(jobs, prefixes, exclude=None):
    for prefix in prefixes:
        for job in jobs:
            name = (job.get("name") or "").lower()
            if exclude and exclude in name:
                continue
            if name.startswith(prefix):
                if job.get("status") != "completed":
                    return job.get("status") or "waiting"
                return job.get("conclusion") or "completed"
    return "not started"


def failed_step(jobs):
    for job in jobs:
        if job.get("conclusion") in (None, "success", "skipped"):
            continue
        for step in job.get("steps") or []:
            if step.get("conclusion") not in (None, "success", "skipped"):
                return f"{job['name']} / {step['name']} ({step.get('conclusion')})"
        return f"{job['name']} ({job.get('conclusion')})"
    return None


def never_got_a_runner(run, jobs):
    """A run killed before any step ran never had a runner: worth another go."""
    if run.get("status") != "completed":
        return False
    if run.get("conclusion") not in ("failure", "timed_out", "startup_failure"):
        return False
    return sum(len(job.get("steps") or []) for job in jobs) == 0


def log_facts(log_text):
    vi = re.findall(r"vi:\s*([0-9.]+)\s*fields a second", log_text)
    errors = []
    for line in log_text.splitlines():
        if re.search(r"\b(panic|fatal|crash|stop:)", line, re.I):
            errors.append(line.strip()[:160])
            if len(errors) >= 4:
                break
    return {"booted": "running from" in log_text, "vi": vi[-1] if vi else None, "errors": errors}


def shot_number(name):
    match = re.search(r"shot-(\d+)", name or "")
    return int(match.group(1)) if match else 9999


def asset_bytes(asset, limit):
    raw = request(f"{API}/repos/{REPO}/releases/assets/{asset['id']}",
                  accept="application/octet-stream", limit=limit + 1)
    return raw if len(raw) <= limit else None


def playtest_evidence(run):
    """Play-test release files written by this run (only if its publish step ran)."""
    release = api(f"/repos/{REPO}/releases/tags/playtest", optional=True) or {}
    fresh_after = run.get("created_at") or ""
    fresh = [a for a in release.get("assets", []) if (a.get("updated_at") or "") >= fresh_after]
    log_asset = next((a for a in fresh if a.get("name") == "run.log"), None)
    log_text = ""
    if log_asset and (log_asset.get("size") or 0) <= MAX_LOG_BYTES:
        try:
            log_text = (asset_bytes(log_asset, MAX_LOG_BYTES) or b"").decode(errors="replace")
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            print(f"run.log download failed: {exc}")
    shots = sorted((a for a in fresh if (a.get("name") or "").endswith(".png")),
                   key=lambda a: shot_number(a.get("name")))
    return {"fresh": bool(fresh), "facts": log_facts(log_text), "shots": shots}


def latest_release_summary():
    release = api(f"/repos/{REPO}/releases/tags/latest", optional=True)
    if not release:
        return "no `latest` release"
    assets = release.get("assets", [])
    names = [a.get("name") or "" for a in assets]
    single = "wii-sports-resort-pc-windows.zip" in names and not any(
        n.startswith("wii-sports-resort-pc-windows.zip.") for n in names)
    if single:
        size = next(a["size"] for a in assets if a.get("name") == "wii-sports-resort-pc-windows.zip")
        return f"single zip ({size // 1048576} MB)"
    parts = [a for a in assets if ".zip." in (a.get("name") or "")]
    if parts:
        total = sum(a.get("size") or 0 for a in parts)
        return f"split in {len(parts)} part(s) ({total // 1048576} MB)"
    return "no Windows zip yet"


def run_verdict(run, jobs):
    """(verdict, detail, evidence) from what the finished run left behind."""
    if run.get("status") != "completed":
        return None, [], {}
    if run.get("conclusion") != "success":
        failed = failed_step(jobs)
        return (f"failed at {failed}" if failed else str(run.get("conclusion"))), [], {}
    evidence = playtest_evidence(run)
    facts = evidence["facts"]
    detail = []
    if facts.get("vi"):
        detail.append(f"{facts['vi']} Hz")
    if evidence["shots"]:
        detail.append(f"{len(evidence['shots'])} shots")
    if facts.get("errors"):
        detail.append("log errors: " + "; ".join(facts["errors"][:2]))
    if not evidence["fresh"]:
        detail.append("play-test assets older than this run")
    if facts.get("booted"):
        verdict = "booted (running from 80004050)" if not facts.get("errors") else "booted with log errors"
    elif evidence["fresh"]:
        verdict = "no boot line in run.log"
    else:
        verdict = "no fresh play-test log"
    return verdict, detail, evidence


def next_step(run, jobs, dispatched):
    if dispatched:
        return (f"Run #{run.get('run_number')} died before getting a runner; a fresh run was "
                "dispatched - this issue updates on the next pass.")
    if run.get("status") != "completed":
        linux = job_state(jobs, ["linux"])
        windows = job_state(jobs, ["windows build"], exclude="wine")
        return f"Waiting on run #{run.get('run_number')} - Linux: {linux}, Windows: {windows}."
    if run.get("conclusion") == "success":
        return ("Green run. Read the verdict and the shots above; the Windows zip sits on the "
                "`latest` release.")
    failed = failed_step(jobs)
    if failed:
        return f"Need a fix: {failed}. The job log is on the run's Actions page."
    return f"Run #{run.get('run_number')} ended {run.get('conclusion')} - open the Actions page."


def find_issue():
    issues = api(f"/repos/{REPO}/issues?state=open&per_page=100")
    for issue in issues:
        if issue.get("title") == ISSUE_TITLE and "pull_request" not in issue:
            return issue
    return None


def parse_state(body):
    start = body.find(STATE_MARKER)
    end = body.find(" -->", start + len(STATE_MARKER)) if start >= 0 else -1
    if start < 0 or end < 0:
        return {}
    try:
        return json.loads(body[start + len(STATE_MARKER):end])
    except json.JSONDecodeError:
        return {}


def compose_body(run, jobs, verdict, detail, evidence, dispatched, state):
    lines = [STATE_MARKER + json.dumps(state, separators=(",", ":")) + " -->", ""]
    status = str(run.get("status") or "unknown")
    if run.get("status") == "completed":
        status += " / " + str(run.get("conclusion"))
    lines.append(f"**Ollie watch** - checked {utc_stamp()} - "
                 f"[run #{run.get('run_number')}]({run.get('html_url')}) "
                 f"`{(run.get('head_sha') or '')[:7]}` - {status}")
    lines.append("")
    lines.append("| Check | State |")
    lines.append("|---|---|")
    lines.append(f"| Linux play test | {job_state(jobs, ['linux'])} |")
    lines.append(f"| Windows build | {job_state(jobs, ['windows build'], exclude='wine')} |")
    lines.append(f"| Wine smoke | {job_state(jobs, ['windows build under wine', 'wine'])} |")
    lines.append(f"| Latest release | {latest_release_summary()} |")
    if verdict:
        note = f" ({', '.join(detail)})" if detail else ""
        lines.append(f"| Verdict | {verdict}{note} |")
    shots = evidence.get("shots") or []
    if shots:
        links = " - ".join(f"[{a.get('name')}]({a.get('browser_download_url')})"
                           for a in shots[-MAX_SHOTS_LISTED:])
        lines.append("")
        lines.append(f"Shots: {links}")
    lines.append("")
    lines.append(f"**Next:** {next_step(run, jobs, dispatched)}")
    return "\n".join(lines) + "\n"


def compose_comment(run, verdict, detail, dispatched):
    status = f"run #{run.get('run_number')} {run.get('status')}"
    if run.get("status") == "completed":
        status += f"/{run.get('conclusion')}"
    if dispatched:
        return f"Ollie watch: {status} - died before getting a runner, fresh run dispatched."
    if verdict:
        note = f" ({', '.join(detail)})" if detail else ""
        return f"Ollie watch: {status} - {verdict}{note}."
    return f"Ollie watch: {status}."


def write_status_files(run, jobs, verdict, detail, evidence, dispatched, body):
    STATUS_DIR.mkdir(exist_ok=True)
    facts = evidence.get("facts") or {}
    status = {
        "checked_at": utc_stamp(),
        "repository": REPO,
        "run": {k: run.get(k) for k in ("id", "run_number", "status", "conclusion",
                                        "head_sha", "html_url", "created_at", "updated_at")},
        "jobs": {job.get("name"): (job.get("conclusion") or job.get("status")) for job in jobs},
        "playtest": {
            "fresh": bool(evidence.get("fresh")),
            "shots": len(evidence.get("shots") or []),
            "booted": bool(facts.get("booted")),
            "vi_hz": facts.get("vi"),
            "errors": facts.get("errors") or [],
        },
        "verdict": verdict,
        "detail": detail,
        "dispatched": dispatched,
        "latest_release": latest_release_summary(),
        "next": next_step(run, jobs, dispatched),
    }
    visible = "\n".join(l for l in body.splitlines()
                        if not l.startswith("<!-- ollie-watch-state:")) + "\n"
    (STATUS_DIR / "status.md").write_text(visible, encoding="utf-8")
    (STATUS_DIR / "status.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    return status


def main():
    if not TOKEN or not REPO:
        raise SystemExit("GH_TOKEN and GITHUB_REPOSITORY are required")
    runs = api(f"/repos/{REPO}/actions/workflows/{WORKFLOW}/runs?per_page={MAX_LOOP_RUNS}")
    runs = runs.get("workflow_runs", [])
    if not runs:
        raise SystemExit(f"no {WORKFLOW} runs found in {REPO}")
    run = runs[0]
    active = next((r for r in runs if r.get("status") != "completed"), None)
    jobs = api(f"/repos/{REPO}/actions/runs/{run['id']}/jobs?per_page=50").get("jobs", [])

    issue = find_issue()
    state = parse_state((issue or {}).get("body") or "")
    dispatched = False
    if active is None and never_got_a_runner(run, jobs):
        branch = (api(f"/repos/{REPO}", optional=True) or {}).get("default_branch") or "main"
        api(f"/repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches", method="POST",
            body={"ref": branch})
        dispatched = True
        print(f"re-dispatched {WORKFLOW} on {branch}")

    verdict, detail, evidence = run_verdict(run, jobs)
    key = f"{run['id']}:{run.get('status')}:{run.get('conclusion') or ''}"
    new_state = {"seen_key": key, "checked_at": utc_stamp()}
    body = compose_body(run, jobs, verdict, detail, evidence, dispatched, new_state)

    if issue:
        api(f"/repos/{REPO}/issues/{issue['number']}", method="PATCH", body={"body": body})
        number = issue["number"]
    else:
        created = api(f"/repos/{REPO}/issues", method="POST",
                      body={"title": ISSUE_TITLE, "body": body})
        number = created["number"]
    if key != state.get("seen_key"):
        comment = compose_comment(run, verdict, detail, dispatched)
        api(f"/repos/{REPO}/issues/{number}/comments", method="POST", body={"body": comment})
        print("commented:", comment)

    write_status_files(run, jobs, verdict, detail, evidence, dispatched, body)
    print(body)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(body.splitlines()[2:]) + "\n")


if __name__ == "__main__":
    main()
