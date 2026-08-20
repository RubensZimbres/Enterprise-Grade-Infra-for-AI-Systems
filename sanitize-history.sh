#!/usr/bin/env bash
# sanitize-history.sh - Purge sensitive files from Git history repository-wide.

set -euo pipefail

echo "==> Starting Repository-Wide Git History Sanitization..."

# Define sensitive files/patterns to purge from Git history
SENSITIVE_FILES=(
  "frontend-nextjs/.env.local"
  "terraform/terraform.tfvars"
  "test.db"
  "backend-agent/test.db"
  "terraform/after_review.tfplan"
  "terraform/first_plan"
  "terraform/nextjs-3-plan"
  "terraform/plan_js_sql_optim"
  "terraform/plan_perfect"
  "terraform/plano.txt"
  "terraform/Terraform_plan.txt"
)

# Use git filter-repo or filter-branch to completely remove sensitive files from all commits
if command -v git-filter-repo >/dev/null 2>&1; then
  echo "Using git-filter-repo for fast history rewriting..."
  ARGS=()
  for FILE in "${SENSITIVE_FILES[@]}"; do
    ARGS+=("--path" "${FILE}")
  done
  git filter-repo "${ARGS[@]}" --invert-paths --force
else
  echo "Falling back to git filter-branch..."
  export FILTER_BRANCH_SQUELCH_WARNING=1
  for FILE in "${SENSITIVE_FILES[@]}"; do
    echo "Purging ${FILE} from Git history..."
    git filter-branch --force --index-filter \
      "git rm --cached --ignore-unmatch ${FILE}" \
      --prune-empty --tag-name-filter cat -- --all || true
  done
fi

echo "==> Reclaiming Git space and cleaning up..."
rm -rf .git/refs/original/ 2>/dev/null || true
git reflog expire --expire=now --all 2>/dev/null || true
git gc --prune=now --aggressive 2>/dev/null || true

echo "==> Git history successfully sanitized!"
