"""The link with Mashaweer, the delivery app of the company's shop.

A customer who pays the courier by InstaPay or a wallet pays the shop
directly. The courier photographs the transfer, and here Relay takes the
photo, puts it through the same reading and bank SMS matching as any receipt
of the company, and tells Mashaweer what the bank SMS says. Only a matched
incoming SMS confirms; a photo alone never does.

The link is made from Mashaweer: its app opens Relay (or shows a QR code) with
a ticket that works once, and on the admin's yes Relay trades it for the key
(``pairing_info``, ``claim_pairing``). A code made by an older Mashaweer can
still be pasted in Settings. Either way the key is stored encrypted, per
company, and never sent to the browser.

A company can hold a second link, to Mashaweer's own admin: couriers and shops
pay Mashaweer's fees by transfer, and the same is done for those. A fee is the
same small amount from many people, so only a bank SMS near the time its photo
was sent confirms it (``fee_windows``). Relay
does all the asking (the ``mashaweer-sync`` command, every few seconds): Mashaweer
cannot reach Relay and holds no key of it.
"""

import asyncio
import hashlib
import json
import re
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    PrimaryKeyConstraint,
    String,
    Uuid,
    delete,
    false,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from relay.domain.binary_objects import MAX_IMAGE_BYTES
from relay.domain.processing import ReviewStatus
from relay.domain.sms_verification import SmsDirection, VerificationStatus
from relay.infrastructure.agent_models import InstallationRow
from relay.infrastructure.bank_accounts import sms_phones_for
from relay.infrastructure.binary_models import BinaryObjectRow
from relay.infrastructure.config import Settings
from relay.infrastructure.database import Base, Database
from relay.infrastructure.datetime_utils import aware
from relay.infrastructure.email_settings import (
    decrypt,
    encrypt,
    get_setting,
    put_setting,
)
from relay.infrastructure.models import DeviceRow
from relay.infrastructure.processing_models import ReceiptCandidateRow
from relay.infrastructure.repositories import SqlUnitOfWork
from relay.infrastructure.sms_verification_models import SmsVerificationRow
from relay.infrastructure.tenancy import TenantScoped, for_each_company

SETTING = "mashaweer_link"
STATUS = "mashaweer_status"
FEE_SETTING = "mashaweer_fee_link"
FEE_STATUS = "mashaweer_fee_status"
# When a bank SMS may back a fee's photo, around the time it was sent.
FEE_SMS_BEFORE = timedelta(minutes=30)
FEE_SMS_AFTER = timedelta(minutes=15)
# A bank SMS usually comes within a minute; after this the shop is told that
# none came, so it can look for itself. A later one still confirms.
NO_SMS_AFTER = timedelta(minutes=30)
FOLLOW_FOR = timedelta(hours=48)
KEEP_FOR = timedelta(days=30)
TIMEOUT_SECONDS = 20
EVERY_SECONDS = 10
# What Mashaweer keeps for good: nothing more to say about the transfer.
FINAL = ("confirmed", "refused", "mismatch", "duplicate")

# The code goes to a server request, so only a Supabase project's own address
# is taken: never a port, a path, a login or another host.
_CODE = re.compile(
    r"(https://[a-z0-9]{20}\.supabase\.co)\|([A-Za-z0-9._-]{1,500})\|([0-9a-f]{64})"
)
# A key or a ticket.
_SECRET = re.compile(r"[0-9a-f]{64}")


class BadCode(ValueError):
    """The text is not a link code from Mashaweer."""


class KeyRefused(Exception):
    """Mashaweer does not know the key: the shop made a new one or unlinked."""


class NotInPlan(Exception):
    """The shop's subscription in Mashaweer is without Relay today. The key is kept
    there, and works again once the subscription is renewed with Relay."""


class NotThere(Exception):
    """The order or its photo is gone from Mashaweer."""


class TicketExpired(Exception):
    """The ticket was used, or its ten minutes passed."""


class MashaweerTransferRow(TenantScoped, Base):
    """A transfer's photo taken from Mashaweer, and what it was last told."""

    __tablename__ = "mashaweer_transfers"
    __table_args__ = (PrimaryKeyConstraint("tenant_id", "order_id"),)

    order_id: Mapped[UUID] = mapped_column(Uuid)
    # Exactly as Mashaweer wrote it: it names which photo of the order.
    sent_at: Mapped[str] = mapped_column(String(40), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # The last state told, or the one Mashaweer kept instead.
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Taken over the fees link; ``order_id`` is then the fee transfer's own id.
    fee: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )


@dataclass(frozen=True, slots=True)
class Link:
    url: str
    public_key: str
    secret: str
    device_id: UUID


@dataclass(frozen=True, slots=True)
class Transfer:
    order_id: UUID
    sent_at: str


@dataclass(frozen=True, slots=True)
class Pairing:
    """Whose ticket it is: Mashaweer's admin, or one of its shops."""

    admin: bool
    shop_name: str | None


def parse_code(code: str) -> tuple[str, str, str]:
    """(address, public key, the shop's key) of a code made in Mashaweer."""
    match = _CODE.fullmatch(code.strip())
    if match is None:
        raise BadCode("Not a Mashaweer code.")
    return match.group(1), match.group(2), match.group(3)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _send(request: urllib.request.Request, most: int) -> bytes:
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            data: bytes = response.read(most + 1)
    except urllib.error.HTTPError as error:
        text = error.read(4000).decode("utf-8", "replace")
        if "not_a_relay" in text:
            raise KeyRefused from None
        if "relay_not_in_plan" in text:
            raise NotInPlan from None
        if "pairing_expired" in text:
            raise TicketExpired from None
        if error.code == 404 or "order_not_found" in text:
            raise NotThere from None
        raise
    if len(data) > most:
        raise ValueError("Mashaweer's answer is too large.")
    return data


def _rpc(url: str, public_key: str, name: str, body: dict[str, Any]) -> Any:
    request = urllib.request.Request(  # noqa: S310 - https only, see _CODE
        f"{url}/rest/v1/rpc/{name}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "apikey": public_key},
        method="POST",
    )
    return json.loads(_send(request, 100_000).decode("utf-8"))


def pairing_info(url: str, public_key: str, ticket: str) -> Pairing:
    """Whose ticket it is. Asking does not use it up. Blocks."""
    rows = _rpc(url, public_key, "relay_pairing_info", {"p_token": ticket})
    if not rows:
        raise TicketExpired
    name = rows[0].get("shop_name")
    return Pairing(bool(rows[0]["admin"]), None if name is None else str(name)[:120])


def claim_pairing(url: str, public_key: str, ticket: str) -> str:
    """Use the ticket up for a new key, which ends the one before. Blocks."""
    key = _rpc(url, public_key, "relay_claim_pairing", {"p_token": ticket})
    if not isinstance(key, str) or _SECRET.fullmatch(key) is None:
        raise ValueError("Mashaweer did not give a key.")
    return key


class Client:
    """Mashaweer's three calls. They block: use asyncio.to_thread."""

    def __init__(self, link: Link) -> None:
        self.link = link

    def _call(self, name: str, body: dict[str, Any]) -> Any:
        return _rpc(
            self.link.url,
            self.link.public_key,
            name,
            {"p_key": self.link.secret} | body,
        )

    def check(self) -> None:
        """Ask about an order that cannot exist: a good key is told so."""
        try:
            self.answer(UUID(int=0), "2000-01-01T00:00:00Z", "checking", None)
        except NotThere:
            return

    def transfers(self) -> list[Transfer]:
        return [
            Transfer(UUID(item["id"]), str(item["sent_at"]))
            for item in self._call("relay_transfers", {})
        ]

    def photo(self, order_id: UUID) -> bytes:
        request = urllib.request.Request(  # noqa: S310 - https only, see _CODE
            f"{self.link.url}/functions/v1/relay-transfer?id={order_id}",
            headers={
                "apikey": self.link.public_key,
                "x-relay-key": self.link.secret,
            },
        )
        return _send(request, MAX_IMAGE_BYTES)

    def answer(
        self, order_id: UUID, sent_at: str, state: str, amount: Decimal | None
    ) -> str:
        """Tell the state; Mashaweer says which one it keeps."""
        return str(
            self._call(
                "relay_transfer_result",
                {
                    "p_id": str(order_id),
                    "p_sent_at": sent_at,
                    "p_state": state,
                    "p_amount": None if amount is None else str(amount),
                },
            )
        )


async def receipt_phones(session: AsyncSession) -> list[tuple[UUID, str]]:
    """Phones the photos can join, the best first: the receipts phones, then
    the bank SMS phones, one of which is enough for a shop with one phone."""
    rows = await session.execute(
        select(DeviceRow.id, DeviceRow.name)
        .join(InstallationRow, InstallationRow.device_id == DeviceRow.id)
        .where(InstallationRow.revoked_at.is_(None), DeviceRow.status == "ACTIVE")
        .order_by(DeviceRow.created_at, DeviceRow.id)
    )
    receipts, banks = [], []
    for device_id, name in rows.all():
        phones = await sms_phones_for(session, device_id, own=True)
        if device_id in phones:
            banks.append((device_id, name))
        elif phones:
            receipts.append((device_id, name))
    return receipts + banks


def _keys(fees: bool) -> tuple[str, str]:
    """Where a link and what is known about it are kept."""
    return (FEE_SETTING, FEE_STATUS) if fees else (SETTING, STATUS)


async def load_link(
    session: AsyncSession, settings: Settings, fees: bool = False
) -> Link | None:
    row = await get_setting(session, _keys(fees)[0])
    text = decrypt(settings, row.value) if row is not None else None
    if text is None:
        return None
    value = json.loads(text)
    return Link(
        value["url"], value["public_key"], value["secret"], UUID(value["device_id"])
    )


async def save_link(
    session: AsyncSession,
    settings: Settings,
    link: Link,
    actor_id: UUID,
    fees: bool = False,
) -> None:
    other = await load_link(session, settings, not fees)
    setting, status = _keys(fees)
    text = json.dumps(
        {
            "url": link.url,
            "public_key": link.public_key,
            "secret": link.secret,
            "device_id": str(link.device_id),
        }
    )
    await put_setting(session, setting, encrypt(settings, text), actor_id)
    await put_setting(session, status, "{}", actor_id)
    await _let_own_sms(session, {link.device_id} | _device(other))


def _device(link: Link | None) -> set[UUID]:
    return set() if link is None else {link.device_id}


async def _let_own_sms(session: AsyncSession, device_ids: set[UUID]) -> None:
    """Only a phone that photos join is checked against its own SMS."""
    await session.execute(
        update(DeviceRow)
        .where(DeviceRow.own_sms.is_(True))
        .values(own_sms=False)
        .execution_options(synchronize_session=False)
    )
    if device_ids:
        await session.execute(
            update(DeviceRow)
            .where(DeviceRow.id.in_(device_ids))
            .values(own_sms=True)
            .execution_options(synchronize_session=False)
        )


async def remove_link(
    session: AsyncSession, settings: Settings, fees: bool = False
) -> None:
    other = await load_link(session, settings, not fees)
    for key in _keys(fees):
        row = await get_setting(session, key)
        if row is not None:
            await session.delete(row)
    await _let_own_sms(session, _device(other))


async def link_status(
    session: AsyncSession, fees: bool = False
) -> dict[str, str | None]:
    """When Mashaweer last answered, and what stops it: "key", "plan" (the
    shop's subscription there), "device" (the phone was removed) or "network"."""
    row = await get_setting(session, _keys(fees)[1])
    value = json.loads(row.value) if row is not None else {}
    return {"last_ok_at": value.get("last_ok_at"), "problem": value.get("problem")}


async def fee_windows(session: AsyncSession) -> dict[UUID, tuple[datetime, datetime]]:
    """For each receipt that is a fee's photo: when a bank SMS may back it."""
    rows = await session.execute(
        select(
            ReceiptCandidateRow.id,
            MashaweerTransferRow.sent_at,
            MashaweerTransferRow.created_at,
        )
        .join(BinaryObjectRow, BinaryObjectRow.id == ReceiptCandidateRow.object_id)
        .join(
            MashaweerTransferRow,
            MashaweerTransferRow.content_hash == BinaryObjectRow.content_hash,
        )
        .where(MashaweerTransferRow.fee.is_(True))
    )
    sent: dict[UUID, datetime] = {}
    for candidate_id, sent_at, taken_at in rows.all():
        try:
            moment = aware(datetime.fromisoformat(sent_at))
        except ValueError:
            moment = aware(taken_at)
        # The same photo sent twice: the first time is when it was paid.
        sent[candidate_id] = min(moment, sent.get(candidate_id, moment))
    return {
        candidate_id: (moment - FEE_SMS_BEFORE, moment + FEE_SMS_AFTER)
        for candidate_id, moment in sent.items()
    }


async def photo_candidates(session: AsyncSession) -> set[UUID]:
    """The receipts that are photos from Mashaweer."""
    rows = await session.scalars(
        select(ReceiptCandidateRow.id)
        .join(BinaryObjectRow, BinaryObjectRow.id == ReceiptCandidateRow.object_id)
        .join(
            MashaweerTransferRow,
            MashaweerTransferRow.content_hash == BinaryObjectRow.content_hash,
        )
    )
    return set(rows)


async def _note(database: Database, problem: str | None, fees: bool) -> None:
    async with database.session() as session:
        setting, key = _keys(fees)
        if await get_setting(session, setting) is None:
            return  # unlinked meanwhile
        status = await link_status(session, fees)
        if problem is None:
            status["last_ok_at"] = datetime.now(UTC).isoformat()
        status["problem"] = problem
        await put_setting(session, key, json.dumps(status))
        await session.commit()


async def _tell(
    database: Database,
    client: Client,
    order_id: UUID,
    sent_at: str,
    state: str,
    amount: Decimal | None = None,
    final: bool = False,
) -> None:
    try:
        kept = await asyncio.to_thread(client.answer, order_id, sent_at, state, amount)
    except NotThere:
        kept = "refused"  # the order was erased: nothing left to follow
    async with database.session() as session:
        row = await _row(session, order_id)
        if row is not None and row.sent_at == sent_at:
            row.state = "refused" if final else kept[:16]
            await session.commit()


async def _row(session: AsyncSession, order_id: UUID) -> MashaweerTransferRow | None:
    row: MashaweerTransferRow | None = await session.scalar(
        select(MashaweerTransferRow).where(MashaweerTransferRow.order_id == order_id)
    )
    return row


async def _take(
    database: Database,
    settings: Settings,
    client: Client,
    device_id: UUID,
    transfer: Transfer,
    fees: bool,
) -> None:
    """Bring one photo into the company's receipts, and say it is being
    checked, or that Relay had it already for something else."""
    from relay.infrastructure.cli import import_images

    try:
        photo = await asyncio.to_thread(client.photo, transfer.order_id)
    except NotThere:
        return
    content_hash = hashlib.sha256(photo).hexdigest()
    async with database.session() as session:
        row = await _row(session, transfer.order_id)
        # Ours already: the answer was lost, or the same photo came again.
        known = row is not None and row.content_hash == content_hash
        if row is not None and known:
            state = "duplicate" if row.state == "duplicate" else "checking"
        else:
            had = await session.scalar(
                select(BinaryObjectRow.id).where(
                    BinaryObjectRow.content_hash == content_hash
                )
            )
            other = await session.scalar(
                select(MashaweerTransferRow.order_id).where(
                    MashaweerTransferRow.content_hash == content_hash,
                    MashaweerTransferRow.order_id != transfer.order_id,
                )
            )
            state = "checking" if had is None and other is None else "duplicate"
        if row is None:
            row = MashaweerTransferRow(order_id=transfer.order_id)
            session.add(row)
        if not known or row.sent_at != transfer.sent_at:
            row.created_at = datetime.now(UTC)
        row.sent_at = transfer.sent_at
        row.content_hash = content_hash
        row.state = state
        row.fee = fees
        # Written before the import: a run that stops between the two still
        # knows the photo as this order's.
        await session.commit()
    if state == "checking":
        async with database.session() as session:
            counts = await import_images(
                SqlUnitOfWork(session),
                settings,
                device_id,
                [("mashaweer", photo)],
            )
        if counts["rejected"]:
            # Not a picture Relay reads: the shop looks for itself.
            await _tell(
                database,
                client,
                transfer.order_id,
                transfer.sent_at,
                "no_sms",
                final=True,
            )
            return
    await _tell(database, client, transfer.order_id, transfer.sent_at, state)


async def _finding(
    session: AsyncSession, content_hash: str, since: datetime, now: datetime
) -> tuple[str, Decimal | None]:
    """What the bank SMS say about a photo so far, and the SMS's amount."""
    found = (
        await session.execute(
            select(
                ReceiptCandidateRow.review_status,
                ReceiptCandidateRow.resolution_result,
                ReceiptCandidateRow.duplicate_of_candidate_id,
                SmsVerificationRow.status,
                SmsVerificationRow.sms_direction,
                SmsVerificationRow.sms_amount,
            )
            .join(BinaryObjectRow, BinaryObjectRow.id == ReceiptCandidateRow.object_id)
            .outerjoin(
                SmsVerificationRow,
                SmsVerificationRow.candidate_id == ReceiptCandidateRow.id,
            )
            .where(BinaryObjectRow.content_hash == content_hash)
        )
    ).all()
    for review, resolution, copy_of, status, direction, amount in found:
        rejected = review == ReviewStatus.REJECTED.value
        if (
            status == VerificationStatus.VERIFIED.value
            and direction == SmsDirection.IN.value
            and not rejected
        ):
            return "confirmed", amount
        reason = (resolution or {}).get("rejected_reason")
        if copy_of is not None or (rejected and reason == "copy"):
            return "duplicate", None
    return ("no_sms" if now - since >= NO_SMS_AFTER else "checking"), None


async def follow(
    database: Database,
    settings: Settings,
    passes: int = 5,
    wait: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """A minute's work for every company, so a photo is here in seconds. Ends
    at once when none is linked."""
    for turn in range(passes):
        if turn:
            await wait(EVERY_SECONDS)
        linked = await for_each_company(database, lambda: sync(database, settings))
        if not any(linked):
            return


async def sync(database: Database, settings: Settings) -> bool:
    """One pass for the current company, over each of its links. False when it
    has none."""
    linked = False
    for fees in (False, True):
        if await _sync_link(database, settings, fees):
            linked = True
    return linked


async def _sync_link(database: Database, settings: Settings, fees: bool) -> bool:
    """Take a link's new photos, then tell what became known about the ones
    taken before. False when there is no such link."""
    async with database.session() as session:
        link = await load_link(session, settings, fees)
        if link is None:
            return False
        phones = {device_id for device_id, _ in await receipt_phones(session)}
    if link.device_id not in phones:
        await _note(database, "device", fees)
        return True
    client = Client(link)
    try:
        for transfer in await asyncio.to_thread(client.transfers):
            await _take(database, settings, client, link.device_id, transfer, fees)
        now = datetime.now(UTC)
        async with database.session() as session:
            await session.execute(
                delete(MashaweerTransferRow).where(
                    MashaweerTransferRow.created_at < now - KEEP_FOR
                )
            )
            await session.commit()
            rows = (
                await session.scalars(
                    select(MashaweerTransferRow).where(
                        MashaweerTransferRow.created_at >= now - FOLLOW_FOR,
                        MashaweerTransferRow.fee.is_(fees),
                    )
                )
            ).all()
            news = [
                (row.order_id, row.sent_at, state, amount)
                for row in rows
                if row.state not in FINAL
                for state, amount in [
                    await _finding(
                        session, row.content_hash, aware(row.created_at), now
                    )
                ]
                if state != row.state
            ]
        for order_id, sent_at, state, amount in news:
            await _tell(database, client, order_id, sent_at, state, amount)
    except KeyRefused:
        await _note(database, "key", fees)
    except NotInPlan:
        await _note(database, "plan", fees)
    except OSError:
        await _note(database, "network", fees)
    else:
        await _note(database, None, fees)
    return True
