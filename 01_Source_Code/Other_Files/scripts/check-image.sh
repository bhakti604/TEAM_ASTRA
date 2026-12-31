#!/bin/bash
# Runs the finished image the way Render does (512 MB, half a CPU, one mounted disk that belongs to root), puts work on it, replaces the
# container and looks for the data. Used by .github/workflows/ci.yml. Test values only.
set -euo pipefail
cd "$(dirname "$0")"
MEM=${MEM:-512m}; CPUS=${CPUS:-0.5}; N=${N:-300}; export CITIZENS=${CITIZENS:-10} OFFICERS=${OFFICERS:-4}
export LOAD_PASSWORD; LOAD_PASSWORD=$(openssl rand -hex 12)
hash=$(docker run --rm --entrypoint python pratisaad-api -c "import sys; from app.services.passwords import hash_password; print(hash_password(sys.argv[1]))" "$LOAD_PASSWORD")
secrets=(-e AUTH_SECRET="$(openssl rand -base64 32)" -e IDENTITY_KEY="$(openssl rand -base64 32)" -e CITIZEN_REF_SALT="$(openssl rand -base64 32)")
docker volume create pdata >/dev/null
docker run --rm --user 0 --entrypoint sh -v pdata:/data pratisaad-api -c "chown root:root /data && chmod 755 /data"
note() { while IFS= read -r l; do echo "$l"; [ -z "${GITHUB_ACTIONS:-}" ] || all+="$l%0A"; done; }
all=""
finish() { [ -z "${GITHUB_ACTIONS:-}" ] || echo "::notice title=Image check $MEM, $CPUS CPU, $CITIZENS citizens and $OFFICERS officers at once::$all"; }
trap finish EXIT  # the summary can be read on the page of the run
start() {
  docker run -d --name api --memory "$MEM" --memory-swap "$MEM" --cpus "$CPUS" -p 8100:10000 -v pdata:/data -e PORT=10000 -e RENDER=true -e CORS_ORIGINS=https://website.example.invalid \
    -e ADMIN_USERNAME=load-admin -e ADMIN_PASSWORD_HASH="$hash" -e RATE_LIMITS_ENABLED=false -e LANGFUSE_ENABLED=false "${secrets[@]}" pratisaad-api >/dev/null
  for i in $(seq 90); do curl -fs http://127.0.0.1:8100/api/health >/dev/null && { note <<< "answers after about $((i*2)) s"; return; }; sleep 2; done
  docker logs --tail 50 api; exit 1
}
memory() {
  note < <(docker exec api sh -c 'echo "memory now $(($(cat /sys/fs/cgroup/memory.current)/1048576)) MB, peak $(($(cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo 0)/1048576)) MB (with file cache)"; grep -E "^(anon|file) " /sys/fs/cgroup/memory.stat; cat /sys/fs/cgroup/memory.events')
}
echo "== a server without its secrets must not start"
if docker run --rm -e RENDER=true pratisaad-api >/tmp/refused.txt 2>&1; then echo "it started"; exit 1; fi
note < <(grep "^RuntimeError: Not started" /tmp/refused.txt | head -1)
echo "== start ($MEM, $CPUS CPU)"; start; note < <(docker exec api sh -c 'grep ^Uid: /proc/1/status'); memory
echo "== load"
code=0; python load_check.py load http://127.0.0.1:8100 /tmp/state.json "$N" > /tmp/load.txt 2>&1 || code=$?
note < /tmp/load.txt
memory || true; note < <(docker inspect api --format 'killed for memory: {{.State.OOMKilled}}, running: {{.State.Running}}')
[ "$code" = 0 ] || { docker logs --tail 60 api; exit "$code"; }
echo "== replace the container, as a new deployment does"
docker stop -t 30 api >/dev/null; docker rm api >/dev/null; start
code=0; python load_check.py verify http://127.0.0.1:8100 /tmp/state.json > /tmp/verify.txt 2>&1 || code=$?
note < /tmp/verify.txt; [ "$code" = 0 ]
memory; note < <(docker exec api sh -c 'ls -l /data; du -sh /data')
