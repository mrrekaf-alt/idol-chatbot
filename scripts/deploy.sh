#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

target=${1:?Commit SHA is required}
[[ "$target" =~ ^[0-9a-f]{40}$ ]] || exit 2
root="$HOME/idol-chatbot"
cd "$root"
previous=$(git rev-parse HEAD)
image=ghcr.io/mrrekaf-alt/idol-chatbot
state="$root/.deploy.env"
auth_dir=$(mktemp -d "$root/.registry-auth.XXXXXX")
export DOCKER_CONFIG="$auth_dir"

cleanup() {
  if [[ "$auth_dir" == "$root"/.registry-auth.* ]]; then rm -rf "$auth_dir"; fi
  rm -f "$root/.deploy-next.sh"
}
trap cleanup EXIT

IFS= read -r registry_token
printf '%s\n' "$registry_token" | docker login ghcr.io --username mrrekaf-alt --password-stdin >/dev/null
unset registry_token
git fetch origin refs/heads/main:refs/remotes/origin/main
if [[ "$(git rev-parse origin/main)" != "$target" ]]; then
  printf 'A newer main commit exists; refusing an outdated deployment.\n'
  exit 1
fi

if [[ ! -f "$state" ]]; then
  printf 'IMAGE_TAG=latest\nGIT_SHA=unknown\nDEPLOYED_AT=unknown\n' > "$state"
fi
cp "$state" "$state.previous"

rollback() {
  trap - ERR
  set +e
  docker compose --env-file "$state" logs --tail 100 app > "$root/deploy-failed.log" 2>&1
  git reset --hard "$previous" >/dev/null
  cp "$state.previous" "$state"
  docker compose --env-file "$state" up -d --no-build
  docker compose --env-file "$state" restart nginx
  printf 'Deployment failed; previous configuration and image restored.\n'
  exit 1
}
trap rollback ERR

git checkout -B main "$target" >/dev/null
deployed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf 'IMAGE_TAG=%s\nGIT_SHA=%s\nDEPLOYED_AT=%s\n' "$target" "$target" "$deployed_at" > "$state"
docker compose --env-file "$state" pull app
docker compose --env-file "$state" up -d --no-build --wait --wait-timeout 180
docker compose --env-file "$state" exec -T nginx nginx -t </dev/null
docker compose --env-file "$state" restart nginx

for attempt in $(seq 1 30); do
  if curl -fsS --max-time 5 http://127.0.0.1:8001/health >/dev/null; then
    actual=$(curl -fsS --max-time 5 http://127.0.0.1:8001/version | python3 -c 'import json,sys; print(json.load(sys.stdin)["git_sha"])')
    if [[ "$actual" == "$target" ]]; then
      docker tag "$image:$target" "$image:latest"
      trap - ERR
      printf 'Deployed %s at %s\n' "$target" "$deployed_at"
      exit 0
    fi
  fi
  sleep 2
done
printf 'The new version did not become healthy in time.\n'
false
