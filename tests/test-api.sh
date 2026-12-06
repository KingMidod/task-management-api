#!/usr/bin/env bash
# Usage:
#   export API_URL="https://<api-id>.execute-api.<region>.amazonaws.com/prod"
#   bash tests/test-api.sh
API_URL="${API_URL:?Set API_URL first}"

echo "--- CREATE"
RESP=$(curl -s -X POST "$API_URL/tasks" -H "Content-Type: application/json" \
  -d '{"title":"Prepare Q4 report","description":"Compile sales figures","status":"pending"}')
echo "$RESP"
ID=$(echo "$RESP" | python3 -c "import sys,json; print(json.load(sys.stdin)['taskId'])")

echo; echo "--- LIST ALL";  curl -s "$API_URL/tasks"; echo
echo; echo "--- GET ONE";   curl -s "$API_URL/tasks/$ID"; echo
echo; echo "--- UPDATE";    curl -s -X PUT "$API_URL/tasks/$ID" -H "Content-Type: application/json" -d '{"status":"completed"}'; echo
echo; echo "--- DELETE";    curl -s -X DELETE "$API_URL/tasks/$ID"; echo
echo; echo "--- GET DELETED (expect 404)"; curl -s -i "$API_URL/tasks/$ID" | head -n 1
