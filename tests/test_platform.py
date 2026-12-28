"""The platform: the owner adds companies, answers sign-up requests and
suspends companies; invites create accounts or add people to companies."""

import re
from typing import Any
from uuid import UUID

from sqlalchemy import delete, update

from relay.infrastructure.models import UserRow
from relay.infrastructure.tenancy import DEFAULT_TENANT_ID, MembershipRow
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD

PASSWORD = "A-new-owner-password-42!"


class Outbox:
    def __init__(self) -> None:
        self.sent: list[Any] = []

    async def send(self, email: Any) -> None:
        self.sent.append(email)

    def token(self, to: str) -> str:
        email = next(item for item in reversed(self.sent) if item.to == to)
        found = re.search(r"#/invite\?token=([A-Za-z0-9_-]+)", email.body)
        assert found, email.body
        return found.group(1)


async def _owner(app: Any) -> Outbox:
    async with app.state.database.session() as session:
        await session.execute(
            update(UserRow)
            .where(UserRow.email == ADMIN_EMAIL)
            .values(platform_admin=True)
        )
        await session.commit()
    outbox = Outbox()
    app.state.mailer = outbox
    return outbox


async def _login(client: Any, email: str, password: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


async def test_only_the_platform_owner_sees_the_platform(app, client, auth_headers):
    denied = await client.get("/api/v1/platform/companies", headers=auth_headers)
    assert denied.status_code == 403
    me = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()
    assert me["platform_admin"] is False
    assert me["company_id"] == str(DEFAULT_TENANT_ID)
    assert [company["id"] for company in me["companies"]] == [str(DEFAULT_TENANT_ID)]


async def test_a_new_company_gets_its_owner_by_invite(app, client, auth_headers):
    outbox = await _owner(app)
    assert (await client.get("/api/v1/auth/me", headers=auth_headers)).json()[
        "platform_admin"
    ] is True
    added = await client.post(
        "/api/v1/platform/companies",
        headers=auth_headers,
        json={
            "name": "Sweet Corner",
            "name_ar": "ركن الحلويات",
            "owner_email": "Mona@Sweet.eg",
        },
    )
    assert added.status_code == 201, added.text
    company = added.json()["id"]
    listed = (
        await client.get("/api/v1/platform/companies", headers=auth_headers)
    ).json()
    sweet = next(item for item in listed["items"] if item["id"] == company)
    assert sweet["branches"] == 1 and sweet["users"] == 0
    assert sweet["owner_email"] == "mona@sweet.eg" and sweet["owner_pending"] is True
    assert "receipts" not in str(sweet.keys()) or sweet["receipts_month"] == 0

    token = outbox.token("mona@sweet.eg")
    shown = (await client.get(f"/api/v1/invites/{token}")).json()
    assert shown == {
        "company": "ركن الحلويات",
        "email": "mona@sweet.eg",
        "existing": False,
    }
    short = await client.post(
        f"/api/v1/invites/{token}/accept", json={"password": "short"}
    )
    assert short.status_code == 422
    done = await client.post(
        f"/api/v1/invites/{token}/accept", json={"password": PASSWORD}
    )
    assert done.status_code == 204, done.text
    # Used once only.
    assert (await client.get(f"/api/v1/invites/{token}")).status_code == 404

    mona = await _login(client, "mona@sweet.eg", PASSWORD)
    me = (await client.get("/api/v1/auth/me", headers=mona)).json()
    assert me["role"] == "ADMIN" and me["platform_admin"] is False
    assert [item["id"] for item in me["companies"]] == [company]
    # Her company starts empty: none of AbuDemo's people or branches.
    people = (await client.get("/api/v1/users", headers=mona)).json()
    emails = [
        item["email"]
        for item in (people["items"] if isinstance(people, dict) else people)
    ]
    assert emails == ["mona@sweet.eg"]
    branches = (await client.get("/api/v1/branches", headers=mona)).json()["items"]
    assert len(branches) == 1
    assert (
        await client.get("/api/v1/platform/companies", headers=mona)
    ).status_code == 403


async def test_sign_up_request_is_approved_or_rejected(app, client, auth_headers):
    outbox = await _owner(app)
    body = {
        "company_name": "Green Mart",
        "contact_name": "Sara",
        "email": "sara@green.eg",
        "phone": "01012345678",
        "branches": 2,
        "notes": "Two branches",
    }
    sent = await client.post("/api/v1/signup-requests", json=body)
    assert sent.status_code == 202
    again = await client.post("/api/v1/signup-requests", json=body)  # one request
    assert again.status_code == 202
    other = await client.post(
        "/api/v1/signup-requests",
        json=body | {"email": "spam@x.eg", "phone": "0100000000"},
    )
    assert other.status_code == 202
    assert any(item.to == ADMIN_EMAIL for item in outbox.sent)  # the owner is told
    bad = await client.post("/api/v1/signup-requests", json=body | {"phone": "call me"})
    assert bad.status_code == 422

    waiting = (
        await client.get("/api/v1/platform/requests", headers=auth_headers)
    ).json()
    assert sorted(item["email"] for item in waiting["items"]) == [
        "sara@green.eg",
        "spam@x.eg",
    ]
    sara = next(item for item in waiting["items"] if item["email"] == "sara@green.eg")
    spam = next(item for item in waiting["items"] if item["email"] == "spam@x.eg")
    approved = await client.post(
        f"/api/v1/platform/requests/{sara['id']}/approve", headers=auth_headers
    )
    assert approved.status_code == 200, approved.text
    rejected = await client.post(
        f"/api/v1/platform/requests/{spam['id']}/reject", headers=auth_headers
    )
    assert rejected.status_code == 200
    twice = await client.post(
        f"/api/v1/platform/requests/{spam['id']}/approve", headers=auth_headers
    )
    assert twice.status_code == 409
    assert (
        await client.get("/api/v1/platform/requests", headers=auth_headers)
    ).json() == {"items": []}
    token = outbox.token("sara@green.eg")
    assert (await client.get(f"/api/v1/invites/{token}")).json()[
        "company"
    ] == "Green Mart"


async def test_suspend_and_join_a_second_company(app, client, auth_headers):
    outbox = await _owner(app)
    added = await client.post(
        "/api/v1/platform/companies",
        headers=auth_headers,
        json={"name": "Nile Pharmacy", "owner_email": "owner@nile.eg"},
    )
    company = added.json()["id"]
    await client.post(
        f"/api/v1/invites/{outbox.token('owner@nile.eg')}/accept",
        json={"password": PASSWORD},
    )
    nile = await _login(client, "owner@nile.eg", PASSWORD)
    # The platform owner cannot lock themselves out.
    own = await client.patch(
        f"/api/v1/platform/companies/{DEFAULT_TENANT_ID}",
        headers=auth_headers,
        json={"status": "SUSPENDED"},
    )
    assert own.status_code == 409
    paused = await client.patch(
        f"/api/v1/platform/companies/{company}",
        headers=auth_headers,
        json={"status": "SUSPENDED"},
    )
    assert paused.json()["status"] == "SUSPENDED"
    blocked = await client.get("/api/v1/auth/me", headers=nile)
    assert blocked.status_code == 403 and "suspended" in blocked.text
    await client.patch(
        f"/api/v1/platform/companies/{company}",
        headers=auth_headers,
        json={"status": "ACTIVE"},
    )
    assert (await client.get("/api/v1/auth/me", headers=nile)).status_code == 200

    # An existing account invited to another company joins it and can switch.
    token_body = await client.post(
        "/api/v1/platform/companies",
        headers=auth_headers,
        json={"name": "Second", "owner_email": ADMIN_EMAIL},
    )
    second = token_body.json()["id"]
    token = outbox.token(ADMIN_EMAIL)
    assert (await client.get(f"/api/v1/invites/{token}")).json()["existing"] is True
    # Joining an existing login needs that login's password: whoever made
    # the account (another company's admin, say) may not be the invitee.
    for body in ({}, {"password": "not-the-right-password"}):
        refused = await client.post(f"/api/v1/invites/{token}/accept", json=body)
        assert refused.status_code == 401, refused.text
    still = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()
    assert second not in {item["id"] for item in still["companies"]}
    joined = await client.post(
        f"/api/v1/invites/{token}/accept", json={"password": ADMIN_PASSWORD}
    )
    assert joined.status_code == 204
    me = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()
    assert {item["id"] for item in me["companies"]} == {str(DEFAULT_TENANT_ID), second}
    switched = await client.get(
        "/api/v1/auth/me", headers=auth_headers | {"X-Relay-Tenant": second}
    )
    assert switched.json()["company_id"] == second
    stranger = await client.get(
        "/api/v1/auth/me", headers=nile | {"X-Relay-Tenant": second}
    )
    assert stranger.status_code == 403


async def test_an_account_made_later_with_the_owners_email_is_not_the_owner(
    app, client, auth_headers
):
    """Only the flag makes the platform owner: a company admin who makes an
    account with the owner's email gets an ordinary account. The operator's
    create-admin command, on the server, flags the owner's account."""
    import hashlib

    from relay.infrastructure import platform
    from relay.infrastructure.platform import owners_email

    email = "owner.later@example.com"
    platform.OWNER_EMAIL_SHA256 = hashlib.sha256(email.encode()).hexdigest()
    try:
        assert owners_email("Owner.Later@example.com ")
        made = await client.post(
            "/api/v1/users",
            headers=auth_headers,
            json={
                "email": "Owner.Later@example.com",
                "role": "ADMIN",
                "password": PASSWORD,
            },
        )
        assert made.status_code == 201, made.text
        later = await _login(client, email, PASSWORD)
        assert not (await client.get("/api/v1/auth/me", headers=later)).json()[
            "platform_admin"
        ]
        assert (
            await client.get("/api/v1/platform/companies", headers=later)
        ).status_code == 403
    finally:
        platform.OWNER_EMAIL_SHA256 = (
            "0000000000000000000000000000000000000000000000000000000000000000"
        )


async def test_an_invite_can_be_sent_again_to_the_same_or_another_email(
    app, client, auth_headers
):
    outbox = await _owner(app)
    added = await client.post(
        "/api/v1/platform/companies",
        headers=auth_headers,
        json={"name": "Late Shop", "owner_email": "first@late.eg"},
    )
    company = added.json()["id"]
    first = outbox.token("first@late.eg")
    again = await client.post(
        f"/api/v1/platform/companies/{company}/invite", headers=auth_headers, json={}
    )
    assert again.json() == {"email": "first@late.eg"}
    second = outbox.token("first@late.eg")
    assert second != first
    # Only the newest link works.
    assert (await client.get(f"/api/v1/invites/{first}")).status_code != 200
    other = await client.post(
        f"/api/v1/platform/companies/{company}/invite",
        headers=auth_headers,
        json={"email": "Boss@Late.eg"},
    )
    assert other.json() == {"email": "boss@late.eg"}
    assert (await client.get(f"/api/v1/invites/{second}")).status_code != 200
    newest = outbox.token("boss@late.eg")
    designed = next(item for item in reversed(outbox.sent) if item.to == "boss@late.eg")
    assert designed.html and newest in designed.html and "افتح الدعوة" in designed.html
    joined = await client.post(
        f"/api/v1/invites/{newest}/accept", json={"password": PASSWORD}
    )
    assert joined.status_code in (200, 204), joined.text
    # Nothing left waiting: an address is needed now.
    empty = await client.post(
        f"/api/v1/platform/companies/{company}/invite", headers=auth_headers, json={}
    )
    assert empty.status_code == 422


async def test_sign_up_request_email_is_designed_and_bidi_safe(
    app, client, auth_headers
):
    outbox = await _owner(app)
    app.state.settings.operator_public_url = "https://relay.example/operator"
    body = {
        "company_name": "اولاد على",
        "contact_name": "احمد على",
        "email": "owner@shop.eg",
        "phone": "01012345678",
        "branches": 3,
        "notes": "<b>عندنا</b> فرعين",
    }
    response = await client.post("/api/v1/signup-requests", json=body)
    assert response.status_code == 202, response.text
    sent = [item for item in outbox.sent if item.to == ADMIN_EMAIL]
    assert sent, outbox.sent
    email = sent[0]
    assert email.subject == "Relay: طلب اشتراك جديد · اولاد على"
    # Plain text: each name on a line of its own, never wrapped in brackets
    # next to Arabic (which a mail app reorders).
    assert "(" not in email.body and ")" not in email.body
    assert "\nالمحل: اولاد على\n" in email.body
    assert "\nالمسؤول: احمد على\n" in email.body
    # Designed HTML in the look of the other emails, values escaped.
    assert email.html is not None
    assert "طلب اشتراك جديد · New sign-up request" in email.html
    for value in ("اولاد على", "احمد على", "owner@shop.eg", "01012345678"):
        assert value in email.html
    assert "<b>عندنا</b>" not in email.html and "&lt;b&gt;" in email.html
    assert "https://relay.example/operator/#/platform?tab=requests" in email.html
    # The person who asked gets a receipt of their own, not the owner's notice.
    mine = [item for item in outbox.sent if item.to == "owner@shop.eg"]
    assert len(mine) == 1
    receipt = mine[0]
    assert receipt.subject == "Relay: وصلنا طلبك · We received your request"
    assert "اولاد على" in receipt.body and "(" not in receipt.body
    assert receipt.html is not None and "اولاد على" in receipt.html
    assert "#/platform" not in receipt.html and "#/platform" not in receipt.body


async def _invited_company(client: Any, headers: dict[str, str]) -> str:
    added = await client.post(
        "/api/v1/platform/companies",
        headers=headers,
        json={"name": "Sweet Corner", "owner_email": "mona@sweet.eg"},
    )
    assert added.status_code == 201, added.text
    return str(added.json()["id"])


async def _listed(client: Any, headers: dict[str, str], company: str) -> Any:
    listed = await client.get("/api/v1/platform/companies", headers=headers)
    return next(item for item in listed.json()["items"] if item["id"] == company)


async def test_the_owner_adds_and_removes_themselves(app, client, auth_headers):
    outbox = await _owner(app)
    company = await _invited_company(client, auth_headers)
    place = f"/api/v1/platform/companies/{company}/membership"
    assert (await _listed(client, auth_headers, company))["member"] is False

    # Twice does no harm.
    for _ in range(2):
        assert (await client.post(place, headers=auth_headers)).status_code == 204
    assert (await _listed(client, auth_headers, company))["member"] is True
    inside = {**auth_headers, "X-Relay-Tenant": company}
    me = (await client.get("/api/v1/auth/me", headers=inside)).json()
    assert me["company_id"] == company
    assert me["role"] == "ADMIN"

    # Nobody joined yet and the invite is waiting: back to how it was.
    assert (await client.delete(place, headers=auth_headers)).status_code == 204
    assert (await client.delete(place, headers=auth_headers)).status_code == 204
    assert (await _listed(client, auth_headers, company))["member"] is False
    refused = await client.get("/api/v1/auth/me", headers=inside)
    assert refused.status_code == 403

    # With the company's own admin in it, the owner comes and goes.
    token = outbox.token("mona@sweet.eg")
    accepted = await client.post(
        f"/api/v1/invites/{token}/accept", json={"password": PASSWORD}
    )
    assert accepted.status_code == 204, accepted.text
    assert (await client.post(place, headers=auth_headers)).status_code == 204
    assert (await client.delete(place, headers=auth_headers)).status_code == 204
    listed = await _listed(client, auth_headers, company)
    assert listed["member"] is False and listed["users"] == 1


async def test_leaving_never_leaves_nobody_in_charge(app, client, auth_headers):
    await _owner(app)
    company = await _invited_company(client, auth_headers)
    place = f"/api/v1/platform/companies/{company}/membership"
    assert (await client.post(place, headers=auth_headers)).status_code == 204

    # The default company is the only other one; it has no admin but the owner.
    home = f"/api/v1/platform/companies/{DEFAULT_TENANT_ID}/membership"
    alone = await client.delete(home, headers=auth_headers)
    assert alone.status_code == 409, alone.text

    # The owner's only company cannot be left.
    async with app.state.database.session() as session:
        await session.execute(
            delete(MembershipRow).where(MembershipRow.tenant_id == UUID(company))
        )
        await session.commit()
    only = await client.delete(home, headers=auth_headers)
    assert only.status_code == 409
    assert "only company" in only.text


async def test_only_the_owner_joins_and_not_a_suspended_company(
    app, client, auth_headers
):
    await _owner(app)
    company = await _invited_company(client, auth_headers)
    place = f"/api/v1/platform/companies/{company}/membership"
    paused = await client.patch(
        f"/api/v1/platform/companies/{company}",
        headers=auth_headers,
        json={"status": "SUSPENDED"},
    )
    assert paused.status_code == 200
    assert (await client.post(place, headers=auth_headers)).status_code == 409

    async with app.state.database.session() as session:
        await session.execute(
            update(UserRow)
            .where(UserRow.email == ADMIN_EMAIL)
            .values(platform_admin=False)
        )
        await session.commit()
    assert (await client.post(place, headers=auth_headers)).status_code == 403
    assert (await client.delete(place, headers=auth_headers)).status_code == 403
