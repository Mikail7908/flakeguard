#!/usr/bin/env bash
# Prove the CI scanners catch what they are meant to catch, without committing anything.
#   gitleaks:  a fake AWS key and GitHub token, built at runtime in a temp folder OUTSIDE the repo
#   pip-audit: a deliberately old pin (requests 2.19.0, known CVEs) in a temp requirements file
#   pre-commit: the same fake secrets committed in a throwaway git repo in a temp folder,
#              with this repo's .pre-commit-config.yaml and .gitleaks.toml
# Usage: scripts/scan_canaries.sh gitleaks|pre-commit|pip-audit
set -u
exec 2>&1   # keep tool output in order with this script's messages
tmp=$(mktemp -d /tmp/flakeguard-canary.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
case "${1:-}" in
  gitleaks)
    # Values are assembled here so no secret-shaped string exists in this file or in git.
    plant() {
    python3 - "$1" "$tmp/planted.values" <<'PY'
import secrets, string, sys
alnum = string.ascii_letters + string.digits
aws = "AKIA" + "".join(secrets.choice(string.ascii_uppercase + "234567") for _ in range(16))
gh = "ghp" + "_" + "".join(secrets.choice(alnum) for _ in range(36))
open(sys.argv[2], "w").write(f"{aws}\n{gh}\n")
open(sys.argv[1], "w").write(
    f'class Config {{\n  String awsKeyId = "{aws}";\n  String githubToken = "{gh}";\n}}\n')
PY
    }
    mkdir "$tmp/src" && plant "$tmp/src/Config.java"
    echo "planted 2 fake secrets in a temp folder outside the repo (not committed)"
    gitleaks dir "$tmp/src" --config .gitleaks.toml --redact --no-banner --no-color --verbose
    echo "gitleaks exit code: $? (1 = leaks found, so the CI job would fail)"
    ;;
  pre-commit)
    repo=$PWD
    git init -q "$tmp/demo" && cp .pre-commit-config.yaml .gitleaks.toml "$tmp/demo/"
    python3 - "$tmp/Config.java" "$tmp/planted.values" <<'PY'
import secrets, string, sys
aws = "AKIA" + "".join(secrets.choice(string.ascii_uppercase + "234567") for _ in range(16))
open(sys.argv[2], "w").write(f"{aws}\n")
open(sys.argv[1], "w").write(f'class Config {{ String awsKeyId = "{aws}"; }}\n')
PY
    mv "$tmp/Config.java" "$tmp/demo/"
    cd "$tmp/demo" && pre-commit install >/dev/null && git add -A
    echo "throwaway repo in a temp folder; staged a file with a fake AWS key; trying to commit:"
    git -c user.name=demo -c user.email=demo@example.com commit -qm "add config"
    echo "git commit exit code: $? (non-zero = the hook blocked the commit)"
    echo "commits in throwaway repo: $(git rev-list --count --all 2>/dev/null || echo 0)"
    cd "$repo"
    ;;
  pip-audit)
    echo "requests==2.19.0" > "$tmp/requirements.txt"
    echo "auditing a deliberately vulnerable pin: requests==2.19.0"
    pip-audit --requirement "$tmp/requirements.txt" --strict
    echo "pip-audit exit code: $? (1 = vulnerabilities found, so the CI job would fail)"
    ;;
  *) echo "usage: $0 gitleaks|pre-commit|pip-audit"; exit 2 ;;
esac
if [ -f "$tmp/planted.values" ]; then
  if grep -rqF -f "$tmp/planted.values" --exclude-dir=.git --exclude-dir=.venv . ; then
    echo "a planted value is in the repo!"
  else
    echo "planted values found in the repo: 0 (they exist only in $tmp, deleted on exit)"
  fi
fi
