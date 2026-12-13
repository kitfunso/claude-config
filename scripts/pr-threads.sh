#!/usr/bin/env bash
# List a PR's unresolved review threads (hippo master blocks merges on them since 12 Dec 2026).
# Usage: pr-threads.sh <pr> [owner/repo]   |   pr-threads.sh --resolve <thread-id>  (only after the fix is pushed, or the claim is checked and wrong)
set -euo pipefail
if [ "${1:-}" = --resolve ]; then
  gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id="${2:?thread id}" --jq .data.resolveReviewThread.thread.isResolved
  exit
fi
pr=${1:?usage: pr-threads.sh <pr> [owner/repo]}
repo=${2:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
gh api graphql -F p="$pr" -f o="${repo%/*}" -f n="${repo#*/}" -f query='query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){pullRequest(number:$p){reviewThreads(first:100){nodes{id isResolved isOutdated path line comments(first:1){nodes{author{login} body url}}}}}}}' \
  --jq '.data.repository.pullRequest.reviewThreads.nodes[] | select(.isResolved|not) | .comments.nodes[0] as $c
    | "\(.id)  \(.path):\(.line // "outdated")  \($c.author.login)\n  \($c.body | gsub("<[^>]*>|!\\[[^]]*\\]\\([^)]*\\)|\\*\\*"; "") | split("\n") | map(select(test("\\S"))) | .[0] | sub("^\\s+"; "") | .[0:140])\n  \($c.url)"'
