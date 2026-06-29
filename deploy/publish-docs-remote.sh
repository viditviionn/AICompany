#!/usr/bin/env bash
# One-command docs deploy from your laptop to the live site.
#
# Does, in order:
#   1. Regenerate every PDF from its Markdown source (so PDFs match the docs).
#   2. rsync the docs/ folder to the VPS repo.
#   3. Run deploy/sync-docs.sh on the VPS (publish to the nginx web root).
#   4. Verify the live /docs URLs return 200.
#
# Usage (from anywhere in the repo):
#   bash deploy/publish-docs-remote.sh
#
# Assumes: an `ssh hostinger` alias (see deploy docs), and backend/.venv exists
# for the PDF generators. Override the host/domain via env if needed:
#   SSH_HOST=hostinger DOMAIN=aicompany.datallmai.com bash deploy/publish-docs-remote.sh

set -euo pipefail

SSH_HOST="${SSH_HOST:-hostinger}"
DOMAIN="${DOMAIN:-aicompany.datallmai.com}"
REMOTE_DIR="${REMOTE_DIR:-/root/AICompany}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$REPO/backend/.venv/bin/python"
cd "$REPO"

echo "==> 1/4  Regenerating PDFs"
if [[ -x "$PY" ]]; then
  for gen in docs/generate_pdf.py docs/generate_brief.py docs/generate_comparison.py \
             docs/generate_interview_pdf.py docs/generate_deepdive_pdf.py; do
    [[ -f "$gen" ]] && { echo "    - $gen"; "$PY" "$gen"; }
  done
else
  echo "    (skipped: $PY not found — shipping existing PDFs as-is)"
fi

echo "==> 2/4  Syncing docs/ to $SSH_HOST:$REMOTE_DIR/docs"
rsync -az --delete \
  --include='*/' \
  --include='*.pdf' --include='*.html' --include='*.md' --include='*.py' \
  --exclude='*' \
  -e "ssh -o ConnectTimeout=20 -o BatchMode=yes" \
  docs/ "$SSH_HOST:$REMOTE_DIR/docs/"

echo "==> 3/4  Publishing on the VPS (sync-docs.sh)"
ssh -o ConnectTimeout=20 -o BatchMode=yes "$SSH_HOST" \
  "cd $REMOTE_DIR && bash deploy/sync-docs.sh"

echo "==> 4/4  Verifying live URLs"
fail=0
check() {
  local code; code="$(curl -s -m20 -o /dev/null -w '%{http_code}' "$1")"
  printf '    %-72s %s\n' "$1" "$code"
  [[ "$code" == "200" ]] || fail=1
}
check "https://$DOMAIN/docs/"
check "https://$DOMAIN/docs/AI-Company-OS.pdf"
check "https://$DOMAIN/docs/AI-Company-OS-Component-Deep-Dive.pdf"
check "https://$DOMAIN/docs/AI-Company-OS-Interview-Prep.pdf"

if [[ "$fail" == "0" ]]; then
  echo "==> Done. Live at https://$DOMAIN/docs/"
else
  echo "==> WARNING: one or more URLs did not return 200." >&2
  exit 1
fi
