"""Shared test helpers."""
from unittest.mock import patch


def as_health_worker(testcase):
    """Let /api/check through as if a health worker were logged in.

    The real login check (require_health_worker) is tested on its own in
    test_accounts.py; tests about the safety check itself skip it.
    """
    p = patch("ironclad_engine.api.v1_api.require_health_worker", return_value="token")
    p.start()
    testcase.addCleanup(p.stop)
