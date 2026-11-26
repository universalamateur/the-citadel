"""Shared test fixtures for The Citadel."""

import pytest
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
POLICIES_DIR = REPO_ROOT / "citadel-policies"


@pytest.fixture
def policies_dir():
    """Path to the citadel-policies directory."""
    return POLICIES_DIR


@pytest.fixture
def sample_routing_decision():
    """A valid sample RoutingDecision for testing."""
    return {
        "request_id": "req_01JTEST000001",
        "intent": "implement_bugfix",
        "agent_topology": ["implementer", "test"],
        "runtime_profile_ref": "rootless-dev",
        "egress_profile_ref": "forge-only",
        "secret_profile_ref": "forge-read",
        "source_ref": {
            "repo": "test-group/test-project",
            "git_ref": "refs/heads/main",
        },
        "expected_outputs": ["patch", "test-report"],
        "timeout_seconds": 1800,
        "confidence": 0.85,
    }
