"""Photos of customers' transfers, sent by Mashaweer's couriers: read and
matched like any receipt, and answered with what the bank SMS says."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select, update

from relay.application.processing import ProcessingService
from relay.application.receipts import InstaPayReceiptParser
from relay.domain.permissions import allowed
from relay.domain.users import Role
from relay.infrastructure import mashaweer
from relay.infrastructure.bank_accounts import sms_phones_by_device, sms_phones_for
from relay.infrastructure.cli import auto_confirm, model_suggest
from relay.infrastructure.email_settings import get_setting
from relay.infrastructure.image_processing import PillowImagePreprocessor
from relay.infrastructure.mashaweer import (
    BadCode,
    KeyRefused,
    MashaweerTransferRow,
    NotInPlan,
    Transfer,
    parse_code,
    sync,
)
from relay.infrastructure.models import UserRow
from relay.infrastructure.platform import join, new_company
from relay.infrastructure.repositories import SqlUnitOfWork
from relay.infrastructure.tenancy import (
    DEFAULT_TENANT_ID,
    MembershipRow,
    bind_company,
    for_each_company,
)
from tests.conftest import ADMIN_EMAIL
from tests.test_auto_confirm import FakeReader, _now, _text
from tests.test_binary_objects import provision as provision_photos
from tests.test_events import provision
from tests.test_evidence_backend import EvidenceFixture
from tests.test_processing import FIXTURES, FakeOcr
from tests.test_sms_verification import _send_sms

URL = "/api/v1/settings/mashaweer"
KEY = "ab" * 32
HOST = "https://abcdefghijklmnopqrst.supabase.co"
CODE = f"{HOST}|sb_publishable_test|{KEY}"
FEES_URL = "/api/v1/settings/mashaweer-fees"
FEES_KEY = "cd" * 32
FEES_CODE = f"{HOST}|sb_publishable_test|{FEES_KEY}"
SENT = "2026-12-23T10:00:00.123456+00:00"
SMS = "notice: You have received EGP 410.00 via InstaPay"


class FakeMashaweer:
    """Mashaweer's side: what waits, the photos, and the answers it got."""

    def __init__(self) -> None:
        self.waiting: list[Transfer] = []
        self.photos: dict[UUID, bytes] = {}
        self.answers: list[tuple[UUID, str, str, str | None]] = []
        self.says: str | None = None  # the state it keeps instead
        self.refuses = False
        self.unpaid = False
        self.admin: FakeMashaweer | None = None  # the fees link's side

    def __call__(self, link: mashaweer.Link) -> "FakeMashaweer":
        assert link.url == HOST
        if link.secret == FEES_KEY:
            assert self.admin is not None
            return self.admin
        assert link.secret == KEY
        return self

    def check(self) -> None:
        if self.refuses:
            raise KeyRefused
        if self.unpaid:
            raise NotInPlan

    def transfers(self) -> list[Transfer]:
        self.check()
        given, self.waiting = self.waiting, []
        return given

    def photo(self, order_id: UUID) -> bytes:
        return self.photos[order_id]

    def answer(self, order_id: UUID, sent_at: str, state: str, amount) -> str:
        found = None if amount is None else f"{amount:.2f}"
        self.answers.append((order_id, sent_at, state, found))
        return self.says or state

    def send(self, name: str = "clean_instapay.png", order_id=None, sent_at=SENT):
        order_id = order_id or uuid4()
        self.waiting.append(Transfer(order_id, sent_at))
        self.photos[order_id] = (FIXTURES / name).read_bytes()
        return order_id


@pytest.fixture
def shop(monkeypatch) -> FakeMashaweer:
    fake = FakeMashaweer()
    fake.admin = FakeMashaweer()
    monkeypatch.setattr(mashaweer, "Client", fake)
    return fake


async def _phones(client, auth_headers):
    """The phone receipts come from, and the one that gets the bank's SMS."""
    receipts, _ = await provision_photos(client, auth_headers, "receipts-phone")
    bank, bundle = await provision(client, auth_headers, "bank-phone")
    linked = await client.put(
        f"/api/v1/devices/{receipts['id']}/sms-sources",
        headers=auth_headers,
        json={"sms_device_ids": [bank["id"]]},
    )
    assert linked.status_code == 200
    return receipts, bank, bundle


async def _linked(client, auth_headers):
    receipts, _, bundle = await _phones(client, auth_headers)
    saved = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert saved.status_code == 200, saved.text
    return receipts, bundle


async def _sync(app):
    await for_each_company(
        app.state.database, lambda: sync(app.state.database, app.state.settings)
    )


async def _read(app, amount="410.00"):
    """What the reader container does every minute."""
    app.state.settings.receipt_evidence_enabled = True
    async with app.state.database.session() as session:
        await ProcessingService(
            SqlUnitOfWork(session),
            app.state.object_storage,
            PillowImagePreprocessor(),
            FakeOcr(),
            InstaPayReceiptParser(),
            evidence_extractor=EvidenceFixture(None, "fixture"),
        ).process_pending()
    await model_suggest(
        app.state.database,
        app.state.object_storage,
        FakeReader({"amount": amount, "currency": "EGP"}),
        10,
    )
    await _text(app)
    await auto_confirm(app.state.database, app.state.object_storage, app.state.settings)


@pytest.mark.parametrize(
    "code",
    [
        "",
        "hello",
        f"http://abcdefghijklmnopqrst.supabase.co|k|{KEY}",
        f"https://example.com|k|{KEY}",
        f"https://abcdefghijklmnopqrst.supabase.co.example.com|k|{KEY}",
        f"https://user@abcdefghijklmnopqrst.supabase.co|k|{KEY}",
        f"{HOST}:8443|k|{KEY}",
        f"{HOST}/path|k|{KEY}",
        f"{HOST}|k|short",
        f"{HOST}|a b|{KEY}",
        f"{HOST}|k\n|{KEY}",
    ],
)
def test_only_a_code_from_mashaweer_is_taken(code):
    with pytest.raises(BadCode):
        parse_code(code)


def test_the_code_survives_being_pasted_from_a_message():
    assert parse_code(f"  {CODE}\n") == (HOST, "sb_publishable_test", KEY)


async def test_an_admin_links_and_unlinks(client, auth_headers, app, shop):
    none = {"linked": False, "device_id": None, "last_ok_at": None, "problem": None}
    start = await client.get(URL, headers=auth_headers)
    assert start.json() == none | {"devices": []}
    # Without a phone that gets the bank's SMS, nothing can be matched.
    early = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert early.status_code == 409

    receipts, bank, _ = await _phones(client, auth_headers)
    bad = await client.put(URL, headers=auth_headers, json={"code": "nope"})
    assert bad.status_code == 422
    shop.refuses = True
    refused = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert refused.status_code == 409
    assert (await client.get(URL, headers=auth_headers)).json()["linked"] is False
    shop.refuses = False

    saved = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert saved.json() == none | {
        "linked": True,
        "device_id": receipts["id"],
        "devices": [
            {"id": receipts["id"], "name": receipts["name"]},
            {"id": bank["id"], "name": bank["name"]},
        ],
    }
    assert KEY not in saved.text
    async with app.state.database.session() as session:
        row = await get_setting(session, mashaweer.SETTING)
        assert row is not None and KEY not in row.value

    gone = await client.delete(URL, headers=auth_headers)
    assert gone.json()["linked"] is False
    shop.send()
    await _sync(app)
    assert shop.answers == [] and len(shop.waiting) == 1


async def test_only_an_admin_sees_or_changes_the_link(client, assert_error):
    assert_error(await client.get(URL), 401)
    assert_error(await client.put(URL, json={"code": CODE}), 401)
    assert_error(await client.delete(URL), 401)
    trusted = {"action.email_settings": True, "page.email_settings": True}
    for method in ("PUT", "DELETE"):
        assert allowed(Role.ADMIN, method, URL, None)
        assert not allowed(Role.REVIEWER, method, URL, trusted)


async def test_a_bank_sms_confirms_the_order(client, auth_headers, app, shop):
    receipts, bundle = await _linked(client, auth_headers)
    order = shop.send()
    await _sync(app)
    assert shop.answers == [(order, SENT, "checking", None)]
    await _read(app)
    await _sync(app)
    assert len(shop.answers) == 1  # no SMS yet, and nothing new to say

    await _send_sms(client, bundle, SMS, _now())
    await _read(app)
    await _sync(app)
    assert shop.answers[1:] == [(order, SENT, "confirmed", "410.00")]
    await _sync(app)
    assert len(shop.answers) == 2
    listed = (await client.get("/api/v1/receipts", headers=auth_headers)).json()
    assert [item["device_id"] for item in listed["items"]] == [receipts["id"]]
    assert (await client.get(URL, headers=auth_headers)).json()["last_ok_at"]


async def test_the_bank_phone_alone_is_enough(client, auth_headers, app, shop):
    bank, bundle = await provision(client, auth_headers, "only-phone")
    account = await client.post(
        "/api/v1/bank-accounts",
        headers=auth_headers,
        json={"name": "CIB", "all_branches": True, "device_ids": [bank["id"]]},
    )
    assert account.status_code == 201, account.text
    saved = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert saved.status_code == 200, saved.text
    assert saved.json()["device_id"] == bank["id"]
    order = shop.send()
    await _sync(app)
    await _send_sms(client, bundle, SMS, _now())
    await _read(app)
    await _sync(app)
    assert shop.answers == [
        (order, SENT, "checking", None),
        (order, SENT, "confirmed", "410.00"),
    ]
    async with app.state.database.session() as session:
        assert await sms_phones_for(session, UUID(bank["id"])) == [UUID(bank["id"])]
    # Unlinked, a phone never vouches for its own receipts, as before.
    await client.delete(URL, headers=auth_headers)
    async with app.state.database.session() as session:
        assert await sms_phones_for(session, UUID(bank["id"])) == []
        assert await sms_phones_by_device(session) == {}


async def test_linking_another_phone_lets_the_first_go(client, auth_headers, app, shop):
    receipts, bank, _ = await _phones(client, auth_headers)
    for device in (bank, receipts):
        saved = await client.put(
            URL, headers=auth_headers, json={"code": CODE, "device_id": device["id"]}
        )
        assert saved.json()["device_id"] == device["id"]
    async with app.state.database.session() as session:
        assert await sms_phones_for(session, UUID(bank["id"])) == []


async def test_photos_are_asked_for_every_few_seconds(client, auth_headers, app, shop):
    waits: list[float] = []

    async def wait(seconds: float) -> None:
        waits.append(seconds)
        shop.send(f"{['clean_instapay', 'malformed_reference'][len(waits) - 1]}.png")

    async def follow() -> None:
        await mashaweer.follow(
            app.state.database, app.state.settings, passes=3, wait=wait
        )

    await follow()
    assert waits == []  # no company is linked: nothing to wait for
    await _linked(client, auth_headers)
    await follow()
    assert waits == [mashaweer.EVERY_SECONDS] * 2
    assert [answer[2] for answer in shop.answers] == ["checking"] * 2


async def test_no_sms_is_said_once_and_a_late_one_still_confirms(
    client, auth_headers, app, shop
):
    _, bundle = await _linked(client, auth_headers)
    order = shop.send()
    await _sync(app)
    await _read(app)
    async with app.state.database.session() as session:
        await session.execute(
            update(MashaweerTransferRow).values(
                created_at=datetime.now(UTC) - timedelta(minutes=31)
            )
        )
        await session.commit()
    await _sync(app)
    await _sync(app)
    assert shop.answers[1:] == [(order, SENT, "no_sms", None)]
    await _send_sms(client, bundle, SMS, _now())
    await _read(app)
    await _sync(app)
    assert shop.answers[2:] == [(order, SENT, "confirmed", "410.00")]


async def test_one_photo_cannot_pay_for_two_orders(client, auth_headers, app, shop):
    _, bundle = await _linked(client, auth_headers)
    await _send_sms(client, bundle, SMS, _now())
    first = shop.send()
    await _sync(app)
    second = shop.send()
    await _sync(app)
    assert shop.answers[1:] == [(second, SENT, "duplicate", None)]
    # Asked again about both, each keeps its answer.
    shop.send(order_id=first)
    shop.send(order_id=second)
    await _sync(app)
    assert [answer[2] for answer in shop.answers[2:]] == ["checking", "duplicate"]
    await _read(app)
    await _sync(app)
    assert shop.answers[4:] == [(first, SENT, "confirmed", "410.00")]


async def test_the_same_order_asked_about_again_is_not_a_copy(
    client, auth_headers, app, shop
):
    await _linked(client, auth_headers)
    order = shop.send()
    await _sync(app)
    # The answer was lost, or the courier sent the same photo once more.
    shop.send(order_id=order)
    await _sync(app)
    shop.send(order_id=order, sent_at="2026-12-23T10:05:00+00:00")
    await _sync(app)
    assert [answer[2] for answer in shop.answers] == ["checking"] * 3
    async with app.state.database.session() as session:
        times = (await session.scalars(select(MashaweerTransferRow.sent_at))).all()
    assert times == ["2026-12-23T10:05:00+00:00"]


async def test_the_shop_already_answered(client, auth_headers, app, shop):
    _, bundle = await _linked(client, auth_headers)
    await _send_sms(client, bundle, SMS, _now())
    shop.send()
    shop.says = "refused"
    await _sync(app)
    await _read(app)
    await _sync(app)
    assert [answer[2] for answer in shop.answers] == ["checking"]


async def test_a_file_that_is_no_photo_is_left_to_the_shop(
    client, auth_headers, app, shop
):
    await _linked(client, auth_headers)
    order = shop.send()
    shop.photos[order] = b"not an image"
    await _sync(app)
    await _sync(app)
    assert shop.answers == [(order, SENT, "no_sms", None)]


async def test_a_key_that_stopped_working_is_shown(client, auth_headers, app, shop):
    await _linked(client, auth_headers)
    shop.refuses = True
    await _sync(app)
    seen = (await client.get(URL, headers=auth_headers)).json()
    assert seen["linked"] is True and seen["problem"] == "key"
    shop.refuses = False
    await _sync(app)
    assert (await client.get(URL, headers=auth_headers)).json()["problem"] is None


async def test_a_subscription_without_relay_is_shown(client, auth_headers, app, shop):
    await _phones(client, auth_headers)
    shop.unpaid = True
    refused = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert refused.status_code == 402
    assert (await client.get(URL, headers=auth_headers)).json()["linked"] is False
    shop.unpaid = False
    saved = await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert saved.status_code == 200, saved.text
    shop.unpaid = True
    await _sync(app)
    seen = (await client.get(URL, headers=auth_headers)).json()
    assert seen["linked"] is True and seen["problem"] == "plan"
    shop.unpaid = False
    await _sync(app)
    assert (await client.get(URL, headers=auth_headers)).json()["problem"] is None


async def test_the_fees_link_is_a_second_one(client, auth_headers, app, shop):
    receipts, bank, _ = await _phones(client, auth_headers)
    await client.put(URL, headers=auth_headers, json={"code": CODE})
    assert (await client.get(FEES_URL, headers=auth_headers)).json()["linked"] is False
    saved = await client.put(
        FEES_URL,
        headers=auth_headers,
        json={"code": FEES_CODE, "device_id": bank["id"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["device_id"] == bank["id"]
    assert FEES_KEY not in saved.text
    # Each link asks its own side, and both phones are checked against their SMS.
    fee = shop.admin.send("malformed_reference.png")
    order = shop.send()
    await _sync(app)
    assert shop.answers == [(order, SENT, "checking", None)]
    assert shop.admin.answers == [(fee, SENT, "checking", None)]
    async with app.state.database.session() as session:
        assert UUID(bank["id"]) in await sms_phones_for(session, UUID(bank["id"]))
    # Unlinking one leaves the other.
    gone = await client.delete(FEES_URL, headers=auth_headers)
    assert gone.json()["linked"] is False
    shown = (await client.get(URL, headers=auth_headers)).json()
    assert shown["linked"] is True and shown["device_id"] == receipts["id"]
    async with app.state.database.session() as session:
        assert UUID(bank["id"]) not in await sms_phones_for(session, UUID(bank["id"]))


async def test_a_fee_takes_only_an_sms_near_the_time_it_was_sent(
    client, auth_headers, app, shop
):
    """Many couriers pay the same fee the same day: a photo cannot claim the
    SMS of a payment made hours before or after it."""
    _, _, bundle = await _phones(client, auth_headers)
    saved = await client.put(FEES_URL, headers=auth_headers, json={"code": FEES_CODE})
    assert saved.status_code == 200, saved.text
    late = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    fee = shop.admin.send(sent_at=late)
    await _sync(app)
    await _send_sms(client, bundle, SMS, _now())
    await _read(app)
    await _sync(app)
    assert shop.admin.answers == [(fee, late, "checking", None)]
    # The same SMS is free for the fee it was paid for.
    now = datetime.now(UTC).isoformat()
    mine = shop.admin.send("malformed_reference.png", sent_at=now)
    await _sync(app)
    await _read(app)
    await _sync(app)
    assert shop.admin.answers[2:] == [(mine, now, "confirmed", "410.00")]
    assert shop.answers == []


PAIR_URL = "/api/v1/settings/mashaweer-pair"
one_ticket = "ef" * 32


class FakePairing:
    """Mashaweer's two calls for a link made with a ticket."""

    def __init__(self) -> None:
        self.admin = False
        self.name: str | None = "Test shop"
        self.key = KEY
        self.spent: list[str] = []

    def info(self, url: str, public_key: str, ticket: str) -> mashaweer.Pairing:
        assert (url, public_key) == (HOST, "sb_publishable_test")
        if ticket in self.spent:
            raise mashaweer.TicketExpired
        return mashaweer.Pairing(self.admin, self.name)

    def claim(self, url: str, public_key: str, ticket: str) -> str:
        self.info(url, public_key, ticket)
        self.spent.append(ticket)
        return self.key


@pytest.fixture
def pairing(monkeypatch, app) -> FakePairing:
    fake = FakePairing()
    monkeypatch.setattr(mashaweer, "pairing_info", fake.info)
    monkeypatch.setattr(mashaweer, "claim_pairing", fake.claim)
    app.state.settings.mashaweer_urls = [HOST]
    return fake


def _ask(url: str = HOST) -> dict[str, str]:
    return {"url": url, "public_key": "sb_publishable_test", "ticket": one_ticket}


async def test_a_ticket_links_the_shop_once(
    client, auth_headers, app, shop, pairing, assert_error
):
    info = f"{PAIR_URL}/info"
    assert_error(await client.post(info, json=_ask()), 401)
    seen = await client.post(info, headers=auth_headers, json=_ask())
    assert seen.json() == {
        "admin": False,
        "shop_name": "Test shop",
        "company_id": str(DEFAULT_TENANT_ID),
        "company_name": seen.json()["company_name"],
        "company_name_ar": seen.json()["company_name_ar"],
        "has_shop": False,
        "linked": False,
        "device_id": None,
        "devices": [],
        "companies": seen.json()["companies"],
    }
    # No bank phone yet: refused, and the ticket is not used up.
    early = await client.post(PAIR_URL, headers=auth_headers, json=_ask())
    assert early.status_code == 409 and pairing.spent == []

    receipts, _, _ = await _phones(client, auth_headers)
    done = await client.post(PAIR_URL, headers=auth_headers, json=_ask())
    assert done.status_code == 200, done.text
    assert done.json()["linked"] is True
    assert done.json()["device_id"] == receipts["id"]
    assert KEY not in done.text
    async with app.state.database.session() as session:
        link = await mashaweer.load_link(session, app.state.settings)
        assert link is not None and (link.url, link.secret) == (HOST, KEY)
        assert await mashaweer.load_link(session, app.state.settings, True) is None

    again = await client.post(PAIR_URL, headers=auth_headers, json=_ask())
    assert again.status_code == 410


async def test_a_link_from_somewhere_else_is_not_followed(
    client, auth_headers, shop, pairing
):
    other = _ask("https://zzzzzzzzzzzzzzzzzzzz.supabase.co")
    for url in (f"{PAIR_URL}/info", PAIR_URL):
        refused = await client.post(url, headers=auth_headers, json=other)
        assert refused.status_code == 422
    assert pairing.spent == []


async def test_a_companys_admin_links_the_fees(
    client, auth_headers, app, shop, pairing, assert_error
):
    pairing.admin, pairing.name, pairing.key = True, None, FEES_KEY
    await _phones(client, auth_headers)
    assert not allowed(Role.REVIEWER, "POST", PAIR_URL, None)
    assert_error(await client.post(PAIR_URL, json=_ask()), 401)

    done = await client.post(PAIR_URL, headers=auth_headers, json=_ask())
    assert done.status_code == 200, done.text
    assert [item["id"] for item in done.json()["companies"]] == [str(DEFAULT_TENANT_ID)]
    async with app.state.database.session() as session:
        link = await mashaweer.load_link(session, app.state.settings, True)
        assert link is not None and link.secret == FEES_KEY
        assert await mashaweer.load_link(session, app.state.settings) is None


async def test_only_the_platform_owner_links_a_company_they_are_not_in(
    client, auth_headers, app, shop, pairing
):
    pairing.admin, pairing.name, pairing.key = True, None, FEES_KEY
    info = f"{PAIR_URL}/info"
    async with app.state.database.session() as session:
        other = await new_company(session, "Delivery fees", None)
        await session.commit()
        chosen = str(other.id)
    wanted = _ask() | {"company_id": chosen}

    for url in (info, PAIR_URL):
        refused = await client.post(url, headers=auth_headers, json=wanted)
        assert refused.status_code == 403
    assert pairing.spent == []

    async with app.state.database.session() as session:
        await session.execute(
            update(UserRow)
            .where(UserRow.email == ADMIN_EMAIL)
            .values(platform_admin=True)
        )
        await session.commit()
    seen = await client.post(info, headers=auth_headers, json=wanted)
    assert seen.status_code == 200, seen.text
    assert seen.json()["company_id"] == chosen
    assert chosen in [item["id"] for item in seen.json()["companies"]]
    # A bank phone of that company's own, added while a member of it.
    async with app.state.database.session() as session:
        user = await session.scalar(select(UserRow).where(UserRow.email == ADMIN_EMAIL))
        await join(session, user.id, UUID(chosen))
        await session.commit()
    theirs = auth_headers | {"X-Relay-Tenant": chosen}
    receipts, _, _ = await _phones(client, theirs)
    async with app.state.database.session() as session:
        await session.execute(
            delete(MembershipRow).where(MembershipRow.tenant_id == UUID(chosen))
        )
        await session.commit()

    done = await client.post(PAIR_URL, headers=auth_headers, json=wanted)
    assert done.status_code == 200, done.text
    assert done.json()["device_id"] == receipts["id"]
    async with app.state.database.session() as session:
        assert await mashaweer.load_link(session, app.state.settings, True) is None
        await bind_company(session, UUID(chosen))
        link = await mashaweer.load_link(session, app.state.settings, True)
        assert link is not None and link.secret == FEES_KEY


async def test_the_link_goes_to_the_company_the_page_names(
    client, auth_headers, app, shop, pairing
):
    """A person of two companies says which one the request is for."""
    info = f"{PAIR_URL}/info"
    async with app.state.database.session() as session:
        user = await session.scalar(select(UserRow).where(UserRow.email == ADMIN_EMAIL))
        company = await new_company(session, "Delivery fees", None)
        await join(session, user.id, company.id)
        await session.commit()
        chosen = str(company.id)
    seen = await client.post(
        info, headers=auth_headers, json=_ask() | {"company_id": chosen}
    )
    assert seen.status_code == 200, seen.text
    assert seen.json()["company_id"] == chosen
    assert seen.json()["company_name"] == "Delivery fees"
    assert len(seen.json()["companies"]) == 2


def test_a_used_ticket_is_told_apart(monkeypatch):
    def answer(request, most):
        assert request.full_url == f"{HOST}/rest/v1/rpc/relay_claim_pairing"
        return json.dumps(KEY).encode()

    monkeypatch.setattr(mashaweer, "_send", answer)
    assert mashaweer.claim_pairing(HOST, "sb_publishable_test", one_ticket) == KEY
    monkeypatch.setattr(mashaweer, "_send", lambda request, most: b"[]")
    with pytest.raises(mashaweer.TicketExpired):
        mashaweer.pairing_info(HOST, "sb_publishable_test", one_ticket)
    with pytest.raises(ValueError):
        mashaweer.claim_pairing(HOST, "sb_publishable_test", one_ticket)
