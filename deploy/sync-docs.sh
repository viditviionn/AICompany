#!/usr/bin/env bash
# Publish the docs to the nginx web root for https://<domain>/docs.
#
# Why this exists: the repo lives under /root (mode 700), which nginx's www-data
# user cannot traverse — so docs are served from a copy in /var/www. Run this
# after every `git pull` / rsync that changes anything under docs/.
#
# Usage (on the VPS, as root):
#   bash deploy/sync-docs.sh
# Or from your laptop:
#   ssh hostinger 'cd /root/AICompany && bash deploy/sync-docs.sh'
#
# Idempotent: safe to run any number of times. No nginx reload needed (static files).

set -euo pipefail

# Resolve the repo's docs/ dir relative to this script (deploy/ is alongside docs/).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$(cd "$SCRIPT_DIR/.." && pwd)/docs"
DEST="/var/www/aicompany-docs"

if [[ ! -d "$SRC" ]]; then
  echo "ERROR: docs source not found at $SRC" >&2
  exit 1
fi

echo "Publishing docs: $SRC  ->  $DEST"
mkdir -p "$DEST"

# Mirror only the publishable files (PDF/HTML/MD); --delete prunes removed docs.
# The PDF generators (*.py) are intentionally NOT published.
rsync -a --delete \
  --include='*/' \
  --include='*.pdf' --include='*.html' --include='*.md' \
  --exclude='*' \
  "$SRC"/ "$DEST"/

# nginx (www-data) must be able to read everything.
chown -R www-data:www-data "$DEST"
chmod -R a+rX "$DEST"

echo "Published $(find "$DEST" -maxdepth 1 -type f | wc -l | tr -d ' ') file(s)."
echo "Live at: https://aicompany.datallmai.com/docs/"
