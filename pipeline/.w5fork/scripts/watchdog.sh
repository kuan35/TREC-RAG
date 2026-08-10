#!/usr/bin/env bash
# Watchdog: refresh STATUS.md every 60s; restart sidecar / resume ladder if
# they die before completion. Designed for the user's flaky connection - all
# state lives in files, nothing depends on a live terminal.
set -u
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
TREC=/tmp2/intern/kuan/TREC-RAG
LADDER_RESTARTS=0
SIDECAR_RESTARTS=0

while true; do
  {
    echo "# W4 team-stack STATUS  (updated $(date '+%Y-%m-%d %H:%M:%S'), auto-refresh 60s)"
    echo
    echo "## tmux sessions"
    tmux ls 2>/dev/null | grep -E "w4-|sidecar" || echo "(none)"
    echo
    echo "## sidecar"
    if curl -sf -m 5 http://127.0.0.1:8765/health >/dev/null 2>&1; then
      echo "healthy (restarts by watchdog: $SIDECAR_RESTARTS)"
    else
      echo "DOWN -> restarting"
    fi
    echo
    echo "## ladder rungs (topics completed /22)"
    for d in runs/ladder/R*/; do
      [[ -d "$d" ]] || continue
      id=$(basename "$d")
      n=$(ls "$d/topics/"*.status.json 2>/dev/null | wc -l)
      done_n=$(grep -l '"completed"' "$d/topics/"*.status.json 2>/dev/null | wc -l)
      marker=$([[ -f "$d/DONE.marker" ]] && echo "DONE" || echo "running/pending")
      echo "- $id: $done_n/22 completed ($n status files) [$marker]"
    done
    echo
    echo "## last ladder log lines"
    latest=$(ls -t runs/ladder/*.log 2>/dev/null | head -1)
    [[ -n "${latest:-}" ]] && { echo "($latest)"; tail -3 "$latest"; }
    echo
    echo "(ladder auto-resumes: $LADDER_RESTARTS watchdog restarts)"
  } > STATUS.md.tmp && mv STATUS.md.tmp STATUS.md

  # sidecar recovery
  if ! curl -sf -m 5 http://127.0.0.1:8765/health >/dev/null 2>&1; then
    tmux kill-session -t sidecar 2>/dev/null
    tmux new -d -s sidecar "cd $TREC && .venv/bin/python3 -m src.sidecar >> runs/sidecar.log 2>&1"
    SIDECAR_RESTARTS=$((SIDECAR_RESTARTS+1))
    sleep 20
  fi

  # ladder recovery: session gone but final marker missing -> relaunch (resume)
  if ! tmux has-session -t w4-ladder 2>/dev/null; then
    if ! grep -q "LADDER_ALL_DONE" runs/ladder/ladder.out 2>/dev/null; then
      tmux new -d -s w4-ladder "cd $ROOT_DIR && scripts/run_ladder.sh >> runs/ladder/ladder.out 2>&1"
      LADDER_RESTARTS=$((LADDER_RESTARTS+1))
    fi
  fi

  sleep 60
done
