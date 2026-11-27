#!/usr/bin/env bash
set -eu
source "$(dirname "$0")/card-naming.sh"
id=T-DP-002
title='Enable manual OCR text editing.'
type=feat
branch=feat/ocr-manual-text-edit
name=T-DP-002-ocr-manual-text-edit

bad() { if check_card_naming "$@" 2>/dev/null; then echo "unexpected acceptance: $*" >&2; exit 1; fi; }
imperative-title() {
    check_card_naming "$id" "$title" "$type" "$branch" "$name"
    bad "$id" 'Manual OCR text editing.' "$type" "$branch" "$name"
    bad "$id" 'Update things.' feat feat/things "$id-things"
}
forbidden-labels() {
    for label in harness gate-checker candidate deadbeef rework writer; do
        bad "$id" "Add OCR $label." "$type" "$branch" "$name"
    done
}
branch-pattern() {
    bad "$id" "$title" "$type" feat/ocr/edit "$id-ocr/edit"
    bad "$id" "$title" "$type" feat/OCR "$id-OCR"
}
branch-type() {
    bad "$id" "$title" "$type" fix/ocr "$id-ocr"
    bad "$id" "$title" custom custom/ocr "$id-ocr"
}
task-id-exclusion() { bad "$id" "$title" feat feat/ocr-t-dp-002-edit "$id-ocr-t-dp-002-edit"; }
worktree-slug() { bad "$id" "$title" "$type" "$branch" "$id-ocr"; }
title-vocabulary() { bad "$id" 'Enable invoice downloads.' "$type" "$branch" "$name"; }
scratch-before-dispatch() (
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    git init -q -b "$branch" "$tmp"
    orca() {
        echo start >> "$tmp/calls"
        [[ "$*" == "orchestration worker-start --environment local --task task_mock --worktree path:$tmp --agent codex" ]]
    }
    for requested in fix/ocr feat/ocr; do
        if start_named_writer "$id" "$title" "$type" "$requested" "$id-ocr" "$tmp" task_mock --agent codex 2>"$tmp/error"; then exit 1; fi
        grep -qi rename "$tmp/error"
        [[ ! -e "$tmp/calls" ]]
    done
    start_named_writer "$id" "$title" "$type" "$branch" "$name" "$tmp" task_mock --agent codex
    [[ $(cat "$tmp/calls") == start ]]
)
cases=(imperative-title forbidden-labels branch-pattern branch-type task-id-exclusion worktree-slug title-vocabulary scratch-before-dispatch)
for name_of_case in "${cases[@]}"; do
    if [[ $# == 0 || ($# == 1 && $1 == "$name_of_case") ]]; then
        "$name_of_case"
        echo "PASS $name_of_case"
        ran=yes
    fi
done
[[ ${ran:-} == yes ]]
