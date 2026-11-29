#!/usr/bin/env bash
# Idempotently creates user1..userN in Keycloak realm `openshift` (cluster SSO) via the admin REST API.
# Uses the RHBK initial admin secret in ns `keycloak`. Usage: ./create-keycloak-users.sh [--dry-run]
# Password comes from WORKSHOP_USER_PASSWORD in the git-ignored secrets.env. The special value
# '__USERNAME__' sets each user's password to its own username.
set -euo pipefail
cd "$(dirname "$0")"
set -a; source secrets.env; set +a
: "${WORKSHOP_USER_PASSWORD:?set WORKSHOP_USER_PASSWORD in secrets.env}"
DRY=${1:-}
USERS=${USERS:-15}
KC=https://keycloak.apps.ocp.paladinaura.com
REALM=openshift
ADMIN_USER=$(oc get secret keycloak-initial-admin -n keycloak -o jsonpath='{.data.username}' | base64 -d)
ADMIN_PASS=$(oc get secret keycloak-initial-admin -n keycloak -o jsonpath='{.data.password}' | base64 -d)
TOKEN=$(curl -sk -d grant_type=password -d client_id=admin-cli \
  --data-urlencode "username=$ADMIN_USER" --data-urlencode "password=$ADMIN_PASS" \
  "$KC/realms/master/protocol/openid-connect/token" | python3 -c 'import json,sys;print(json.load(sys.stdin)["access_token"])')
H=(-H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")
for i in $(seq 1 "$USERS"); do
  u="user$i"
  id=$(curl -sk "${H[@]}" "$KC/admin/realms/$REALM/users?username=$u&exact=true" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d[0]["id"] if d else "")')
  if [[ -n "$id" ]]; then echo "exists: $u"; continue; fi
  if [[ "$DRY" == "--dry-run" ]]; then echo "would create: $u"; continue; fi
  pw="$WORKSHOP_USER_PASSWORD"; [[ "$pw" == "__USERNAME__" ]] && pw="$u"
  curl -sk "${H[@]}" -X POST "$KC/admin/realms/$REALM/users" -d "{
    \"username\": \"$u\", \"enabled\": true, \"emailVerified\": true,
    \"firstName\": \"Workshop\", \"lastName\": \"$u\", \"email\": \"$u@workshop.local\",
    \"credentials\": [{\"type\": \"password\", \"value\": \"$pw\", \"temporary\": false}]
  }" -o /dev/null -w "created $u: %{http_code}\n"
done
