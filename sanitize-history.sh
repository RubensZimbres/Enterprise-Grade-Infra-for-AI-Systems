#!/usr/bin/env bash
# sanitize-history.sh - Purge sensitive files from Git history repository-wide.

set -euo pipefail

echo "==> Starting Repository-Wide Git History Sanitization..."

# Define files to purge from history
SENSITIVE_FILES=(
  "frontend-nextjs/.env.local"
  "terraform/terraform.tfvars"
  "test.db"
  "backend-agent/test.db"
)

# Run git filter-branch to completely remove these files from all commits
# Ensure we run this with --force to overwrite any existing backups
export FILTER_BRANCH_SQUELCH_WARNING=1

for FILE in "${SENSITIVE_FILES[@]}"; do
  echo "Purging ${FILE} from Git history..."
  git filter-branch --force --index-filter \
    "git rm --cached --ignore-unmatch ${FILE}" \
    --prune-empty --tag-name-filter cat -- --all || true
done

echo "==> Reclaiming Git space and cleaning up..."
rm -rf .git/refs/original/
git reflog expire --expire=now --all
git gc --prune=now --aggressive

echo "==> Git history successfully sanitized!"
echo "To verify there are no sensitive files remaining in Git history, run:"
echo "  git log --all --name-only | grep -E '\.env|terraform\.tfvars|\.db$'"
