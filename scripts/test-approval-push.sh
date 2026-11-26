#!/usr/bin/env bash
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
hook="$root/templates/hooks/pre-push"
policy="$root/templates/hooks/hook_policy.py"
mkdir -p "$root/.harness-runs"
tmp=$(mktemp -d "$root/.harness-runs/approval.XXXXXX")
trap 'cd "$root" && rm -rf "$tmp"' EXIT
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null PYTHONDONTWRITEBYTECODE=1
export PYTEST_ADDOPTS="-p no:cacheprovider"
export GIT_AUTHOR_NAME=fixture GIT_COMMITTER_NAME=fixture
export GIT_AUTHOR_EMAIL=fixture@example.invalid GIT_COMMITTER_EMAIL=fixture@example.invalid
git init -q --template= "$tmp/repo"
cd "$tmp/repo"
mkdir tests
echo 'def test_ok(): pass' > tests/test_smoke.py
git add tests
tree=$(git write-tree)
a=$(git commit-tree "$tree" -m first)
b=$(git commit-tree "$tree" -p "$a" -m second)
zero=$(printf '%040d' 0)
url=https://github.com/data-satanism/example.git
update() { echo "refs/heads/$3 $1 refs/heads/$3 $2"; }
row=$(update "$a" "$zero" main)
approval=.harness-orca/approvals/push-example-$a.granted
approve() { "${HARNESS_PYTHON:-python}" "$policy" approve-push "$@"; }
check() {
    local name=$1 code=$2 input=$3 dest=${4:-$url} remote=${5:-origin}
    if printf '%s' "$input" | "$hook" "$remote" "$dest" >"$tmp/log" 2>&1; then
        [[ $code == ok ]] || { echo "FAIL $name (allowed)" >&2; exit 1; }
    else
        if [[ $code == ok ]] || ! "${HARNESS_PYTHON:-python}" -c 'import json,sys; d=json.loads(open(sys.argv[1]).read()); assert (d["verdict"], d["code"]) == ("DENY",sys.argv[2])' "$tmp/log" "$code"; then
            cat "$tmp/log" >&2
            echo "FAIL $name" >&2
            exit 1
        fi
    fi
    echo "PASS $name"
}
deny=PUSH_APPROVAL_REQUIRED
check missing-marker "$deny" "$row"
check pushurl-destination "$deny" "$row" "$url" personal
check ssh-url "$deny" "$row" ssh://git@github.com:22/data-satanism/example
check scp-url "$deny" "$row" git@github.com:data-satanism/example.git
check personal-repo ok "$row" https://github.com/Maximilianooo/harness.git
check exact-host ok "$row" https://github.com.example.org/data-satanism/example.git
check exact-owner ok "$row" https://github.com/data-satanism-other/example.git
check empty-updates ok ''
approve example "$b" reviewed
check wrong-sha "$deny" "$row"
approve other "$a" reviewed
check wrong-repo "$deny" "$row"
check multi-ref-missing "$deny" "$(update "$b" "$a" other)
$row"
check force-new-tip "$deny" "$(update "$a" "$b" main)"
check delete-old-tip "$deny" "(delete) $zero refs/heads/main $a"
mkdir -p "$(dirname "$approval")"
: > "$approval"
check empty-marker INVALID_PUSH_APPROVAL "$row"
printf '2026-02-31T00:00:00Z private-reason\n' > "$approval"
check bad-date INVALID_PUSH_APPROVAL "$row"
printf '2026-01-31T00:00:00Z private-reason\nextra\n' > "$approval"
check multiline-marker INVALID_PUSH_APPROVAL "$row"
if grep -q private-reason "$tmp/log"; then exit 1; fi
echo 'PASS reason-redacted'
rm "$approval"
approve example "$a" reviewed
check valid-marker ok "$row"
check multi-ref-approved ok "$(update "$b" "$a" other)
$row"
check force-approved ok "$(update "$a" "$b" main)"
check delete-approved ok "(delete) $zero refs/heads/main $a"
git add -f "$approval"
private=$(git commit-tree "$(git write-tree)" -p "$b" -m private)
approve example "$private" reviewed
check private-history LAPTOP_ONLY_PATHS_IN_HISTORY "$(update "$private" "$b" main)"
git reset -q "$b"
git remote add origin "$url"
echo 'MODE=example' > .env.example
git add -f .env.example
published=$(git commit-tree "$(git write-tree)" -p "$b" -m published)
git update-ref refs/remotes/origin/main "$published"
feature=$(git commit-tree "$(git write-tree)" -p "$published" -m feature)
approve example "$feature" reviewed
check inherited-env-example ok "$(update "$feature" "$zero" feature)"
check stale-marker-empty-range "$deny" "$(update "$published" "$zero" same)"
echo 'MODE=development' > .env.example
git add -f .env.example
changed=$(git commit-tree "$(git write-tree)" -p "$feature" -m changed)
approve example "$changed" reviewed
check tracked-env-example ok "$(update "$changed" "$feature" feature)"
mkdir secrets
echo fixture > secrets/x
git add -f secrets/x
outgoing=$(git commit-tree "$(git write-tree)" -p "$changed" -m outgoing)
approve example "$outgoing" reviewed
check new-secret-path SECRET_IN_GIT "$(update "$outgoing" "$zero" feature)"
git update-ref refs/heads/feature "$outgoing"
check outgoing-ref-with-different-head SECRET_IN_GIT "$(update "$(git rev-parse refs/heads/feature)" "$changed" feature)"
git read-tree "$changed"
token=AKIA$(printf '%016d' 0)
echo "$token" > .env.example
git add -f .env.example
leaked=$(git commit-tree "$(git write-tree)" -p "$changed" -m leaked)
clean=$(git commit-tree "$(git rev-parse "$changed^{tree}")" -p "$leaked" -m restored)
approve example "$clean" reviewed
check tracked-secret-restored SECRET_CONTENT_IN_HISTORY "$(update "$clean" "$zero" feature)"
if grep -Fq "$token" "$tmp/log"; then exit 1; fi
check different-destination SECRET_IN_GIT "$(update "$feature" "$zero" feature)" https://github.com/example/other
# Main has since removed the leak. Only the new child belongs to the push.
git update-ref refs/remotes/origin/main "$clean"
after=$(git commit-tree "$(git rev-parse "$clean^{tree}")" -p "$clean" -m after)
approve example "$after" reviewed
check published-history-excluded ok "$(update "$after" "$zero" feature)"
check malformed-row INVALID_PUSH_INPUT "refs/heads/feature $feature"
check missing-old-object GIT_CHECK_FAILED "$(update "$feature" "$(printf '%040d' 1)" feature)"
unrelated=$(git commit-tree "$tree" -m unrelated)
git update-ref refs/remotes/origin/main "$unrelated"
check no-merge-base GIT_CHECK_FAILED "$(update "$feature" "$zero" feature)"
git update-ref refs/remotes/origin/main "$private"
git read-tree "$private"
echo changed > "$approval"
git add -f "$approval"
edited=$(git commit-tree "$(git write-tree)" -p "$private" -m edited-marker)
approve example "$edited" reviewed
check tracked-approval LAPTOP_ONLY_PATHS_IN_HISTORY "$(update "$edited" "$private" feature)"
reject_input() {
    local name=$1
    shift
    if approve "$@" >"$tmp/log" 2>&1; then exit 1; fi
    echo "PASS $name"
}
reject_input invalid-repo ../outside "$a" reviewed
reject_input short-sha example abcd reviewed
reject_input empty-reason unused "$a" ' '
git worktree add -q --detach "$tmp/linked" "$a"
cd "$tmp/linked"
check separate-worktree "$deny" "$row"
git init -q --template= --object-format=sha256 "$tmp/sha256"
cd "$tmp/sha256"
long=$(git commit-tree "$(git write-tree)" -m fixture)
approve example "$long" reviewed
check sha256-delete ok "(delete) $(printf '%064d' 0) refs/heads/main $long"
