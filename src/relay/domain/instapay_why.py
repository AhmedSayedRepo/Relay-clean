"""Why an InstaPay bank SMS came without InstaPay's own notification.

The bank SMS phone (1.1.2+) records with each SMS whether the InstaPay app is
installed, whether Android has it stopped, whether Relay's reader of its
notifications is allowed and connected, and the network then (see
``domain.delivery``). One cause is named, the first that holds; a fix comes
only with a cause the phone proved (``domain.phone_fixes``). When nothing on
the phone explains it, InstaPay itself posted nothing: that is said plainly,
with no list of things to try.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from relay.domain.agent import JsonValue
from relay.domain.delivery import parse_delivery
from relay.domain.phone_fixes import PhoneFix, fix

# InstaPay's notification may still come this long after its bank SMS.
MISSING_AFTER = timedelta(minutes=10)
# A notification of the same amount this long after the SMS counts as late.
LATE_WITHIN = timedelta(hours=12)

_FIELDS = (
    "instapay_installed",
    "instapay_stopped",
    "instapay_allowed",
    "instapay_connected",
)


def _fixes(*found: PhoneFix) -> list[dict[str, Any]]:
    return [{"cause": one.cause, "en": one.en, "ar": one.ar} for one in found]


def why_no_instapay(delivery: JsonValue, late_minutes: int | None) -> dict[str, Any]:
    """``{"cause", "fixes"}`` (and ``"minutes"`` when the notification came
    late) for an InstaPay bank SMS with no InstaPay notification."""
    if late_minutes is not None:
        return {"cause": "late", "minutes": late_minutes, "fixes": []}
    kept = parse_delivery(delivery)
    state = kept.get("capture") if kept else None
    if not isinstance(state, dict) or not any(key in state for key in _FIELDS):
        return {"cause": "no_record", "fixes": []}
    if state.get("instapay_installed") is False:
        return {
            "cause": "instapay_not_installed",
            "fixes": _fixes(fix("instapay_not_installed")),
        }
    if state.get("instapay_allowed") is False:
        return {"cause": "reader_off", "fixes": _fixes(fix("notification_access_off"))}
    if state.get("instapay_connected") is False:
        # Relay asks Android to connect it again by itself: nothing to set.
        return {"cause": "reader_disconnected", "fixes": []}
    if state.get("instapay_stopped") is True:
        return {"cause": "instapay_stopped", "fixes": _fixes(fix("instapay_stopped"))}
    if state.get("network") == "none" or state.get("validated") is False:
        return {"cause": "no_internet", "fixes": []}
    return {"cause": "instapay_silent", "fixes": []}


def late_minutes(sms_at: datetime, notices: Iterable[datetime]) -> int | None:
    """Minutes from the SMS to the first InstaPay notification of the same
    transfer that came after it (within LATE_WITHIN), or None."""
    after = [at for at in notices if sms_at < at <= sms_at + LATE_WITHIN]
    if not after:
        return None
    return int((min(after) - sms_at).total_seconds() // 60)
