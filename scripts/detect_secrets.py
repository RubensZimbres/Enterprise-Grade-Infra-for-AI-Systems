#!/usr/bin/env python3
import sys
import re
import subprocess
import os

# Define regex patterns for secrets
SECRET_PATTERNS = {
    "Stripe Secret Key (Test)": re.compile(r"sk_test_[a-zA-Z0-9_-]{5,}"),
    "Stripe Secret Key (Live)": re.compile(r"sk_live_[a-zA-Z0-9_-]{5,}"),
    "Stripe Webhook Secret": re.compile(r"whsec_[a-zA-Z0-9_-]{5,}"),
    "Firebase API Key": re.compile(r"AIzaSy[a-zA-Z0-9_-]{5,}"),
    "AWS Access Key ID": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Private Key": re.compile(r"-----BEGIN (RSA|EC|DSA|OPENSSH) PRIVATE KEY-----"),
}

# Paths/directories to ignore
IGNORE_SUBSTRINGS = [
    "node_modules",
    "venv",
    ".venv",
    ".next",
    "playwright-report",
    "test-results",
    "detect_secrets.py",
    "scan_secrets.py",
    ".git",
]

IGNORE_EXTENSIONS = [
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".example",
    ".template",
    ".dist",
]

FORBIDDEN_TRACKED_PATTERNS = [
    re.compile(r"(^|/)\.env(\.local|\.development|\.production|\.test)?$"),
    re.compile(r"(^|/)[^/]+\.tfvars$"),
    re.compile(r"(^|/)[^/]+\.tfplan$"),
]

def should_ignore(path):
    if path.endswith(".db"):
        return True
    path_lower = path.lower()
    for sub in IGNORE_SUBSTRINGS:
        if sub in path_lower:
            return True
    for ext in IGNORE_EXTENSIONS:
        if path_lower.endswith(ext):
            return True
    return False

def check_forbidden_filename(file_path):
    # Check if the filename itself is forbidden to be tracked
    norm_path = file_path.replace("\\", "/")
    for pattern in FORBIDDEN_TRACKED_PATTERNS:
        if pattern.search(norm_path):
            if not norm_path.endswith(".example") and not norm_path.endswith(".template"):
                return True
    return False

def get_files_to_scan():
    if len(sys.argv) > 1:
        # Arguments passed by pre-commit or CLI
        return [arg for arg in sys.argv[1:] if os.path.isfile(arg)]
    
    # Otherwise check tracked git files or walk current dir
    try:
        output = subprocess.check_output(["git", "ls-files"], text=True)
        return output.splitlines()
    except Exception:
        files = []
        for root, _, filenames in os.walk("."):
            for f in filenames:
                files.append(os.path.join(root, f))
        return files

def main():
    files = get_files_to_scan()
    found_issues = False

    for file_path in files:
        if not os.path.exists(file_path):
            continue

        # Check forbidden filename
        if check_forbidden_filename(file_path):
            print(f"[SECURITY ALERT] Forbidden sensitive file detected in index: {file_path}")
            found_issues = True
            continue

        if should_ignore(file_path):
            continue

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line_num, line in enumerate(f, 1):
                    for name, pattern in SECRET_PATTERNS.items():
                        match = pattern.search(line)
                        if match:
                            matched_str = match.group(0)
                            lower_matched = matched_str.lower()
                            if "placeholder" in lower_matched or "your-project" in lower_matched or "mock" in lower_matched:
                                continue
                            print(f"[SECURITY ALERT] Found {name} in {file_path} on line {line_num}: {matched_str}")
                            found_issues = True
        except Exception:
            pass

    if found_issues:
        print("\n" + "="*80)
        print("CRITICAL SECURITY ERROR: Secret scanning failed! One or more secrets or sensitive files were detected.")
        print("Please do NOT commit active credentials, environment variables, or sensitive config files to Git.")
        print("How to use secure configuration:")
        print("  1. Store all production credentials securely in Google Cloud Secret Manager.")
        print("  2. Inject secrets at runtime using environment variables.")
        print("  3. For local development, copy the provided '.example' templates (e.g. 'frontend-nextjs/.env.local.example' or 'terraform/terraform.tfvars.example').")
        print("="*80 + "\n")
        sys.exit(1)

    print("Secret scanning passed. No active secrets detected.")
    sys.exit(0)

if __name__ == "__main__":
    main()
