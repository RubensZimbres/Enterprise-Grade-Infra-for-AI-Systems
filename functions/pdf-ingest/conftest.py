"""Test bootstrap for the pdf-ingest Cloud Function.

`test_main.py` patches attributes on `main`, but importing `main` at all pulled
in langchain-postgres / langchain-google-vertexai, so the suite could not be
collected without installing the function's full production dependency set.
Mock those modules first, the way backend-agent/tests/conftest.py does.
"""
import os
import sys
from unittest.mock import MagicMock

os.environ.setdefault("PROJECT_ID", "")
os.environ.setdefault("REGION", "us-central1")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_USER", "postgres")
os.environ.setdefault("DB_NAME", "postgres")
os.environ.setdefault("DB_PASSWORD", "test-password")

for _module in (
    "langchain_postgres",
    "langchain_google_vertexai",
    "langchain_community",
    "langchain_community.document_loaders",
    "langchain_text_splitters",
):
    sys.modules.setdefault(_module, MagicMock())

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
