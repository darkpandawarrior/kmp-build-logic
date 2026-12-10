# Screenshot baselines and CI guards (family standard)

## The rule

Screenshot baselines (Roborazzi, Paparazzi) are recorded on the **CI runner**, never on a dev machine.

1. Add a `workflow_dispatch` workflow that calls the reusable
   `darkpandawarrior/kmp-build-logic/.github/workflows/record-baselines.yml@main` with the repo's record
   task, its baseline folder, and the same `runner` label as the CI job that verifies them.
2. To change a baseline: push the branch, dispatch that workflow on it, and it commits the new PNGs back.
   The workflow token starts no checks, so push an empty commit to re-run CI.
3. Mark the CI job that verifies baselines with a `# verifies-baselines` comment (a `verifyRoborazzi*`
   task is detected without it). `ci-guards.yml` fails when the record job and the verify job run on
   different OS families.
4. Do not run `record*` locally and commit the result. A local `verify` is only a hint: it passes or fails
   by the local OS and tells you nothing about CI.

## Why

Text rendering differs per OS and per macOS release. Baselines recorded on a dev Mac (macOS 27) failed on
GitHub's macOS 26 runner (all 17 Trove baselines), and Linux-vs-Mac drift hit 8 PaymentsLab baselines.

## Guards in `ci-guards.yml`

| Guard | Fails when |
|---|---|
| actionlint | a workflow has a schema, expression or syntax error |
| retired-runner | `runs-on` names a removed image (macos-10.15 to 14, ubuntu-16.04 to 20.04, windows-2016/2019). macos-14 vanished and silently broke iOS CI in three repos. |
| pinned-runner (warning) | a non-retired pinned label like macos-15; say why with `# runner-pin: <why>` or use `-latest` |
| pr-concurrency | a `pull_request` workflow has no top-level `concurrency` (deploy/publish/release workflows are exempt) |
| baseline-os | baselines are recorded and verified on different OS families |

Adopt in a repo's `ci.yml`:

```yaml
  ci-guards:
    uses: darkpandawarrior/kmp-build-logic/.github/workflows/ci-guards.yml@main
```
