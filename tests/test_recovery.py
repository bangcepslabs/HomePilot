from types import SimpleNamespace

import pytest
from homepilot.services.recovery import RecoveryContext, assess_recovery, transition_action


def policy(**overrides):
    values = {
        "enabled": True,
        "allowed_actions": ["RESTART"],
        "allowed_incident_types": ["SERVICE_HEALTH"],
        "minimum_consecutive_failures": 3,
        "minimum_incident_seconds": 60,
        "maximum_attempts": 2,
        "cooldown_seconds": 900,
        "approval_required": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def context(**overrides):
    values = {
        "action": "RESTART",
        "health_state": "UNHEALTHY",
        "service_enabled": True,
        "incident_type": "SERVICE_HEALTH",
        "incident_age_seconds": 120,
        "consecutive_failures": 4,
        "maintenance_active": False,
        "action_in_progress": False,
        "cooldown_remaining_seconds": 0,
        "attempts_in_window": 0,
        "executor_available": False,
        "allowlisted_target": True,
    }
    values.update(overrides)
    return RecoveryContext(**values)


def test_recovery_decision_requires_fresh_confirmed_incident_and_approval():
    decision = assess_recovery(policy(), context())
    assert decision.allowed is True
    assert decision.requires_approval is True
    assert decision.execution_available is False


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"health_state": "STALE"}, "STALE"),
        ({"health_state": "UNKNOWN"}, "UNKNOWN"),
        ({"maintenance_active": True}, "maintenance_active"),
        ({"service_enabled": False}, "service_disabled"),
        ({"action_in_progress": True}, "action_in_progress"),
        ({"cooldown_remaining_seconds": 10}, "cooldown_active"),
        ({"attempts_in_window": 2}, "attempt_limit_reached"),
        ({"allowlisted_target": False}, "target_not_allowlisted"),
    ],
)
def test_recovery_policy_blocks_unsafe_conditions(changes, reason):
    decision = assess_recovery(policy(), context(**changes))
    assert decision.allowed is False
    assert reason in decision.reasons


def test_automatic_mode_stays_blocked_when_policy_requires_approval():
    decision = assess_recovery(
        policy(approval_required=True), context(mode="AUTOMATIC", executor_available=True)
    )
    assert decision.allowed is False
    assert "approval_required" in decision.reasons


def test_action_state_machine_rejects_terminal_reexecution():
    assert transition_action("AWAITING_APPROVAL", "APPROVE") == "APPROVED"
    assert transition_action("APPROVED", "QUEUE") == "QUEUED"
    assert transition_action("SUCCEEDED", "QUEUE") is None
    assert transition_action("RUNNING", "CANCEL") is None
