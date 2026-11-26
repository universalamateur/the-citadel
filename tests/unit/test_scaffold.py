"""Smoke tests to verify project scaffold is working."""

import json
from pathlib import Path


def test_policies_dir_exists(policies_dir):
    assert policies_dir.exists()
    assert (policies_dir / "schemas").is_dir()
    assert (policies_dir / "profiles").is_dir()
    assert (policies_dir / "policies").is_dir()


def test_routing_decision_schema_valid(policies_dir):
    schema_path = policies_dir / "schemas" / "routing-decision.schema.json"
    schema = json.loads(schema_path.read_text())
    assert schema["title"] == "RoutingDecision"
    assert "request_id" in schema["properties"]


def test_task_envelope_schema_valid(policies_dir):
    schema_path = policies_dir / "schemas" / "task-envelope.schema.json"
    schema = json.loads(schema_path.read_text())
    assert schema["title"] == "TaskEnvelope"
    assert "signature" in schema["properties"]


def test_sample_routing_decision_fixture(sample_routing_decision):
    assert sample_routing_decision["intent"] == "implement_bugfix"
    assert sample_routing_decision["confidence"] == 0.85
    assert len(sample_routing_decision["agent_topology"]) == 2


def test_runtime_profile_exists(policies_dir):
    profile = policies_dir / "profiles" / "runtime" / "rootless-dev.yaml"
    assert profile.exists()


def test_admission_rules_exist(policies_dir):
    rules = policies_dir / "policies" / "admission" / "rules.yaml"
    assert rules.exists()
