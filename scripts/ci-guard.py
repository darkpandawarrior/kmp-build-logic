#!/usr/bin/env python3
"""Structural CI guards for the KMP family. Stdlib only, text analysis over .github/workflows.

  ci-guard.py [--root DIR]      exit 1 on an error, 0 otherwise (warnings never fail)
  ci-guard.py --self-test

Guards (each exists because the failure it prevents already cost a day):
  retired-runner     a runs-on label GitHub has removed. A job on one never gets a runner, so it
                     queues until it times out and reads as "CI is slow" instead of "CI is broken".
  pinned-runner      a pinned macos-NN / ubuntu-NN.NN label that is not retired. Warning only; prefer
                     -latest. Keep a deliberate pin with a `# runner-pin: <why>` comment on or just
                     above the runs-on line.
  pr-concurrency     a pull_request workflow with no concurrency block (stale runs keep burning
                     minutes after a re-push). Deploy/publish/release workflows are exempt: cancelling
                     them mid-flight can half-finish an upload.
  baseline-os        screenshot baselines are recorded on one OS and verified on another. Roborazzi and
                     Paparazzi render text differently per OS, so this fails every baseline at once.
                     A job that runs a record task is the record side; a job that runs verifyRoborazzi
                     or carries `# verifies-baselines` is the verify side. Their OS family must match.
"""
import re
import sys
from pathlib import Path

RETIRED = {
    "macos-10.15", "macos-11", "macos-12", "macos-13", "macos-13-xlarge", "macos-14",
    "macos-14-large", "macos-14-xlarge",
    "ubuntu-16.04", "ubuntu-18.04", "ubuntu-20.04",
    "windows-2016", "windows-2019",
}
PINNED = re.compile(r"^(macos-\d+|ubuntu-\d+\.\d+|windows-\d{4})(-\w+)?$")
RECORD = re.compile(r"recordRoborazzi|ROBORAZZI_RECORD|roborazzi\.test\.record|recordPaparazzi")
VERIFY = re.compile(r"verifyRoborazzi|verifyPaparazzi|#\s*verifies-baselines")
SIDE_EFFECT = re.compile(r"deploy|publish|release|rollback|pages|fdroid|store|appstore|appgallery|indus|aptoide", re.I)


def jobs(text):
    """Yield (name, runs_on, body) for each job under `jobs:`."""
    m = re.search(r"^jobs:\s*$", text, re.M)
    if not m:
        return
    body = text[m.end():]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", body, flags=re.M)
    for i in range(1, len(parts), 2):
        b = parts[i + 1]
        r = re.search(r"^    runs-on:\s*(.+?)\s*(?:#.*)?$", b, re.M)
        yield parts[i], (r.group(1).strip("'\"[] ") if r else ""), b


def family(label):
    return next((f for f in ("macos", "ubuntu", "windows") if f in label), "other" if label else "")


def check(root):
    errors, warns = [], []
    rec, ver = [], []
    for wf in sorted(Path(root, ".github/workflows").glob("*.y*ml")):
        text = wf.read_text(errors="replace")
        lines = text.splitlines()
        for n, line in enumerate(lines, 1):
            m = re.match(r"\s*runs-on:\s*(.+?)\s*(?:#.*)?$", line)
            if not m:
                continue
            for label in re.split(r"[,\s\[\]'\"]+", m.group(1)):
                if label in RETIRED:
                    errors.append(f"{wf.name}:{n} retired-runner: '{label}' no longer exists on GitHub; use the -latest label")
                elif PINNED.match(label) and "runner-pin:" not in line and "runner-pin:" not in (lines[n - 2] if n > 1 else ""):
                    warns.append(f"{wf.name}:{n} pinned-runner: '{label}'; prefer -latest, or say why with '# runner-pin: <why>'")
        if re.search(r"^\s*pull_request\b", text, re.M) and not re.search(r"^concurrency:", text, re.M) \
                and not SIDE_EFFECT.search(wf.stem):
            errors.append(f"{wf.name} pr-concurrency: runs on pull_request with no top-level concurrency block "
                          "(add concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true})")
        for name, runs_on, body in jobs(text):
            if RECORD.search(body):
                rec.append((wf.name, name, runs_on))
            if VERIFY.search(body):
                ver.append((wf.name, name, runs_on))
    rf = {family(r) for _, _, r in rec if r and "inputs." not in r and "matrix" not in r}
    vf = {family(r) for _, _, r in ver if r and "inputs." not in r and "matrix" not in r}
    if rf and vf and rf != vf:
        errors.append(f"baseline-os: baselines are recorded on {sorted(rf)} ({[f'{a}:{b}' for a, b, _ in rec]}) but verified on "
                      f"{sorted(vf)} ({[f'{a}:{b}' for a, b, _ in ver]}); record and verify must share an OS, "
                      "see docs/ci-baselines.md in kmp-build-logic")
    return errors, warns


def self_test():
    import tempfile
    def run(files):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, ".github/workflows"); w.mkdir(parents=True)
            for k, v in files.items():
                (w / k).write_text(v)
            return check(d)
    ok = "on:\n  pull_request:\nconcurrency:\n  group: x\njobs:\n  a:\n    runs-on: ubuntu-latest\n"
    assert run({"ci.yml": ok}) == ([], [])
    e, _ = run({"ci.yml": ok.replace("ubuntu-latest", "macos-14")}); assert any("retired-runner" in x for x in e)
    _, w = run({"ci.yml": ok.replace("ubuntu-latest", "macos-15")}); assert any("pinned-runner" in x for x in w)
    _, w = run({"ci.yml": ok.replace("    runs-on: ubuntu-latest", "    # runner-pin: xcode\n    runs-on: macos-15")}); assert not w
    e, _ = run({"ci.yml": ok.replace("concurrency:\n  group: x\n", "")}); assert any("pr-concurrency" in x for x in e)
    e, _ = run({"deploy.yml": ok.replace("concurrency:\n  group: x\n", "")}); assert not e
    rec = "on: workflow_dispatch\njobs:\n  rec:\n    runs-on: macos-latest\n    steps:\n      - run: ./gradlew recordRoborazziDebug\n"
    ver = ok + "    steps:\n      - run: ./gradlew verifyRoborazziDebug\n"
    e, _ = run({"screenshots.yml": rec, "ci.yml": ver}); assert any("baseline-os" in x for x in e)
    e, _ = run({"screenshots.yml": rec.replace("macos-latest", "ubuntu-latest"), "ci.yml": ver}); assert not e
    print("ci-guard self-test: ok")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test(); sys.exit(0)
    root = sys.argv[sys.argv.index("--root") + 1] if "--root" in sys.argv else "."
    errs, warns = check(root)
    for w in warns:
        print(f"::warning::{w}")
    for e in errs:
        print(f"::error::{e}")
    print(f"ci-guard: {len(errs)} error(s), {len(warns)} warning(s)")
    sys.exit(1 if errs else 0)
