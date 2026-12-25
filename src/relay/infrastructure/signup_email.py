"""Emails about a shop's sign-up request, in the look of the other Relay
emails: one to the platform owner (with the request's details and a button
to the requests tab), one to the person who asked (a receipt).

Names and other values are written on lines of their own, never inside
brackets next to Arabic, so mail apps cannot reorder them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from relay.application.account_recovery_ports import OutgoingEmail
from relay.infrastructure import email_layout as layout


@dataclass(frozen=True)
class SignupDetails:
    company: str
    contact: str
    email: str
    phone: str
    branches: int
    notes: str | None


def _button(link: str, text: str) -> str:
    safe = layout._e(link)
    return (
        "<table role='presentation' cellpadding='0' cellspacing='0' "
        "style='margin:16px 0 4px'><tr>"
        f"<td align='center' bgcolor='{layout.BRAND}' style='border-radius:12px'>"
        f"<a href='{safe}' target='_blank' style='display:inline-block;"
        "padding:14px 26px;font-size:15px;font-weight:800;color:#FFFFFF;"
        f"text-decoration:none;font-family:{layout.UI}'>{layout._e(text)}</a>"
        "</td></tr></table>"
    )


def _details(request: SignupDetails) -> str:
    """The request as label / value rows, Arabic and English labels."""
    rows = [
        ("المحل · Shop", request.company, False),
        ("المسؤول · Contact", request.contact, False),
        ("الإيميل · Email", request.email, True),
        ("الموبايل · Mobile", request.phone, True),
        ("عدد الفروع · Branches", str(request.branches), True),
    ]
    if request.notes:
        rows.append(("ملاحظات · Notes", request.notes, False))
    body = ""
    for index, (label, value, ltr) in enumerate(rows):
        line = "" if index == 0 else f"border-top:1px solid {layout.LINE2};"
        value_html = (
            f"<span dir='ltr' style='unicode-bidi:embed'>{layout._e(value)}</span>"
            if ltr
            else f"<bdi>{layout._e(value)}</bdi>"
        )
        body += (
            f"<tr><td style='{line}padding:10px 14px;text-align:right'>"
            f"<div style='font-size:11px;font-weight:700;color:{layout.INK3};"
            f"letter-spacing:.3px'>{layout._e(label)}</div>"
            f"<div style='margin-top:3px;font-size:15px;font-weight:600;"
            f"color:{layout.INK};word-break:break-word'>{value_html}</div></td></tr>"
        )
    return (
        "<table role='presentation' dir='rtl' width='100%' cellpadding='0' "
        "cellspacing='0' "
        f"style='border:1px solid {layout.LINE};border-radius:12px;"
        f"border-collapse:separate'>{body}</table>"
    )


def _text_details(request: SignupDetails) -> str:
    lines = [
        f"المحل: {request.company}",
        f"المسؤول: {request.contact}",
        f"الإيميل: {request.email}",
        f"الموبايل: {request.phone}",
        f"عدد الفروع: {request.branches}",
    ]
    if request.notes:
        lines.append(f"ملاحظات: {request.notes}")
    return "\n".join(lines)


def _say(rtl: bool, text: str) -> str:
    side = "right" if rtl else "left"
    return (
        f"<div dir='{'rtl' if rtl else 'ltr'}' style='text-align:{side};"
        f"font-size:15px;line-height:1.75;color:{layout.INK}'>{text}</div>"
    )


def owner_notice(
    to: str, public_url: str | None, request: SignupDetails
) -> OutgoingEmail:
    """To the platform owner: a new request is waiting for approval."""
    link = (public_url or "").rstrip("/") + "/#/platform?tab=requests"
    body = (
        "طلب اشتراك جديد على Relay.\n\n"
        f"{_text_details(request)}\n\n"
        f"وافق عليه أو ارفضه من صفحة المنصة، تبويب الطلبات:\n{link}\n\n"
        "A new sign-up request is waiting on the Platform page, Requests tab."
    )
    sections = [
        _say(
            True,
            "وصل طلب اشتراك جديد. راجع البيانات، ووافق عليه أو ارفضه من صفحة المنصة.",
        )
        + "<div dir='rtl' style='text-align:right'>"
        + _button(link, "افتح طلبات الاشتراك")
        + "</div>",
        _details(request),
        _say(
            False,
            "A new shop asked to use Relay. Approve or reject it on the "
            "Platform page, Requests tab.",
        ),
    ]
    html = layout.page(
        kind="Sign-up request · طلب اشتراك",
        stamp=date.today().isoformat(),
        badge=("NEW REQUEST", "warn"),
        title="طلب اشتراك جديد · New sign-up request",
        subtitle=request.company,
        sections=sections,
    )
    return OutgoingEmail(
        to, f"Relay: طلب اشتراك جديد · {request.company}", body, html=html
    )


def applicant_receipt(request: SignupDetails) -> OutgoingEmail:
    """To the person who sent the request: it arrived and will be reviewed."""
    body = (
        f"أهلاً {request.contact}،\n\n"
        "وصلنا طلب الاشتراك في Relay. هنراجعه، ولما يتوافق عليه هيوصلك إيميل "
        "تعمل منه حسابك.\n\n"
        f"{_text_details(request)}\n\n"
        f"Hello {request.contact},\n\nWe received your request to use Relay. "
        "We'll review it, and once it is approved you'll get an email to create "
        "your account."
    )
    sections = [
        _say(
            True,
            f"<div style='font-weight:800;font-size:16px'>أهلاً "
            f"<bdi>{layout._e(request.contact)}</bdi>،</div>"
            "<div style='margin-top:6px'>وصلنا طلب الاشتراك في Relay. هنراجعه، "
            "ولما يتوافق عليه هيوصلك إيميل تعمل منه حسابك.</div>",
        ),
        _say(
            False,
            f"<div style='font-weight:800;font-size:16px'>Hello "
            f"<bdi>{layout._e(request.contact)}</bdi>,</div>"
            "<div style='margin-top:6px'>We received your request to use Relay. "
            "We'll review it, and once it is approved you'll get an email to "
            "create your account.</div>",
        ),
        _details(request),
        f"<div style='font-size:12px;color:{layout.INK2};line-height:1.6'>"
        "<div dir='rtl' style='text-align:right'>لو مش انت اللي بعت الطلب ده، "
        "تجاهل الإيميل.</div><div dir='ltr'>If you did not send this request, "
        "ignore this email.</div></div>",
    ]
    html = layout.page(
        kind="Sign-up request · طلب اشتراك",
        stamp=date.today().isoformat(),
        badge=("RECEIVED", "ok"),
        title="وصلنا طلبك · Request received",
        subtitle=request.company,
        sections=sections,
    )
    return OutgoingEmail(
        request.email, "Relay: وصلنا طلبك · We received your request", body, html=html
    )
