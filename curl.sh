#!/usr/bin/env bash
set -e
URL="https://YOUR-REPL-URL"
curl -s -X POST "$URL/ingest" -H "Content-Type: application/json" -d @sample.json | jq .
curl -s "$URL/apps" | jq '.[0]'
