"""Why an InstaPay bank SMS came without InstaPay's notification: one cause,
and a fix only when the phone's own state proves it."""

from typing import Any

import pytest

from relay.domain.delivery import parse_delivery
from relay.domain.instapay_why import why_no_instapay


def record(**capture: Any) -> dict[str, Any]:
    state = {
        "network": "wifi",
        "validated": True,
        "instapay_installed": True,
        "instapay_stopped": False,
        "instapay_allowed": True,
        "instapay_connected": True,
    }
    state.update(capture)
    return {"source": "live", "trigger": "receiver", "capture": state}


def fixes(found: dict[str, Any]) -> list[str]:
    return [fix["cause"] for fix in found["fixes"]]


def test_phone_state_keeps_instapay_fields() -> None:
    kept = parse_delivery(
        record(instapay_last_seen="2026-12-22T12:21:38Z", instapay_stopped="yes")
    )
    assert kept is not None
    capture = kept["capture"]
    assert isinstance(capture, dict)
    assert capture["instapay_installed"] is True
    assert capture["instapay_connected"] is True
    assert capture["instapay_last_seen"] == "2026-12-22T12:21:38+00:00"
    assert "instapay_stopped" not in capture  # not a boolean: dropped


def test_late_notification_wins_and_has_no_fix() -> None:
    found = why_no_instapay(record(instapay_stopped=True), late_minutes=111)
    assert found["cause"] == "late"
    assert found["minutes"] == 111
    assert found["fixes"] == []


@pytest.mark.parametrize(
    ("capture", "cause", "fix"),
    [
        (
            {"instapay_installed": False},
            "instapay_not_installed",
            ["instapay_not_installed"],
        ),
        ({"instapay_allowed": False}, "reader_off", ["notification_access_off"]),
        ({"instapay_connected": False}, "reader_disconnected", []),
        ({"instapay_stopped": True}, "instapay_stopped", ["instapay_stopped"]),
        ({"network": "none", "validated": False}, "no_internet", []),
        ({"validated": False}, "no_internet", []),
        ({}, "instapay_silent", []),
    ],
)
def test_each_cause(capture: dict[str, Any], cause: str, fix: list[str]) -> None:
    found = why_no_instapay(record(**capture), late_minutes=None)
    assert found["cause"] == cause
    assert fixes(found) == fix
    for one in found["fixes"]:
        assert one["en"] and one["ar"]


def test_first_cause_that_holds() -> None:
    found = why_no_instapay(
        record(instapay_allowed=False, instapay_stopped=True), late_minutes=None
    )
    assert found["cause"] == "reader_off"


@pytest.mark.parametrize(
    "delivery",
    [
        None,
        "broken",
        {"source": "live"},
        {"capture": {"network": "wifi", "screen_on": False}},  # app before 1.1.2
    ],
)
def test_old_or_broken_record_says_so_without_fix(delivery: Any) -> None:
    found = why_no_instapay(delivery, late_minutes=None)
    assert found == {"cause": "no_record", "fixes": []}
