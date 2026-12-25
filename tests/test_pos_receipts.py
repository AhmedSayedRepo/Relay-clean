"""Slips of a card machine (POS): paid at the till, no bank SMS follows, so
they never wait in Review."""

from datetime import UTC, datetime
from uuid import UUID

from relay.infrastructure import text_recheck
from relay.infrastructure.cli import (
    helper_reopen,
    hide_non_receipts,
    rescue_hidden,
    review_unreadable,
    unhide_receipt_like,
)
from relay.infrastructure.operations_repository import _status_reason
from relay.infrastructure.ppocr_reader import VERSION as PPOCR
from relay.infrastructure.processing_models import ReceiptCandidateRow
from tests.test_auto_confirm import _link_sms, _now
from tests.test_evidence_backend import run_receipt
from tests.test_retry_before_hide import _row
from tests.test_sms_verification import _send_sms

# A Meeza QR sale on a QNB machine, 22 Dec, as each reader read it (the
# payer's name and the numbers are changed).
PADDLE = (
    "QNB\nSHOP NAME\nCAIRO\nTERMINAL ID: 00111111\nMERCHANT ID: 000000011111111\n"
    "SERIAL NUMBER: 5C111111\nSYSTEM REFERENCE: 111111111 QR MID:\n"
    "PAYER: Some Payer\nTO REFUND USE: 111111111\nNET. REFERENCE: a11111aa11aa\n"
    "MEEZA DIGITAL SALE\nAPPROVED ONLINE\nعملية مقبولة\nAMOUNT 39,650.00 EGP\n"
    "DATE: Z2-12-26 TIME 13:39:50\nI AUTHURIZE TU DEBIT THE ABOVE FROM\n"
    "MY ACCOUNT,\nALL SALES ARE FIMAL\n< MERCHANT CoPY >"
)
TESSERACT = (
    "[KKMINAL ID 00111111 , -\nS EKIAL NUMBER 5111111 :\n"
    "At tees MEEZA DIGITAL SALE\nBee yc: -- ile, APPROVED ONLINE\n"
    "Dg ee a AMOUNT 39,650.00 EGP :\nnY ACCOUNT,\nr ALL SALES AKE PINAL\n"
    "“a a > MEKCHANT COPY >"
)
CARD = (
    "TERMINAL ID: 00111111\nMERCHANT ID: 000000011111111\nVISA\nSALE\n"
    "AMOUNT 500.00 EGP\nCUSTOMER COPY"
)


def test_a_card_machine_slip_is_recognised() -> None:
    assert text_recheck.pos_slip(PADDLE)
    assert text_recheck.pos_slip(TESSERACT)
    assert text_recheck.pos_slip(CARD)


def test_a_transfer_is_never_taken_for_a_card_machine_slip() -> None:
    # InstaPay, whatever else is printed around it.
    assert not text_recheck.pos_slip("تم التحويل بنجاح\n560 EGP\na.b@instapay")
    assert not text_recheck.pos_slip(PADDLE + "\nPOWERED BY IPN")
    # One such word alone proves nothing.
    assert not text_recheck.pos_slip("Transfer to merchant ID 1234\n500.00 EGP")
    assert not text_recheck.pos_slip("Meeza card ****3308\nTransfer amount 500 EGP")
    assert not text_recheck.pos_slip("")


async def _read(app, candidate, text="", paddle=None, **resolution) -> None:
    async with app.state.database.session() as session:
        row = await session.get(ReceiptCandidateRow, UUID(candidate["id"]))
        found = {"amount": True, "label": True}
        machine = dict(row.machine_result) | {
            text_recheck.VERSION: {"receipt": False, "found": found, "text": text}
        }
        if paddle is not None:
            machine[PPOCR] = {"text": paddle}
        row.machine_result = machine
        row.resolution_result = dict(row.resolution_result or {}) | resolution
        await session.commit()


async def test_a_card_machine_slip_leaves_review_with_its_reason(
    client, auth_headers, app
):
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-hide")
    await _read(app, candidate, TESSERACT)
    await hide_non_receipts(app.state.database)
    row = await _row(app, candidate)
    assert row.hidden_reason == "pos_receipt"
    assert _status_reason(row, None) == "hidden_pos_receipt"


async def test_paddleocr_alone_recognises_the_slip(client, auth_headers, app):
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-paddle")
    await _read(app, candidate, "nothing readable", PADDLE)
    await hide_non_receipts(app.state.database)
    assert (await _row(app, candidate)).hidden_reason == "pos_receipt"


async def test_a_slip_waiting_to_be_read_again_is_hidden_at_once(
    client, auth_headers, app
):
    # No bank SMS will ever come: reading it again for one is wasted.
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-retry")
    pending = {"state": "pending", "for": "no_sms", "amounts": ["840.00"]}
    await _read(app, candidate, TESSERACT, retry_read=pending)
    await hide_non_receipts(app.state.database)
    assert (await _row(app, candidate)).hidden_reason == "pos_receipt"


async def test_no_later_step_brings_the_slip_back(client, auth_headers, app):
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-stays")
    bundle = await _link_sms(client, auth_headers, [candidate], "pos-stays-sms")
    body = "notice: You have received EGP 840.00 via InstaPay"
    await _send_sms(client, bundle, body, _now())
    await _read(app, candidate, TESSERACT, PADDLE)
    database = app.state.database
    await hide_non_receipts(database)
    await unhide_receipt_like(database)
    await helper_reopen(database)
    await review_unreadable(database)
    await rescue_hidden(database, app.state.settings)
    assert (await _row(app, candidate)).hidden_reason == "pos_receipt"


async def test_a_slip_a_person_brought_back_stays_in_review(client, auth_headers, app):
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-kept")
    kept = {"user": "someone", "at": datetime.now(UTC).isoformat()}
    await _read(app, candidate, TESSERACT, kept_by=kept)
    await hide_non_receipts(app.state.database)
    assert (await _row(app, candidate)).hidden_reason is None


async def test_a_slip_a_person_decided_on_is_left_alone(client, auth_headers, app):
    candidate, _ = await run_receipt(client, auth_headers, app, "pos-person")
    await _read(app, candidate, TESSERACT)
    async with app.state.database.session() as session:
        row = await session.get(ReceiptCandidateRow, UUID(candidate["id"]))
        row.reviewed_result = {"note": "x"}
        await session.commit()
    await hide_non_receipts(app.state.database)
    assert (await _row(app, candidate)).hidden_reason is None
