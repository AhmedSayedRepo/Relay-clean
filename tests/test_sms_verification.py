"""Receipts from one phone verified against bank SMS from another phone."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from relay.domain.sms_verification import (
    MatchWindow,
    ReceiptFacts,
    SmsDirection,
    SmsFacts,
    VerificationStatus,
    decide,
    is_not_received,
    parse_bank_sms,
)
from tests.review_helpers import review_critical_fields
from tests.test_events import event, headers, provision
from tests.test_evidence_backend import run_receipt

CAIRO = ZoneInfo("Africa/Cairo")
WINDOW = MatchWindow()
RECEIPT_DEVICE, SMS_DEVICE, OTHER_DEVICE = uuid4(), uuid4(), uuid4()


CIB = (
    "Kindly note your account ********0000 was charged with IPN Outward with "
    "amount EGP {amount} on {day} at {time} with reference {ref} For more "
    "information, please contact 19666."
)
# CIB debit SMS wording from real samples (account, references anonymised)
# paired with their receipts: receipt amount, receipt wall-clock minute.
REAL_PAIRS = [
    (
        CIB.format(amount="650.00", day="25-10-2026", time="23:00", ref="1a2b3c4d"),
        "650.00",
        datetime(2026, 10, 25, 23, 0),
    ),
    (
        CIB.format(amount="1000.00", day="26-10-2026", time="19:11", ref="5e6f7a8b"),
        "1000.00",
        datetime(2026, 10, 26, 19, 11),
    ),
    (
        CIB.format(amount="650.00", day="27-10-2026", time="20:20", ref="12345678"),
        "650.00",
        datetime(2026, 10, 27, 20, 20),
    ),
]


def test_real_cib_debit_sms_are_read_with_their_stated_time():
    for body, amount, minute in REAL_PAIRS:
        parsed = parse_bank_sms(body)
        assert parsed is not None
        assert parsed.amount == Decimal(amount) and parsed.currency == "EGP"
        assert parsed.direction is SmsDirection.OUT
        assert parsed.stated_local == minute


def test_real_cib_credit_sms_is_read():
    parsed = parse_bank_sms(
        "Kindly note your account ********0000 was credited with IPN Inward with "
        "amount EGP 40000.00 on 25-10-2026 at 13:20 from SENDER NAME "
        "with reference 0a1b2c3d For more information, please contact 19666."
    )
    assert parsed is not None
    assert parsed.amount == Decimal("40000.00")
    assert parsed.direction is SmsDirection.IN
    assert parsed.stated_local == datetime(2026, 10, 25, 13, 20)


def test_parser_handles_arabic_and_stays_strict():
    credit = parse_bank_sms(
        "تم إضافة مبلغ ١٬٢٥٠٫٥٠ جنيه إلى حسابك عبر انستاباي "
        "بتاريخ ٢٥/١٠/٢٠٢٦ الساعة ١١:٠٠ م"
    )
    assert credit is not None
    assert (credit.amount, credit.direction) == (Decimal("1250.50"), SmsDirection.IN)
    assert credit.stated_local == datetime(2026, 10, 25, 23, 0)
    debit = parse_bank_sms("تم خصم مبلغ 650.00 جنيه من حسابك تحويل لحظي انستاباي")
    assert debit is not None and debit.direction is SmsDirection.OUT
    assert debit.stated_local is None
    assert parse_bank_sms(
        "You have received EGP 1,250.50 via InstaPay. Your balance is EGP 10,000.00"
    ) == parse_bank_sms("Received EGP 1250.50 via InstaPay")
    # Card purchases, cash withdrawals, non-InstaPay debits, unclear direction,
    # and several amounts are never read.
    assert parse_bank_sms("تم خصم مبلغ 500 جنيه عملية شراء") is None
    assert parse_bank_sms("Your account was debited EGP 500.00") is None
    assert parse_bank_sms("Payment of EGP 500.00 is due") is None
    assert parse_bank_sms("Received EGP 500 and EGP 700") is None
    assert parse_bank_sms("credited and charged EGP 5 via IPN") is None
    assert parse_bank_sms("") is None


# Wordings are samples, not real messages. None may count as money received.
NOT_RECEIVED = (
    "تم استلام الطلب لرد مبلغ من Online Shop بقيمة EGP 900.00 و سيتم اضافته "
    "لحساب البطاقة المنتهية بـ **0000 بمجرد استلام المبلغ من التاجر.",
    "Kindly note your account ****0000 was charged with IPN Outward with "
    "amount EGP 650.00 on 25-10-2026 at 15:40 with reference 1a2b",
    "Your account was debited EGP 500.00",
    "Your card ending 0000 was charged EGP 500.00 at Shop",
    "Your credit card was charged for EGP 120.00 at STORE on 25/10/2026",
    "EGP 500.00 has been transferred from your account",
    "You transferred EGP 500.00 to Someone via InstaPay",
    "You sent EGP 500.00 to Someone via InstaPay",
    "Transfer of EGP 500.00 from your account to X was successful",
    "You paid EGP 500.00 to Vodafone",
    "Purchase transaction EGP 500.00 at STORE",
    "ATM withdrawal EGP 500.00",
    "Cash withdrawn EGP 500.00",
    "Payment of EGP 500.00 received by merchant from your card",
    "Bill payment of EGP 500.00 from account 0000",
    "Your transfer of EGP 500.00 was received by the beneficiary",
    "EGP 500.00 was deducted from your account",
    "Your account was debited EGP 500.00, credited to Someone via IPN",
    "تم خصم مبلغ 500.00 جنيه من حسابك",
    "تم خصم 500.00 جنيه من بطاقتك لدى متجر",
    "تم تحويل مبلغ 500.00 جنيه من حسابك إلى فلان",
    "تم تحويل 500.00 جنيه الى فلان عبر انستاباي",
    "تم إرسال مبلغ 500.00 جنيه إلى فلان",
    "لقد قمت بتحويل 500.00 جنيه",
    "تم سحب مبلغ 500.00 جنيه من ماكينة",
    "تم سداد مبلغ 500.00 جنيه",
    "تم دفع مبلغ 500.00 جنيه لفاتورة",
    "عملية شراء بمبلغ 500.00 جنيه",
    "تم قيد تحويل صادر بمبلغ 500.00 جنيه",
    "تم إضافة رسوم 5.00 جنيه على حسابك",
    "تم خصم 500.00 جنيه وإضافة المبلغ لحساب المستفيد",
    "تم استلام طلب تحويل مبلغ 500.00 جنيه",
    "تم استلام طلبك لتحويل 500.00 جنيه",
    "تم استلام المستفيد مبلغ 500.00 جنيه",
    "تم إضافة مستفيد جديد حد 500.00 جنيه",
    "تم استلام دفعتك لبطاقة الائتمان بمبلغ 500.00 جنيه",
    "We received your payment of EGP 500.00 for your credit card",
    "We received your request to transfer EGP 500.00",
    "Your refund of EGP 500.00 has been requested",
    "A beneficiary was added with limit EGP 500.00",
    "تم رفض إضافة مبلغ 500.00 جنيه",
    "Incoming transfer of EGP 500.00 was rejected",
    "Incoming transfer of EGP 500.00 failed",
    "You have received a request for EGP 500.00",
    "A refund of EGP 500.00 is pending and will be posted to your card",
    "سوف يتم إضافة مبلغ 500.00 جنيه",
    "سيضاف مبلغ 500.00 جنيه الى حسابك",
    "طلب استرداد مبلغ 500.00 جنيه قيد التنفيذ",
)
RECEIVED = (
    "Kindly note your account ****0000 was credited with IPN Inward with "
    "amount EGP 400.00 on 25-10-2026 at 13:20 from SENDER NAME with "
    "reference 1a2b",
    "Your account was credited with EGP 500.00",
    "You have received EGP 500.00 via InstaPay",
    "EGP 500.00 deposited to your account",
    "Received EGP 500 from REQUEST TRADING",
    "EGP 500.00 has been added to your account",
    "Incoming transfer EGP 500.00 to account 0000",
    "Your account 0000 was credited with EGP 500.00. Available balance EGP 9,000.00",
    "Your account was credited with EGP 500.00 transfer request 1234",
    "تم إضافة مبلغ 500.00 جنيه إلى حسابك",
    "تم اضافة 500.00 جم لحسابكم",
    "تم إيداع مبلغ 500.00 جنيه في حسابك",
    "تم استلام مبلغ 500.00 جنيه تحويل لحظي",
    "تم استلام تحويل لحظي بمبلغ 500.00 جنيه من فلان",
    "تحويل وارد بمبلغ 500.00 جنيه",
    "تم إضافة تحويل لحظي لحسابكم رقم 0000 بمبلغ 500.00 جم من فلان رقم مرجعي 123",
    "لقد استلمت ٥٠٠٫٠٠ جنيه من فلان",
    "تم إضافة 500.00 جنيه الرصيد 9000.00 جنيه",
    "تم إضافة مبلغ 500.00 جنيه رقم الطلب 55 رد",
    "Your account was credited with EGP 500.00. If you did not expect your "
    "payment call 19666",
)
# Money in, in words the parser does not read: still shown on the page.
UNREAD = (
    "Cash deposit EGP 500.00 at ATM",
    "EGP 500.00 transferred to your account",
    "استلمت 500.00 جنيه من ارسال للتجارة",
    "تم تحويل مبلغ 500.00 جنيه إلى حسابك",
    "تم إضافة مبلغ 500.00 جنيه بعد خصم الرسوم",
    "A new notice of EGP 500.00",
)


@pytest.mark.parametrize("body", NOT_RECEIVED)
def test_money_out_or_not_arrived_is_never_money_received(body):
    parsed = parse_bank_sms(body)
    assert parsed is None or parsed.direction == SmsDirection.OUT
    assert is_not_received(body)


@pytest.mark.parametrize("body", RECEIVED)
def test_money_received_is_read_and_shown(body):
    parsed = parse_bank_sms(body)
    assert parsed is not None and parsed.direction == SmsDirection.IN
    assert not is_not_received(body)


@pytest.mark.parametrize("body", UNREAD)
def test_an_unread_wording_is_still_shown(body):
    assert parse_bank_sms(body) is None
    assert not is_not_received(body)


# How banks word an incoming transfer, and what can follow it. Safety notes and
# sender names use the words of outgoing messages; the money still came in.
CREDITS = (
    "تم إضافة تحويل لحظي بمبلغ 500.00 جم لحسابكم رقم 0000 من فلان",
    "تم إضافة تحويل لحظي لحسابكم رقم 0000 بمبلغ 500.00 جم من فلان",
    "تم استلام تحويل لحظي بمبلغ 500.00 جنيه من فلان لحساب رقم 0000",
    "تم اضافة حوالة لحظية بمبلغ 500.00 جم من حساب فلان",
    "تم إضافة المبلغ 500.00 جنيه عن طريق انستاباي",
    "تم إضافة قيمة تحويل 500.00 جنيه من انستاباي",
    "تم اضافه مبلغ 500.00 جم تحويل لحظي وارد",
    "تم استلام مبلغ 500.00 جنيه من فلان عبر انستاباي",
    "تم استلام حوالة بقيمة EGP 500.00 من فلان",
    "تم إيداع تحويل بمبلغ 500.00 جنيه في حسابك",
    "عزيزي العميل تم إضافة 500.00 جنيه الى حسابك من خلال شبكة المدفوعات اللحظية",
    "تحويل لحظي وارد بمبلغ 500.00 جم من فلان",
    "إضافة تحويل لحظي 500.00 جم حساب 0000 من فلان",
    "إيداع 500.00 جم حساب 0000 انستاباي",
    "لقد استلمت 500.00 جنيه من فلان عبر انستاباي",
    "استلمت تحويل بقيمة 500.00 جنيه من فلان",
    "تم استلام تحويل من حساب فلان بمبلغ 500.00 جنيه",
    "تم تنفيذ إضافة 500.00 جم لحسابكم تحويل لحظي",
    "IPN transfer received with amount of EGP 500.00 on 0000 at 10:42 AM",
    "IPN transfer received with amount of EGP 500.00 from AHMED on 0000",
    "Your account 0000 has been credited by EGP 500.00 IPN transfer from AHMED",
    "Your a/c 0000 is credited with EGP 500.00",
    "An amount of EGP 500.00 was credited to account 0000 via InstaPay",
    "You received EGP 500.00 from AHMED",
    "You have received an InstaPay transfer of EGP 500.00",
)
ENDINGS = (
    "",
    " الرصيد المتاح 9000.00 جم",
    " رقم مرجعي 123456",
    " للاستفسار 19666",
    " اذا لم تكن قمت بهذه العملية اتصل 19666",
    " إذا لم تطلب هذه العملية اتصل بنا",
    " لا ترسل بيانات بطاقتك لأحد",
    " لن يطلب البنك الرقم السري من حسابك",
    " If you did not request this transfer call 19666",
    " Report if your transfer is wrong",
    " Do not share details from your account",
    " from CASH REQUEST CO",
    " من شركة سداد للتجارة",
    " من محل ابو صادر",
    " بتاريخ 25/10/2026 10:15 ص",
    " في 25-10 10:15",
)


@pytest.mark.parametrize("body", CREDITS)
def test_no_ending_hides_an_incoming_transfer(body):
    for ending in ENDINGS:
        text = body + ending
        assert not is_not_received(text), text
        parsed = parse_bank_sms(text)
        # A word for money sent in the ending may leave it unread, never as OUT.
        assert parsed is None or parsed.direction == SmsDirection.IN, text
        if not ending:
            assert parsed is not None and parsed.amount == Decimal("500.00")


# InstaPay's own notifications: made-up examples of money out and money in.
NOTICES_OUT = (
    "You sent 750.00 EGP to Ahmed",
    "You have sent EGP 750.00 to sample@example.com",
    "You have successfully sent 750.00 EGP to Ahmed",
    "You have successfully transferred 750.00 EGP to Ahmed",
    "Your transfer of 750.00 EGP to Ahmed was successful",
    "Transfer of 750.00 EGP to Ahmed is successful",
    "Transfer successful: 750.00 EGP to Ahmed",
    "Your transaction of 750.00 EGP to Ahmed was successful",
    "750.00 EGP has been debited from your account",
    "750.00 EGP transferred from your account to Ahmed",
    "Money sent: 750.00 EGP to sample@example.com",
    "Payment of 750.00 EGP to Vodafone completed",
    "Ahmed received 750.00 EGP from you",
    "Ahmed has received your transfer of 750.00 EGP",
    "تم إرسال 750.00 جنيه إلى أحمد",
    "تم تحويل 750.00 جنيه إلى أحمد",
    "تم تحويل 750.00 جنيه من حسابك إلى أحمد",
    "تم تحويل مبلغ 750 جنيه بنجاح إلى أحمد",
    "لقد قمت بتحويل 750.00 جنيه إلى أحمد",
    "لقد أرسلت 750.00 جنيه إلى أحمد",
    "تحويلك بمبلغ 750.00 جنيه إلى أحمد تم بنجاح",
    "تمت عملية التحويل بنجاح 750.00 جنيه إلى أحمد",
    "تم خصم 750.00 جنيه من حسابك",
    "استلم أحمد 750.00 جنيه منك",
    "حولت 750 جنيه لأحمد",
    "تم إرسال 500 جنيه إلى أحمد. شكرا لك",
)
NOTICES_IN = (
    "You have received 820.00 EGP from wqzrk@instapay",
    "You have received EGP 820.00 from Ahmed",
    "Ahmed sent you 300.00 EGP",
    "Ahmed transferred 300.00 EGP to you",
    "300.00 EGP has been transferred to your account from Ahmed",
    "Ahmed → you: EGP 1,250.50",
    "Ahmed → you: 1,250.50",
    "تم تحويل 500 جنيه إلى حسابك من أحمد",
    "تم تحويل 500 جنيه لك من أحمد",
    "تم تحويل 500 جنيه إليك من أحمد",
    "لقد استلمت 500 جنيه من أحمد",
    "لقد استلمت تحويل بمبلغ 500 جنيه من أحمد",
    "تم استلام 500 جنيه من أحمد",
    "أحمد حول لك 500 جنيه",
    "أرسل لك أحمد 500 جنيه",
    "وصلك تحويل 500 جنيه من أحمد",
    "تم إضافة 500 جنيه إلى حسابك",
    "Ahmed 500 EGP",
    "Ahmed sent 300.00 EGP to you",
    "Transfer of 500.00 EGP from Ahmed to Corner Shop",
    "Your transaction of 500.00 EGP from Ahmed was successful",
    "تم تحويل 500 جنيه من أحمد إلى محمد",
    "Ahmed 500 جنيه. إذا لم تكن قمت بهذه العملية اتصل بنا",
    "You have received a payment of EGP 500",
    "You have received a payment of 500.00 EGP from Ahmed",
)


@pytest.mark.parametrize("body", NOTICES_OUT)
def test_an_instapay_notice_of_money_sent_is_not_money_received(body):
    parsed = parse_bank_sms(body, "InstaPay")
    assert parsed is not None and parsed.direction == SmsDirection.OUT
    assert is_not_received(body, "InstaPay")


@pytest.mark.parametrize("body", NOTICES_IN)
def test_an_instapay_notice_of_money_received_is_kept(body):
    parsed = parse_bank_sms(body, "InstaPay")
    assert parsed is not None and parsed.direction == SmsDirection.IN
    assert not is_not_received(body, "InstaPay")


def test_a_payment_received_wording_counts_only_from_instapay():
    body = "You have received a payment of EGP 500"
    assert parse_bank_sms(body, "CIB") is None
    assert is_not_received(body, "CIB")
    asked = "You have received a payment request of EGP 500"
    assert parse_bank_sms(asked, "InstaPay") is None
    assert is_not_received(asked, "InstaPay")


def test_real_pairs_verify_and_direction_must_match():
    for body, amount, minute in REAL_PAIRS:
        parsed = parse_bank_sms(body)
        assert parsed is not None
        # The SMS arrived a minute later; the stated time is what is compared.
        sms = SmsFacts(
            uuid4(),
            SMS_DEVICE,
            parsed.amount,
            parsed.currency,
            minute.replace(tzinfo=CAIRO) + timedelta(minutes=1),
            parsed.direction,
            parsed.stated_local,
        )
        sent = _receipt(minute, amount, direction=SmsDirection.OUT)
        assert _decide([sent], [sms])[0].status is VerificationStatus.VERIFIED
        received = _receipt(minute, amount, direction=SmsDirection.IN)
        assert _decide([received], [sms])[0].status is VerificationStatus.WAITING
        # A stated time two minutes off is not the same transfer.
        later = _receipt(minute + timedelta(minutes=2), amount, SmsDirection.OUT)
        assert _decide([later], [sms])[0].sms is None


def _receipt(
    minute: datetime,
    amount="500.00",
    direction=SmsDirection.IN,
    created=None,
    devices=None,
):
    return ReceiptFacts(
        uuid4(),
        Decimal(amount),
        "EGP",
        minute,
        created or datetime.now(UTC),
        frozenset(devices or {SMS_DEVICE}),
        direction,
    )


def _sms(at: datetime, amount="500.00", device=SMS_DEVICE):
    return SmsFacts(uuid4(), device, Decimal(amount), "EGP", at)


def _decide(receipts, messages, **kwargs):
    return decide(
        receipts,
        messages,
        zone=CAIRO,
        window=WINDOW,
        now=kwargs.pop("now", datetime.now(UTC)),
        **kwargs,
    )


def test_amount_and_time_window_decide_one_to_one():
    minute = datetime(2026, 9, 5, 14, 35)  # Cairo summer time, UTC+3
    utc = datetime(2026, 9, 5, 11, 35, tzinfo=UTC)
    receipt = _receipt(minute)
    real = _sms(utc + timedelta(seconds=50))
    [verified] = _decide([receipt], [real, _sms(utc, amount="499.00")])
    assert verified.status is VerificationStatus.VERIFIED and verified.sms == real

    late = _sms(utc + timedelta(minutes=12))
    [waiting] = _decide([receipt], [late])
    assert waiting.status is VerificationStatus.WAITING
    old = _receipt(minute, created=datetime.now(UTC) - timedelta(hours=25))
    assert _decide([old], [late])[0].status is VerificationStatus.UNMATCHED

    # One real SMS cannot vouch for two receipts with the same amount and minute.
    twins = [_receipt(minute), _receipt(minute)]
    decisions = _decide(twins, [real])
    assert {item.status for item in decisions} == {VerificationStatus.AMBIGUOUS}

    # An SMS already used elsewhere, or from an unlinked phone, is ignored.
    assert _decide([receipt], [real], taken=frozenset({real.event_id}))[0].sms is None
    stranger = _sms(utc, device=OTHER_DEVICE)
    assert _decide([receipt], [stranger])[0].status is VerificationStatus.WAITING


def _local_minute():
    local = datetime.now(CAIRO).replace(second=0, microsecond=0) - timedelta(hours=1)
    return local, local.strftime("%Y-%m-%d"), local.strftime("%H:%M")


async def _send_sms(client, bundle, body, occurred):
    item = event(bundle["installation_id"], body=body)
    item["occurred_at"] = occurred.astimezone(UTC).isoformat().replace("+00:00", "Z")
    response = await client.post(
        "/api/v1/device/events/batch", headers=headers(bundle), json={"events": [item]}
    )
    assert response.json()["results"][0]["status"] == "accepted", response.text


async def test_cross_device_verification_flow(client, auth_headers, app):
    candidate, _ = await run_receipt(client, auth_headers, app, "sms-verify-receipt")
    receipt_device = candidate["device_id"]
    sms_device, bundle = await provision(client, auth_headers, "sms-verify-phone")
    url = f"/api/v1/receipts/{candidate['id']}/sms-verification"

    assert (await client.get(url, headers=auth_headers)).json()["status"] == (
        "NOT_SET_UP"
    )
    sources = f"/api/v1/devices/{receipt_device}/sms-sources"
    own = await client.put(
        sources, headers=auth_headers, json={"sms_device_ids": [receipt_device]}
    )
    assert own.status_code == 409
    missing = await client.put(
        sources, headers=auth_headers, json={"sms_device_ids": [str(uuid4())]}
    )
    assert missing.status_code == 404
    linked = await client.put(
        sources, headers=auth_headers, json={"sms_device_ids": [sms_device["id"]]}
    )
    assert linked.status_code == 200
    saved = (await client.get(sources, headers=auth_headers)).json()
    assert saved["sms_device_ids"] == [sms_device["id"]]
    assert saved["direction"] == "IN"
    assert (await client.get(url, headers=auth_headers)).json()["status"] == (
        "NOT_READY"
    )

    local, day, minute = _local_minute()
    await review_critical_fields(
        client,
        auth_headers,
        candidate,
        {"amount": "1250.50", "currency": "EGP", "date": day, "time": minute},
    )
    assert (await client.get(url, headers=auth_headers)).json()["status"] == (
        "NOT_CHECKED"
    )
    run = await client.post("/api/v1/verification/sms/run", headers=auth_headers)
    assert run.json() == {"verified": 0, "ambiguous": 0, "waiting": 1, "unmatched": 0}

    body = "notice: You have received EGP 1,250.50 via InstaPay"
    await _send_sms(client, bundle, body, local + timedelta(minutes=1))
    await _send_sms(client, bundle, body, local + timedelta(minutes=40))
    run = await client.post("/api/v1/verification/sms/run", headers=auth_headers)
    assert run.json()["verified"] == 1
    detail = (await client.get(url, headers=auth_headers)).json()
    assert detail["status"] == "VERIFIED" and detail["method"] == "AUTO"
    assert detail["sms"]["amount"] == "1250.50" and detail["options"] == []
    listing = await client.get("/api/v1/transactions", headers=auth_headers)
    rows = [row for row in listing.json()["items"] if row["id"] == candidate["id"]]
    assert rows and rows[0]["sms_verification"] == "VERIFIED"

    cleared = (await client.delete(url, headers=auth_headers)).json()
    assert cleared["status"] == "NOT_CHECKED"
    options = cleared["options"]
    assert [option["in_window"] for option in options] == [True, False]
    # A viewer sees the receipt's state, not the day's free bank SMS.
    viewer = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": "viewer@example.com",
            "role": "VIEWER",
            "password": "A-viewer-long-password!5",
        },
    )
    assert viewer.status_code == 201, viewer.text
    token = app.state.tokens.issue(UUID(viewer.json()["id"])).access_token
    seen = await client.get(url, headers={"Authorization": f"Bearer {token}"})
    assert seen.status_code == 200 and seen.json()["options"] == []
    bogus = await client.put(
        url, headers=auth_headers, json={"sms_event_id": str(uuid4())}
    )
    assert bogus.status_code == 409
    chosen = await client.put(
        url, headers=auth_headers, json={"sms_event_id": options[1]["event_id"]}
    )
    assert chosen.status_code == 200
    assert chosen.json()["method"] == "MANUAL"
    assert chosen.json()["sms"]["event_id"] == options[1]["event_id"]
    # An operator decision survives later automatic runs.
    await client.post("/api/v1/verification/sms/run", headers=auth_headers)
    kept = (await client.get(url, headers=auth_headers)).json()
    assert kept["method"] == "MANUAL" and kept["status"] == "VERIFIED"

    unknown = await client.get(
        f"/api/v1/receipts/{uuid4()}/sms-verification", headers=auth_headers
    )
    assert unknown.status_code == 404


async def test_a_phone_with_no_sms_link_is_never_its_own_witness():
    """With no SMS phone linked, any company SMS phone may vouch for a
    receipt, but never the receipt's own phone."""
    from datetime import UTC, datetime
    from types import SimpleNamespace
    from uuid import uuid4
    from zoneinfo import ZoneInfo

    from relay.application.sms_verification import SmsVerificationService

    own, other = uuid4(), uuid4()
    asked = []

    class Repo:
        async def sms_sources(self, device_id):
            return []

        async def sms_devices(self):
            return [own, other]

        async def held_events(self, except_candidate=None):
            return set()

        async def sms_events(self, sources, start, end):
            asked.append(set(sources))
            return []

    service = SmsVerificationService(
        SimpleNamespace(sms_verification=Repo()),
        zone=ZoneInfo("Africa/Cairo"),
        window=WINDOW,
        lookback_days=3,
    )
    when = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    await service.free_amounts(own, uuid4(), when)
    await service.match_by_day(own, uuid4(), "100.00", "EGP", when)
    assert asked == [{other}, {other}]
