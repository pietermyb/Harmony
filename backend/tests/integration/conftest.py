"""Shared fixtures for integration tests."""

import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"
