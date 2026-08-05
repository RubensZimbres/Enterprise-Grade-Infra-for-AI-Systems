#!/usr/bin/env python3
import os
import re
import sys

# Regexes for secrets and mock keys
SECRET_PATTERNS = {
    "Stripe Secret Key": r"sk_(test|live)_[0-9a-zA-Z]{12,}",
    "Google API Key": r"AIzaSy[0-9a-zA-Z_-]{33}",
    "AWS Access Key ID": r"\bAKIA[0-9A-Z]{16}\b",
    "Generic Secret assignment": r"(api_key|secret_key|private_key|stripe_api_key|stripe_webhook_secret|redis_password|db_password)\s*=\s*['\"](?![pP][lL][aA][cC][eE][hH][oO][lL][dD][eE][rR]\b)[a-zA-Z0-9_-]{16,}['\"]"
}

# Directories to exclude
EXCLUDE_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "venv",
    ".venv",
    "__pycache__",
    "playwright-report",
    "test-results",
    "images"
}

# Files to exclude
EXCLUDE_FILES = {
    "scan_secrets.py",
    "package-lock.json",
    "package.json",
    "yarn.lock",
    ".gitignore",
    ".gitattributes",
}

def scan_file(file_path):
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line_num, line in enumerate(f, 1):
                for name, pattern in SECRET_PATTERNS.items():
                    # For generic secret assignment, we check if it is active code
                    match = re.search(pattern, line)
                    if match:
                        # Avoid matching placeholder values if they contain 'placeholder'
                        matched_str = match.group(0)
                        if "placeholder" in matched_str.lower() or "your-project" in matched_str.lower():
                            continue
                        print(f"❌ ERROR: Potential secret detected in {file_path}:{line_num}")
                        print(f"   Pattern: {name}")
                        print(f"   Line: {line.strip()[:100]}")
                        print("\n=== GOVERNANCE VIOLATION ===")
                        print("Production credentials must NOT be stored in the codebase.")
                        print("Use Google Secret Manager to inject secrets into your deployment.")
                        print("============================\n")
                        return True
    except Exception as e:
        # Ignore files we can't read
        pass
    return False

def main():
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    print(f"Starting repository-wide secret scanning in {root_dir}...")
    
    found_secrets = False
    
    for root, dirs, files in os.walk(root_dir):
        # Exclude directories in place
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        
        for file in files:
            if file in EXCLUDE_FILES:
                continue
            
            # Skip binary files by extension
            if file.endswith((".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".db", ".tfplan", ".zip", ".tar.gz")):
                continue
                
            file_path = os.path.join(root, file)
            # Relative path for display
            rel_path = os.path.relpath(file_path, root_dir)
            
            if scan_file(file_path):
                found_secrets = True
                
    if found_secrets:
        print("Build failed due to secret scanning policy violation.")
        sys.exit(1)
    else:
        print("✅ No secrets detected. Secret scanning passed successfully.")
        sys.exit(0)

if __name__ == "__main__":
    main()
