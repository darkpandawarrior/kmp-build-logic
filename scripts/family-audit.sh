#!/usr/bin/env bash
# Weekly family audit: every public family repo must run the ci-guards reusable workflow and pass
# scripts/ci-guard.py. Catches a repo that never adopted the guards, one that dropped them, and a
# retired runner label added on a branch nobody ran the guard against.
set -uo pipefail
REPOS="${REPOS:-kmp-toolkit kmp-build-logic kmp-app-template Doori Gaddi PaymentsLab-KMP cv-siddharth-kmp Trove cv-siddharth darkpandawarrior.github.io}"
OWNER="${OWNER:-darkpandawarrior}"
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"; fail=0
for r in $REPOS; do
  if ! gh repo clone "$OWNER/$r" "$tmp/$r" -- -q --depth 1 2>/dev/null; then
    echo "::error::$r: could not clone"; fail=1; continue
  fi
  if ! grep -qs "kmp-build-logic/.github/workflows/ci-guards.yml" "$tmp/$r"/.github/workflows/*.yml \
     && [ "$r" != "kmp-build-logic" ]; then
    echo "::error::$r: no job calls kmp-build-logic/.github/workflows/ci-guards.yml"; fail=1
  fi
  python3 "$here/ci-guard.py" --root "$tmp/$r" | sed "s|^|$r: |" || fail=1
done
rm -rf "$tmp"
exit $fail
