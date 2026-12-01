#!/usr/bin/env bash
# MaaS: key API reachable, 401 without credentials, chat with key, tool calling, OpenShift-token auth.
# Usage: MAAS_KEY=sk-oai-... ./smoke_maas.sh   (key is never printed). Optional: RATE=1 to test 429.
set -uo pipefail; cd "$(dirname "$0")"; source lib.sh
TOK=$(oc whoami -t 2>/dev/null || true); [ -n "$TOK" ] || TOK=$(oc create token default -n user1 --duration=15m)
c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 20 -H "Authorization: Bearer $TOK" $MAAS_URL/maas-api/v1/models); [ "$c" = 200 ] && pass "M-01 maas-api /v1/models ($c)" || fail "M-01 maas-api /v1/models ($c)"
c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 20 $MAAS_URL/maas-api/v1/models); [ "$c" = 401 ] && pass "M-02 maas-api without token -> 401" || fail "M-02 maas-api without token -> $c"
c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 20 -X POST $MODEL_BASE/chat/completions -H 'Content-Type: application/json' -d '{"model":"qwen3-30b","messages":[{"role":"user","content":"hi"}],"max_tokens":5}'); [ "$c" = 401 ] && pass "M-03 model without key -> 401" || fail "M-03 model without key -> $c (404/503 = model not deployed)"
if [ -z "${MAAS_KEY:-}" ]; then warn "M-04..M-07 skipped (set MAAS_KEY)"; summary; exit $?; fi
body=$(curl -sk --max-time 60 -X POST $MODEL_BASE/chat/completions -H "Authorization: Bearer $MAAS_KEY" -H 'Content-Type: application/json' -d '{"model":"qwen3-30b","messages":[{"role":"user","content":"Reply with the word OK"}],"max_tokens":10}')
echo "$body" | grep -q '"choices"' && pass "M-04 chat completion with key" || fail "M-04 chat completion: $(echo "$body" | head -c 150)"
body=$(curl -sk --max-time 60 -X POST $MODEL_BASE/chat/completions -H "Authorization: Bearer $MAAS_KEY" -H 'Content-Type: application/json' -d '{"model":"qwen3-30b","messages":[{"role":"user","content":"What is the weather in Paris?"}],"tools":[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}}}],"max_tokens":100}')
echo "$body" | grep -q '"tool_calls"' && pass "M-05 tool calling returns tool_calls" || fail "M-05 no tool_calls: $(echo "$body" | head -c 150)"
c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 60 -X POST $MODEL_BASE/chat/completions -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' -d '{"model":"qwen3-30b","messages":[{"role":"user","content":"hi"}],"max_tokens":5}'); [[ "$c" =~ ^(200|403)$ ]] && pass "M-06 OpenShift-token auth ($c; 403 = not in a subscribed group)" || fail "M-06 OpenShift-token auth -> $c"
if [ "${RATE:-0}" = 1 ]; then got429=0; for i in $(seq 60); do c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 60 -X POST $MODEL_BASE/chat/completions -H "Authorization: Bearer $MAAS_KEY" -H 'Content-Type: application/json' -d '{"model":"qwen3-30b","messages":[{"role":"user","content":"Write 400 words about Kubernetes."}],"max_tokens":800}'); [ "$c" = 429 ] && { got429=1; break; }; done; [ $got429 = 1 ] && pass "M-07 token rate limit -> 429 after $i calls" || warn "M-07 no 429 in 60 calls (participants limit 150k tok/min)"; fi
summary
