from unittest.mock import MagicMock, patch
import sys
import importlib.util
import os

# Setup mocks for dependencies BEFORE importing the real module
mock_genai = MagicMock()
mock_genai_types = MagicMock()
# This ensures that 'from google.genai.types import CreateCachedContentConfig' works
mock_genai.types = mock_genai_types

# Resolve the absolute path to cache_manager.py
# Assuming test_cache.py is in backend-agent/tests/ and cache_manager.py is in backend-agent/
current_dir = os.path.dirname(os.path.abspath(__file__))
module_path = os.path.join(current_dir, "../cache_manager.py")

# Patch sys.modules to include the mocks
with patch.dict(
    sys.modules,
    {
        "google.genai": mock_genai,
        "google.genai.types": mock_genai_types,
        "config": MagicMock(),
    },
):
    # Load the real module
    spec = importlib.util.spec_from_file_location("cache_manager_real", module_path)
    cache_manager_real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cache_manager_real)


def test_cache_manager_creation():
    # Test the class initialization
    # We need to patch the client on the loaded module's namespace or the mock we injected
    with patch("google.genai.Client"):
        # Reset the mock because the module import already triggered one call (the singleton)
        cache_manager_real.genai.Client.reset_mock()

        # Access the CacheManager class from the loaded module
        CacheManager = cache_manager_real.CacheManager

        # We need to ensure the Client call inside __init__ uses our mock
        # cache_manager_real.genai.Client is the one being called.

        cm = CacheManager()
        assert cm.ttl == "3600s"
        # The client is built lazily now: constructing it in __init__ made the
        # module unimportable without GCP credentials.
        cache_manager_real.genai.Client.assert_not_called()
        _ = cm.client
        cache_manager_real.genai.Client.assert_called_once()


def _long_enough_instruction():
    """Text comfortably above the Vertex minimum cacheable token count."""
    return "Enterprise policy paragraph. " * 2000


def test_get_or_create_cache_success():
    CacheManager = cache_manager_real.CacheManager

    mock_client_cls = cache_manager_real.genai.Client
    mock_client_instance = mock_client_cls.return_value
    mock_client_instance.caches.list.return_value = []

    mock_cache_obj = MagicMock()
    mock_cache_obj.name = "projects/123/caches/abc"
    mock_cache_obj.expire_time = "tomorrow"
    mock_client_instance.caches.create.return_value = mock_cache_obj

    with patch.object(cache_manager_real, "SYSTEM_INSTRUCTION_TEXT",
                      _long_enough_instruction()):
        cm = CacheManager()
        result = cm.get_or_create_cache()

    assert result == "projects/123/caches/abc"
    assert cm.cache_name == "projects/123/caches/abc"
    mock_client_instance.caches.create.assert_called_once()


def test_short_instruction_disables_caching_without_calling_the_api():
    """The shipped system instruction is ~240 tokens, far below the Vertex
    minimum, so caches.create() always failed with INVALID_ARGUMENT and the
    error was swallowed. Detect it up front instead."""
    CacheManager = cache_manager_real.CacheManager
    mock_client_instance = cache_manager_real.genai.Client.return_value
    mock_client_instance.caches.create.reset_mock()

    with patch.object(cache_manager_real, "SYSTEM_INSTRUCTION_TEXT", "short prompt"):
        cm = CacheManager()
        assert cm.get_or_create_cache() is None

    mock_client_instance.caches.create.assert_not_called()


def test_existing_cache_is_reused_instead_of_recreated():
    """get_or_create_cache only ever created, so each Cloud Run instance minted
    (and paid to store) its own hourly cache."""
    CacheManager = cache_manager_real.CacheManager
    mock_client_instance = cache_manager_real.genai.Client.return_value
    mock_client_instance.caches.create.reset_mock()

    existing = MagicMock()
    existing.display_name = cache_manager_real.CACHE_DISPLAY_NAME
    existing.name = "projects/123/caches/existing"
    mock_client_instance.caches.list.return_value = [existing]

    with patch.object(cache_manager_real, "SYSTEM_INSTRUCTION_TEXT",
                      _long_enough_instruction()):
        cm = CacheManager()
        result = cm.get_or_create_cache()

    assert result == "projects/123/caches/existing"
    mock_client_instance.caches.create.assert_not_called()


def test_get_or_create_cache_failure():
    CacheManager = cache_manager_real.CacheManager

    mock_client_instance = cache_manager_real.genai.Client.return_value
    mock_client_instance.caches.list.return_value = []
    mock_client_instance.caches.create.side_effect = Exception("API Error")

    with patch.object(cache_manager_real, "SYSTEM_INSTRUCTION_TEXT",
                      _long_enough_instruction()):
        cm = CacheManager()
        result = cm.get_or_create_cache()

    assert result is None
