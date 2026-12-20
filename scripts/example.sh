#!/usr/bin/env bash
# One recorded run (generated tools, Haiku, task T14: deletion request), replayed against a fresh
# CAP service and graded, then the recorded tool calls and answer.
set -euo pipefail
cd "$(dirname "$0")/.."
omt measure --setup generated --model haiku --task T14 --reps 1 --workers 1 --out "${TMPDIR:-/tmp}/omt-example"
python - "${TMPDIR:-/tmp}/omt-example/runs.jsonl" <<'PY'
import json, sys
r = json.loads(open(sys.argv[1]).read().splitlines()[0])
print({k: r[k] for k in ("setup", "model", "task", "pass", "state_ok", "answer_ok", "unwanted", "tool_calls", "input_tokens", "cost_usd")})
PY
omt show generated haiku T14
