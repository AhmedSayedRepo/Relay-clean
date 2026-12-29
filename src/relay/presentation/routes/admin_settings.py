"""Admin-only email settings: sender name, Gmail address and app password."""

import asyncio
import smtplib
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    SecretStr,
    TypeAdapter,
    field_validator,
)
from sqlalchemy import select

from relay.application.account_recovery_ports import OutgoingEmail
from relay.application.errors import Conflict, Forbidden
from relay.infrastructure import mashaweer
from relay.infrastructure.config import Settings
from relay.infrastructure.email_settings import (
    load_row,
    mail_config,
    recipient,
    save,
    save_recipient,
    save_shift_close,
    shift_close,
)
from relay.infrastructure.mailer import SmtpMailer
from relay.infrastructure.models import UserRow
from relay.infrastructure.platform import is_platform_owner
from relay.infrastructure.repositories import SqlUnitOfWork
from relay.infrastructure.tenancy import (
    TenantRow,
    bind_company,
    current_tenant,
    set_request_branch,
    set_request_tenant,
    tenants_of,
)
from relay.presentation.dependencies import (
    AuthenticatedUser,
    current_user,
    unit_of_work,
)
from relay.presentation.schemas import InputModel, LogoUpload

router = APIRouter(
    prefix="/settings", tags=["Settings"], dependencies=[Depends(current_user)]
)
Uow = Annotated[SqlUnitOfWork, Depends(unit_of_work)]


class EmailSettingsResponse(BaseModel):
    sender_name: str
    sender_email: str
    report_email: str | None
    password_set: bool
    # portal: these settings; server: SMTP from the server's .env; none: off.
    source: str


MAX_REPORT_EMAILS = 8
_EMAIL = TypeAdapter(EmailStr)


def report_addresses(value: str | None) -> str | None:
    """Check each comma-separated address; store them as "a@x.com, b@y.com"."""
    parts = [part.strip().lower() for part in (value or "").split(",")]
    addresses = list(dict.fromkeys(part for part in parts if part))
    if len(addresses) > MAX_REPORT_EMAILS:
        raise ValueError(f"At most {MAX_REPORT_EMAILS} report emails.")
    for address in addresses:
        _EMAIL.validate_python(address)
    return ", ".join(addresses) or None


class EmailSettingsRequest(InputModel):
    # Printable text only: it goes into the email's From header.
    sender_name: str = Field(
        min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f<>\"]+$"
    )
    sender_email: EmailStr = Field(max_length=254)
    # Empty keeps the saved app password.
    app_password: SecretStr | None = Field(default=None, max_length=200)
    # One or more addresses, comma separated: "a@x.com, b@y.com".
    report_email: str | None = Field(default=None, max_length=254)

    @field_validator("report_email")
    @classmethod
    def _addresses(cls, value: str | None) -> str | None:
        return report_addresses(value)


class TestEmailResponse(BaseModel):
    sent_to: str


async def _view(request: Request, uow: SqlUnitOfWork) -> EmailSettingsResponse:
    settings = cast(Settings, request.app.state.settings)
    row = await load_row(uow.session)
    config = await mail_config(uow.session, settings)
    source = "none"
    if config is not None:
        source = "server"
        if row is not None and config.sender_email == row.sender_email:
            source = "portal"
    return EmailSettingsResponse(
        sender_name=row.sender_name if row else "Relay",
        sender_email=row.sender_email if row else (settings.smtp_from or ""),
        # The server's report address belongs to the main company only, as
        # in mail_config: another company does not see it.
        report_email=(row.report_email if row else None)
        or (config.report_email if config else None),
        password_set=bool(row and row.password_encrypted),
        source=source,
    )


@router.get("/email", response_model=EmailSettingsResponse)
async def get_email_settings(request: Request, uow: Uow) -> EmailSettingsResponse:
    return await _view(request, uow)


@router.put("/email", response_model=EmailSettingsResponse)
async def put_email_settings(
    body: EmailSettingsRequest, request: Request, uow: Uow, user: AuthenticatedUser
) -> EmailSettingsResponse:
    settings = cast(Settings, request.app.state.settings)
    row = await load_row(uow.session)
    # Gmail shows app passwords in groups of four; spaces are not part of it.
    password = (
        "".join(body.app_password.get_secret_value().split())
        if body.app_password
        else ""
    )
    if not password and (row is None or not row.password_encrypted):
        raise Conflict("Enter the Gmail app password.")
    await save(
        uow.session,
        settings,
        sender_name=body.sender_name.strip(),
        sender_email=str(body.sender_email).strip().lower(),
        password=password or None,
        report_email=body.report_email,
        actor_id=user.id,
    )
    return await _view(request, uow)


@router.post("/email/test", response_model=TestEmailResponse)
async def send_test_email(
    request: Request, uow: Uow, user: AuthenticatedUser
) -> TestEmailResponse:
    settings = cast(Settings, request.app.state.settings)
    config = await mail_config(uow.session, settings)
    if config is None:
        raise Conflict("Save the email settings first.")
    to = config.report_email or user.email
    body = (
        "This is a test email from Relay. Your email settings work.\n\n"
        "هذه رسالة تجريبية من Relay. إعدادات البريد تعمل."
    )
    try:
        await SmtpMailer(config).send(OutgoingEmail(to, "Relay test email", body))
    except smtplib.SMTPAuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gmail rejected the address or app password.",
        ) from None
    except (OSError, smtplib.SMTPException):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Could not reach the email server. Try again.",
        ) from None
    return TestEmailResponse(sent_to=to)


class RecipientSettings(BaseModel):
    # Who receipts must be sent to. Empty name: the check is off.
    name: str
    phone: str | None


class RecipientRequest(InputModel):
    name: str = Field(default="", max_length=60, pattern=r"^[^\x00-\x1f\x7f<>]*$")
    phone: str | None = Field(default=None, pattern=r"^01\d{9}$")


@router.get("/recipient", response_model=RecipientSettings)
async def get_recipient(uow: Uow) -> RecipientSettings:
    found = await recipient(uow.session)
    return RecipientSettings(
        name=found[0] if found else "", phone=found[1] if found else None
    )


@router.put("/recipient", response_model=RecipientSettings)
async def put_recipient(
    body: RecipientRequest, uow: Uow, user: AuthenticatedUser
) -> RecipientSettings:
    name = " ".join(body.name.split())
    await save_recipient(uow.session, name, body.phone if name else None, user.id)
    return await get_recipient(uow)


class ShiftCloseSettings(BaseModel):
    # When on, the open shift closes by itself every day at this local time.
    time: str | None
    enabled: bool
    language: Literal["en", "ar"]


class ShiftCloseRequest(InputModel):
    time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    enabled: bool = True
    language: Literal["en", "ar"] = "en"


@router.get("/shift-close", response_model=ShiftCloseSettings)
async def get_shift_close(uow: Uow) -> ShiftCloseSettings:
    """The chosen branch's automatic close (the only branch's when there is
    one)."""
    from relay.infrastructure.tenancy import shift_branch

    at, on, language = await shift_close(uow.session, await shift_branch(uow.session))
    return ShiftCloseSettings(
        time=at, enabled=on, language="ar" if language == "ar" else "en"
    )


@router.put("/shift-close", response_model=ShiftCloseSettings)
async def put_shift_close(
    body: ShiftCloseRequest, uow: Uow, user: AuthenticatedUser
) -> ShiftCloseSettings:
    from relay.infrastructure.tenancy import shift_branch

    branch = await shift_branch(uow.session)
    if branch is None:
        raise HTTPException(422, "Choose a branch: the automatic close is per branch.")
    await save_shift_close(
        uow.session, branch, body.time, body.enabled, body.language, user.id
    )
    return await get_shift_close(uow)


class ReportSchedule(InputModel):
    # With each shift close, a daily summary at ``daily_at``, or both.
    shift: bool = True
    daily: bool = False
    daily_at: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # The daily summary's own addresses; none: the report addresses.
    daily_to: str | None = Field(default=None, max_length=254 * 2)

    @field_validator("daily_to")
    @classmethod
    def _daily_addresses(cls, value: str | None) -> str | None:
        return report_addresses(value)


@router.get("/report-schedule", response_model=ReportSchedule)
async def get_report_schedule(uow: Uow) -> ReportSchedule:
    """When the company's report emails go out."""
    from dataclasses import asdict

    from relay.infrastructure.report_schedule import load

    return ReportSchedule(**asdict(await load(uow.session)))


@router.put("/report-schedule", response_model=ReportSchedule)
async def put_report_schedule(
    body: ReportSchedule, uow: Uow, user: AuthenticatedUser
) -> ReportSchedule:
    from relay.infrastructure.report_schedule import Schedule, save

    if not body.shift and not body.daily:
        raise HTTPException(422, "Choose when the report is sent.")
    await save(uow.session, Schedule(**body.model_dump()), user.id)
    await uow.commit()
    return body


_COLOR = r"^#[0-9a-fA-F]{6}$"


class ColorsRequest(InputModel):
    # The company's main colour, accent and text on the main colour; null:
    # the portal's own.
    color: str | None = Field(default=None, pattern=_COLOR)
    accent: str | None = Field(default=None, pattern=_COLOR)
    text_color: str | None = Field(default=None, pattern=_COLOR)
    # Left out: the logo stays; null: no logo.
    logo: LogoUpload | None = None
    # The logo as a faint watermark on the portal's pages; left out: as is.
    watermark: bool | None = None


@router.put("/colors")
async def put_colors(
    body: ColorsRequest, uow: Uow, user: AuthenticatedUser
) -> dict[str, str | None]:
    """The signed-in company's look: portal colours, logo and watermark
    (its admin)."""
    from relay.infrastructure.branding import BadLogo, read_logo, save_branding

    company = current_tenant(uow.session)
    if company is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No company is chosen.")
    logo = None
    if body.logo is not None:
        try:
            logo = read_logo(body.logo.data, body.logo.type)
        except BadLogo as error:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)
            ) from None
    row = await save_branding(
        uow.session,
        company,
        color=body.color,
        logo=logo,
        logo_type=body.logo.type if body.logo else None,
        keep_logo="logo" not in body.model_fields_set,
        by=user.id,
        watermark=body.watermark,
        accent=body.accent,
        text_color=body.text_color,
    )
    await uow.commit()
    return {"color": row.color, "accent": row.accent, "text_color": row.text_color}


class MashaweerPhone(BaseModel):
    id: UUID
    name: str


class MashaweerLink(BaseModel):
    linked: bool
    # The phone whose receipts the couriers' photos join.
    device_id: UUID | None
    last_ok_at: str | None
    # "key", "plan", "device" or "network": what stops it.
    problem: str | None
    devices: list[MashaweerPhone]


class MashaweerRequest(InputModel):
    # The code the shop's owner made in Mashaweer; it holds a secret.
    code: SecretStr = Field(max_length=1000)
    # None: the first of ``devices``.
    device_id: UUID | None = None


async def _mashaweer(request: Request, uow: Uow, fees: bool) -> MashaweerLink:
    settings = cast(Settings, request.app.state.settings)
    link = await mashaweer.load_link(uow.session, settings, fees)
    status_now = await mashaweer.link_status(uow.session, fees)
    return MashaweerLink(
        linked=link is not None,
        device_id=link.device_id if link else None,
        last_ok_at=status_now["last_ok_at"],
        problem=status_now["problem"],
        devices=[
            MashaweerPhone(id=device_id, name=name)
            for device_id, name in await mashaweer.receipt_phones(uow.session)
        ],
    )


async def _link_mashaweer(
    body: MashaweerRequest,
    request: Request,
    uow: Uow,
    user: AuthenticatedUser,
    fees: bool,
) -> MashaweerLink:
    try:
        url, public_key, secret = mashaweer.parse_code(body.code.get_secret_value())
    except mashaweer.BadCode:
        raise HTTPException(422, "Paste the whole code from Mashaweer.") from None
    phones = [device_id for device_id, _ in await mashaweer.receipt_phones(uow.session)]
    device_id = body.device_id or (phones[0] if phones else None)
    if device_id not in phones or device_id is None:
        raise Conflict("Choose a phone that gets the bank SMS.")
    link = mashaweer.Link(url, public_key, secret, device_id)
    try:
        await asyncio.to_thread(mashaweer.Client(link).check)
    except mashaweer.KeyRefused:
        raise Conflict("Mashaweer refused the code. Make a new one.") from None
    except mashaweer.NotInPlan:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="The shop's subscription in Mashaweer is without Relay.",
        ) from None
    except (OSError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Could not reach Mashaweer. Try again.",
        ) from None
    settings = cast(Settings, request.app.state.settings)
    await mashaweer.save_link(uow.session, settings, link, user.id, fees)
    await uow.commit()
    return await _mashaweer(request, uow, fees)


async def _unlink_mashaweer(request: Request, uow: Uow, fees: bool) -> MashaweerLink:
    settings = cast(Settings, request.app.state.settings)
    await mashaweer.remove_link(uow.session, settings, fees)
    await uow.commit()
    return await _mashaweer(request, uow, fees)


class MashaweerPairRequest(InputModel):
    # From the address Mashaweer opened Relay with.
    url: str = Field(max_length=100)
    public_key: str = Field(pattern=r"^[A-Za-z0-9._-]{1,500}$")
    ticket: SecretStr = Field(max_length=64)
    device_id: UUID | None = None
    # The company to link, when not the one the request works for.
    company_id: UUID | None = None


class MashaweerCompany(BaseModel):
    id: UUID
    name: str
    name_ar: str | None


class MashaweerPairing(BaseModel):
    # True: Mashaweer's admin asks, for the fees; else one of its shops.
    admin: bool
    shop_name: str | None
    # The company this would link, so the page can always name it. The page
    # asks for another one with ``company_id``.
    company_id: UUID
    company_name: str
    company_name_ar: str | None
    # A shop in Mashaweer is linked to that company.
    has_shop: bool
    # A link stands there already, and this one takes its place.
    linked: bool
    device_id: UUID | None
    devices: list[MashaweerPhone]
    # The companies this person may link.
    companies: list[MashaweerCompany]


async def _choose_company(
    wanted: UUID | None, uow: Uow, user: AuthenticatedUser
) -> list[MashaweerCompany]:
    """Work for the company the page names. An admin links their own companies;
    the platform owner any company, a member of it or not. Returns the ones this
    person may link. Only an admin gets this far (both routes change things)."""
    query = select(TenantRow).where(TenantRow.status == "ACTIVE")
    if not is_platform_owner(await uow.session.get(UserRow, user.id)):
        query = query.where(TenantRow.id.in_(await tenants_of(uow.session, user.id)))
    rows = await uow.session.scalars(query.order_by(TenantRow.created_at))
    companies = [
        MashaweerCompany(id=row.id, name=row.name, name_ar=row.name_ar) for row in rows
    ]
    if wanted is not None and wanted != current_tenant(uow.session):
        if wanted not in {company.id for company in companies}:
            raise Forbidden("You do not belong to that company.")
        set_request_tenant(wanted)
        set_request_branch(None)
        await bind_company(uow.session, wanted)
    return companies


async def _asked(
    body: MashaweerPairRequest, request: Request
) -> tuple[str, mashaweer.Pairing]:
    """(address, whose ticket) of a link request. The ticket is the proof on
    Mashaweer's side: only its admin, or the shop itself, can make one."""
    settings = cast(Settings, request.app.state.settings)
    url = body.url.rstrip("/")
    if url not in settings.mashaweer_urls:
        raise HTTPException(422, "This link is not from Mashaweer.")
    try:
        asked = await asyncio.to_thread(
            mashaweer.pairing_info,
            url,
            body.public_key,
            body.ticket.get_secret_value(),
        )
    except mashaweer.TicketExpired:
        raise HTTPException(410, "The link request expired.") from None
    except (OSError, ValueError, KeyError, mashaweer.NotThere):
        raise HTTPException(504, "Could not reach Mashaweer. Try again.") from None
    return url, asked


async def _pairing(
    request: Request,
    uow: Uow,
    asked: mashaweer.Pairing,
    companies: list[MashaweerCompany],
) -> MashaweerPairing:
    now = await _mashaweer(request, uow, asked.admin)
    company_id = current_tenant(uow.session)
    assert company_id is not None  # current_user chose one
    company = await uow.session.get(TenantRow, company_id)
    assert company is not None
    settings = cast(Settings, request.app.state.settings)
    shop = await mashaweer.load_link(uow.session, settings, False)
    return MashaweerPairing(
        admin=asked.admin,
        shop_name=asked.shop_name,
        company_id=company_id,
        company_name=company.name,
        company_name_ar=company.name_ar,
        has_shop=shop is not None,
        linked=now.linked,
        device_id=now.device_id,
        devices=now.devices,
        companies=companies,
    )


@router.post("/mashaweer-pair/info", response_model=MashaweerPairing)
async def mashaweer_pair_info(
    body: MashaweerPairRequest,
    request: Request,
    uow: Uow,
    user: AuthenticatedUser,
) -> MashaweerPairing:
    companies = await _choose_company(body.company_id, uow, user)
    _, asked = await _asked(body, request)
    return await _pairing(request, uow, asked, companies)


@router.post("/mashaweer-pair", response_model=MashaweerPairing)
async def mashaweer_pair(
    body: MashaweerPairRequest,
    request: Request,
    uow: Uow,
    user: AuthenticatedUser,
) -> MashaweerPairing:
    companies = await _choose_company(body.company_id, uow, user)
    url, asked = await _asked(body, request)
    # The phone first: the ticket is used up only when the link can be saved.
    phones = [device_id for device_id, _ in await mashaweer.receipt_phones(uow.session)]
    device_id = body.device_id or (phones[0] if phones else None)
    if device_id is None or device_id not in phones:
        raise Conflict("First add the bank SMS phone, in Accounts.")
    try:
        key = await asyncio.to_thread(
            mashaweer.claim_pairing,
            url,
            body.public_key,
            body.ticket.get_secret_value(),
        )
    except mashaweer.TicketExpired:
        raise HTTPException(410, "The link request expired.") from None
    except mashaweer.NotInPlan:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="The shop's subscription in Mashaweer is without Relay.",
        ) from None
    except (OSError, ValueError, mashaweer.NotThere):
        raise HTTPException(504, "Could not reach Mashaweer. Try again.") from None
    link = mashaweer.Link(url, body.public_key, key, device_id)
    settings = cast(Settings, request.app.state.settings)
    await mashaweer.save_link(uow.session, settings, link, user.id, asked.admin)
    await uow.commit()
    return await _pairing(request, uow, asked, companies)


@router.get("/mashaweer", response_model=MashaweerLink)
async def get_mashaweer(request: Request, uow: Uow) -> MashaweerLink:
    return await _mashaweer(request, uow, False)


@router.put("/mashaweer", response_model=MashaweerLink)
async def put_mashaweer(
    body: MashaweerRequest, request: Request, uow: Uow, user: AuthenticatedUser
) -> MashaweerLink:
    return await _link_mashaweer(body, request, uow, user, False)


@router.delete("/mashaweer", response_model=MashaweerLink)
async def delete_mashaweer(request: Request, uow: Uow) -> MashaweerLink:
    return await _unlink_mashaweer(request, uow, False)


# The link to Mashaweer's admin, for the fees couriers and shops pay by transfer.
@router.get("/mashaweer-fees", response_model=MashaweerLink)
async def get_mashaweer_fees(request: Request, uow: Uow) -> MashaweerLink:
    return await _mashaweer(request, uow, True)


@router.put("/mashaweer-fees", response_model=MashaweerLink)
async def put_mashaweer_fees(
    body: MashaweerRequest, request: Request, uow: Uow, user: AuthenticatedUser
) -> MashaweerLink:
    return await _link_mashaweer(body, request, uow, user, True)


@router.delete("/mashaweer-fees", response_model=MashaweerLink)
async def delete_mashaweer_fees(request: Request, uow: Uow) -> MashaweerLink:
    return await _unlink_mashaweer(request, uow, True)
