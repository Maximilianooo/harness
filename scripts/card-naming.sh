# Source from Git Bash before dispatching the writer of a new card.
check_card_naming() (
    export LC_ALL=C
    local id=$1 title=$2 type=$3 branch=$4 worktree=$5
    local lower=${title,,} slug=${branch#*/} word
    local verb='add|allow|apply|check|clarify|create|document|enable|enforce|ensure|expose|fix|handle|keep|make|prevent|reject|remove|rename|replace|require|restore|show|stop|support|test|update|use|validate'
    local forbidden='harness|candidate|implementation-worker|test-worker|gate-checker|worker|writer|verifier|adversarial|coordinator|owner acceptance|implementation stage|rework|blocked|pass'
    reject() { echo "Rename the card or worktree before writer dispatch ($1)." >&2; return 1; }
    [[ $lower =~ ^($verb)\ [a-z0-9]+([\ -][a-z0-9]+)*\.?$ ]] || { reject 'imperative title'; return 1; }
    [[ ! $lower =~ (^|[^a-z0-9])($forbidden|[a-f0-9]{7,64})([^a-z0-9]|$) ]] || { reject 'title metadata'; return 1; }
    [[ $type =~ ^(feat|fix|docs|test|refactor|chore|perf|build|ci|style|revert)$ && $branch == "$type/"* && $slug =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || { reject 'type/slug'; return 1; }
    [[ -n $id && -$slug- != *"-${id,,}-"* ]] || { reject 'task ID in slug'; return 1; }
    [[ $worktree == "$id-$slug" ]] || { reject 'worktree display name'; return 1; }
    local words
    IFS=- read -ra words <<< "$slug"
    local object=${lower#* }
    for word in "${words[@]}"; do
        case $word in a|an|the|in|to|for|and|of|on|with|task|tasks|work|change|changes|stuff|things|updates) continue ;; esac
        [[ $object =~ (^|[^a-z0-9])$word([^a-z0-9]|$) ]] && return 0
    done
    reject 'shared title and slug vocabulary'
)

start_named_writer() {
    # ID, title, type, branch, Orca display name, resolved path, native task ID, routing flags
    check_card_naming "$1" "$2" "$3" "$4" "$5" || return 1
    local ref
    if ! ref=$(git -C "$6" symbolic-ref -q HEAD) || [[ $ref != "refs/heads/$4" ]]; then
        echo 'Rename the branch or select the matching worktree before writer dispatch.' >&2
        return 1
    fi
    local path=$6 task=$7
    shift 7
    orca orchestration worker-start --environment local --task "$task" --worktree "path:$path" "$@"
}
