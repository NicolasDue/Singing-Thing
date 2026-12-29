#!/bin/sh
# Build the Windows .exe on GitHub's Windows machine, from the pushed commit, into dist/.
set -eu
branch=$(git branch --show-current)
commit=$(git rev-parse HEAD)
if [ "$(git ls-remote origin "refs/heads/$branch" | cut -f1)" != "$commit" ]; then
	echo "GitHub builds what is pushed: push $branch first." >&2
	exit 1
fi
[ -z "$(git status --porcelain)" ] || echo "Note: uncommitted changes are not in this build." >&2

newest() {
	gh run list --workflow windows.yml --event workflow_dispatch --commit "$commit" \
		--limit 1 --json databaseId --jq '.[0].databaseId // empty'
}
before=$(newest)
gh workflow run windows.yml --ref "$branch"
run=$before
tries=0
while [ "$run" = "$before" ]; do
	tries=$((tries + 1))
	[ "$tries" -le 30 ] || { echo "The build did not start; see: gh run list" >&2; exit 1; }
	sleep 2
	run=$(newest)
done
gh run watch "$run" --exit-status
mkdir -p dist
rm -f dist/Singfit-*.exe
gh run download "$run" --name Singfit-windows --dir dist
ls -lh dist/Singfit-*.exe
