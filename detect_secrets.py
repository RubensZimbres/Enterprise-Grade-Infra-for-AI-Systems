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
}

# Paths to ignore
IGNORE_SUBSTRINGS = [
    "node_modules",
    "venv",
    ".venv",
    ".next",
    "test",
    "e2e",
    "playwright",
    "detect_secrets.py",
    "after_review.tfplan",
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

def should_ignore(path):
    # Ignore binary database files
    if path.endswith(".db"):
        return True
    for sub in IGNORE_SUBSTRINGS:
        if sub in path.lower():
            return True
    for ext in IGNORE_EXTENSIONS:
        if path.endswith(ext):
            return True
    return False

def get_files_to_scan():
    # If file arguments are provided (e.g. by pre-commit), use them.
    # Otherwise, use git ls-files.
    if len(sys.argv) > 1:
        return sys.argv[1:]
    
    try:
        output = subprocess.check_output(["git", "ls-files"], text=True)
        return output.splitlines()
    except Exception as e:
        print(f"Error listing tracked files: {e}")
        return []

def main():
    files = get_files_to_scan()
    found_secrets = False

    for file_path in files:
        if not os.path.exists(file_path):
            continue
        if should_ignore(file_path):
            continue
            
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line_num, line in enumerate(f, 1):
                    for name, pattern in SECRET_PATTERNS.items():
                        match = pattern.search(line)
                        if match:
                            # Verify if it's a template placeholder
                            matched_str = match.group(0)
                            if "placeholder" in matched_str.lower():
                                continue
                            print(f"[SECURITY ALERT] Found {name} in {file_path} on line {line_num}: {matched_str}")
                            found_secrets = True
        except Exception as e:
            # Skip errors reading non-text/binary files
            pass

    if found_secrets:
        print("\n" + "="*80)
        print("CRITICAL SECURITY ERROR: Secret scanning failed! One or more secrets were detected.")
        print("Please do NOT commit active credentials, environment variables, or databases to Git.")
        print("How to use the secure secret vault instead:")
        print("  1. Store all production credentials securely in the Enterprise Secret Manager (Google Cloud Secret Manager).")
        print("  2. Inject secrets at runtime using environment variables or volume mounts in your container / service.")
        print("  3. For local development, copy the provided '.example' templates (e.g. 'frontend-nextjs/.env.local.example' or 'terraform/terraform.tfvars.example') and fill in local placeholder values.")
        print("="*80 + "\n")
        sys.exit(1)

    print("Secret scanning passed. No active secrets detected.")
    sys.exit(0)

if __name__ == "__main__":
    main()
