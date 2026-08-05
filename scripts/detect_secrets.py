#!/usr/bin/env python3
import sys
import re
import os

# Define regex patterns for typical secrets and mock secrets
SECRET_PATTERNS = {
    "Stripe API Key": re.compile(r"sk_(live|test)_[a-zA-Z0-9]{24,}"),
    "Google API Key": re.compile(r"AIzaSy[A-Za-z0-9_\-]{35}"),
    "Generic Secret/API Key": re.compile(
        r"(?i)(api_key|secret_key|private_key|db_password)\s*=\s*['\"][a-zA-Z0-9_\-]{16,}['\"]"
    ),
    "Explicit Mock Secret": re.compile(
        r"(?i)(mock_secret|super_secret|test_secret_key)"
    ),
    "Firebase/Stripe Plaintext Secret": re.compile(r"sk_test_[a-zA-Z0-9]+"),
}

# Files or file extensions to completely ignore from scanning
EXCLUDED_FILES = {
    ".pre-commit-config.yaml",
    ".gitignore",
    "README.md",
    "MIGRATION_GUIDE.md",
    "detect_secrets.py",
}

EXCLUDED_PATTERNS = [
    re.compile(r".*\.example$"),
    re.compile(r".*\.png$"),
    re.compile(r".*\.jpg$"),
    re.compile(r".*\.jpeg$"),
    re.compile(r".*\.gif$"),
    re.compile(r".*/tests/.*"),
    re.compile(r".*/__tests__/.*"),
]


def should_scan(filepath):
    # Normalize path
    basename = os.path.basename(filepath)
    if basename in EXCLUDED_FILES:
        return False

    # Check if file is in an excluded pattern (e.g. .example template files)
    for pattern in EXCLUDED_PATTERNS:
        if pattern.match(filepath):
            return False

    # Avoid scanning binary files
    try:
        with open(filepath, "rb") as f:
            chunk = f.read(1024)
            if b"\x00" in chunk:  # Binary file check
                return False
    except Exception:
        return False

    return True


def scan_file(filepath):
    found_secrets = []
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            for lineno, line in enumerate(f, 1):
                # Skip comments to avoid false positives on mock explanations/comments
                if line.strip().startswith("#") or line.strip().startswith("//"):
                    continue

                for name, pattern in SECRET_PATTERNS.items():
                    match = pattern.search(line)
                    if match:
                        found_secrets.append((lineno, line.strip(), name))
    except Exception:
        # If we cannot read the file, skip it
        pass
    return found_secrets


def main():
    files_to_scan = sys.argv[1:]
    if not files_to_scan:
        return 0

    exit_code = 0
    for filepath in files_to_scan:
        if not os.path.exists(filepath):
            continue

        if not should_scan(filepath):
            continue

        secrets = scan_file(filepath)
        if secrets:
            exit_code = 1
            for lineno, line_preview, secret_type in secrets:
                print("=" * 80)
                print(f"🛑 COMMIT BLOCKED: {secret_type} Detected!")
                print("=" * 80)
                print(f"📍 File: {filepath}")
                print(f"📍 Line {lineno}: {line_preview}")
                print("-" * 80)
                print("REMEDIATION STEPS:")
                print(
                    "1. DO NOT commit cleartext secrets, keys, or credentials to Git."
                )
                print(
                    "2. Remove the secret from the file or move it to a local environment file"
                )
                print(
                    "   such as `.env.local` or a non-tracked `terraform.tfvars` file."
                )
                print("3. Refer to the configuration template files for secure setups:")
                print("   - backend-agent/.env.example")
                print("   - frontend-nextjs/.env.example")
                print("   - terraform/terraform.tfvars.example")
                print(
                    "4. If this is a confirmed false positive, you can temporarily bypass"
                )
                print("   this check by committing with: git commit --no-verify")
                print("=" * 80)
                print()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
