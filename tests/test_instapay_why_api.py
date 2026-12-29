"""The Bank SMS page and the "InstaPay not confirming" warning say why an
InstaPay bank SMS came without InstaPay's notification."""

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, available_timezones

import pytest
from httpx import AsyncClient

from relay.infrastructure.config import Settings
from tests.test_events import event, headers, provision

BATCH = "/api/v1/device/events/batch"
SMS = "notice: You have received EGP {} via InstaPay"
PLAIN = "notice: You have received EGP {} in your account"
STOPPED = {
    "source": "live",
    "trigger": "receiver",
    "capture": {
        "network": "wifi",
        "validated": True,
        "instapay_installed": True,
        "instapay_stopped": True,
        "instapay_allowed": True,
        "instapay_connected": True,
    },
}


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """Make it local noon now. These tests send SMS from hours ago and read
    today's, so a run just after midnight would otherwise miss them."""
    now = datetime.now(UTC)
    noon = next(
        name
        for name in sorted(available_timezones())
        if now.astimezone(ZoneInfo(name)).hour == 12
    )
    return settings.model_copy(update={"receipt_timezone": noon})


async def send(
    client: AsyncClient,
    bundle: dict[str, Any],
    body: str,
    at: datetime,
    *,
    sender: str = "ALERT-SVC",
    delivery: dict[str, Any] | None = None,
) -> None:
    item = event(bundle["installation_id"], body=body, sender=sender)
    item["occurred_at"] = at.astimezone(UTC).isoformat()
    if sender == "InstaPay":
        item["metadata"] = {"rule_id": "instapay-app"}
    if delivery is not None:
        item["delivery"] = delivery
    sent = await client.post(BATCH, headers=headers(bundle), json={"events": [item]})
    assert sent.json()["results"][0]["status"] == "accepted", sent.text


async def rows(client: AsyncClient, auth: dict[str, str]) -> dict[str, Any]:
    page = await client.get("/api/v1/bank-sms", headers=auth)
    return {row["amount"]: row for row in page.json()["items"]}


@pytest.mark.asyncio
async def test_row_names_the_cause_and_its_fix(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, bundle = await provision(client, auth_headers, "why-stopped")
    now = datetime.now(UTC)
    await send(
        client, bundle, SMS.format("150.00"), now - timedelta(hours=2), delivery=STOPPED
    )
    why = (await rows(client, auth_headers))["150.00"]["instapay_why"]
    assert why["cause"] == "instapay_stopped"
    assert [fix["cause"] for fix in why["fixes"]] == ["instapay_stopped"]


@pytest.mark.asyncio
async def test_late_notification_is_named_with_its_minutes(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, bundle = await provision(client, auth_headers, "why-late")
    now = datetime.now(UTC).replace(microsecond=0)
    await send(client, bundle, SMS.format("857.00"), now - timedelta(hours=3))
    await send(
        client,
        bundle,
        "InstaPay · You received EGP 857.00",
        now - timedelta(hours=1),
        sender="InstaPay",
    )
    why = (await rows(client, auth_headers))["857.00"]["instapay_why"]
    assert why == {"cause": "late", "minutes": 120, "fixes": []}


@pytest.mark.asyncio
async def test_no_cause_where_none_is_owed(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, bundle = await provision(client, auth_headers, "why-none")
    now = datetime.now(UTC)
    await send(client, bundle, SMS.format("10.00"), now - timedelta(minutes=5))
    await send(client, bundle, PLAIN.format("20.00"), now - timedelta(hours=2))
    found = await rows(client, auth_headers)
    assert found["10.00"]["instapay_why"] is None  # InstaPay may still come
    assert found["20.00"]["instapay_why"] is None  # does not say InstaPay


@pytest.mark.asyncio
async def test_old_app_record_gives_no_record(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, bundle = await provision(client, auth_headers, "why-old")
    now = datetime.now(UTC)
    await send(client, bundle, SMS.format("30.00"), now - timedelta(hours=2))
    why = (await rows(client, auth_headers))["30.00"]["instapay_why"]
    assert why == {"cause": "no_record", "fixes": []}


@pytest.mark.asyncio
async def test_warning_carries_the_cause_without_trial_advice(
    client: AsyncClient, auth_headers: dict[str, str], app: Any
) -> None:
    from relay.infrastructure.alerts import current_alerts, describe

    _, bundle = await provision(client, auth_headers, "why-alert")
    now = datetime.now(UTC)
    await send(
        client,
        bundle,
        SMS.format("44.00"),
        now - timedelta(minutes=30),
        delivery=STOPPED,
    )
    async with app.state.database.session() as session:
        alerts = await current_alerts(session, app.state.settings)
    [alert] = [alert for alert in alerts if alert["kind"] == "no_instapay"]
    assert alert["cause"] == "instapay_stopped"
    assert [fix["cause"] for fix in alert["fixes"]] == ["instapay_stopped"]
    line = describe(alert, ZoneInfo("Africa/Cairo"))
    assert "Open the InstaPay app once" in line
    assert "off and on" not in line


@pytest.mark.asyncio
async def test_warning_reads_the_cause_from_an_owed_sms_only(
    client: AsyncClient, auth_headers: dict[str, str], app: Any
) -> None:
    """A newer outgoing InstaPay SMS, or one under 10 minutes old, is not the
    one whose cause the warning gives."""
    from relay.infrastructure.alerts import current_alerts

    _, bundle = await provision(client, auth_headers, "why-owed")
    now = datetime.now(UTC)
    await send(
        client,
        bundle,
        SMS.format("44.00"),
        now - timedelta(minutes=30),
        delivery=STOPPED,
    )
    online = {
        "source": "live",
        "capture": dict(STOPPED["capture"], instapay_stopped=False),
    }
    await send(
        client,
        bundle,
        "notice: EGP 70.00 debited, sent to Ali via InstaPay",
        now - timedelta(minutes=20),
        delivery=online,
    )
    await send(
        client, bundle, SMS.format("55.00"), now - timedelta(minutes=2), delivery=online
    )
    async with app.state.database.session() as session:
        alerts = await current_alerts(session, app.state.settings)
    [alert] = [alert for alert in alerts if alert["kind"] == "no_instapay"]
    assert alert["cause"] == "instapay_stopped"
