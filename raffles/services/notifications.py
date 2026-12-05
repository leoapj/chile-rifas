"""
Correos del sistema. Nunca deben romper una compra: si el envío falla se registra en el log y el flujo sigue.

Cada mercado (Chile / USDT) tiene su propia configuración: el destinatario de los avisos al administrador se
edita en su panel (Configuración > «Correo para avisos») y puede incluir hasta 5 correos separados por coma.
El remitente es el mismo para ambos mercados (DEFAULT_FROM_EMAIL).
"""

import logging
import re
from html import escape

from django.conf import settings
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

MAX_RECIPIENTS = 5


def parse_emails(text: str) -> list[str]:
    """'a@x.cl, b@y.cl' -> ['a@x.cl', 'b@y.cl'] (sin repetidos). Lanza ValueError si alguno es inválido o hay más de 5."""
    emails: list[str] = []
    for part in re.split(r"[,;\s]+", (text or "").strip()):
        if not part:
            continue
        try:
            validate_email(part)
        except ValidationError:
            raise ValueError(f"«{part}» no es un correo válido.")
        if part.lower() not in [e.lower() for e in emails]:
            emails.append(part)
    if len(emails) > MAX_RECIPIENTS:
        raise ValueError(f"Máximo {MAX_RECIPIENTS} correos.")
    return emails


def _send(subject: str, body: str, market: str = "cl") -> None:
    """Envía un aviso a quien administra ESE mercado."""
    from raffles.models import SiteConfiguration

    raw = SiteConfiguration.load(market).admin_notification_email
    try:
        to = parse_emails(raw)
    except ValueError:
        logger.warning("Correo NO enviado (%s): «Correo para avisos» inválido (%r).", subject, raw)
        return
    if not to:
        logger.warning("Correo NO enviado (%s): falta el «Correo para avisos» en la Configuración del panel.", subject)
        return
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, to, fail_silently=False)
        logger.info("Correo enviado a %s: %s", ", ".join(to), subject)
    except Exception:  # noqa: BLE001 - un fallo de correo jamás debe afectar la compra
        logger.exception("No se pudo enviar el correo de aviso a %s", to)


def _site_url(path: str) -> str:
    """Enlace absoluto para usar dentro de un correo (SITE_URL + ruta)."""
    return f"{settings.SITE_URL}{path}" if settings.SITE_URL else path


def _clp(value: int) -> str:
    return f"${value:,}".replace(",", ".")


def _prefix(market: str) -> str:
    return "[Rifas USDT]" if market == "usdt" else "[Rifas]"


def _mod_link(payment) -> str:
    base = "/usdt/moderar" if payment.is_usdt else "/moderar"
    return _site_url(f"{base}/pagos/{payment.pk}/")


def notify_buyer_payment_result(payment_id: int) -> None:
    """
    Avisa al COMPRADOR (si dejó su correo) que su pago fue aprobado o rechazado,
    con sus números y datos. Nunca rompe el flujo: si falla, se registra en el log.
    """
    from raffles.models import Payment, SiteConfiguration

    payment = Payment.objects.select_related("raffle").get(pk=payment_id)
    if not payment.buyer_email or payment.status not in (Payment.Status.COMPLETED, Payment.Status.FAILED):
        return
    raffle = payment.raffle
    usdt = payment.is_usdt
    numbers = ", ".join(f"#{n}" for n in sorted(t.number for t in payment.tickets.all()))
    page = _site_url(payment.get_absolute_url())
    wa = SiteConfiguration.load(raffle.market).contact_whatsapp
    contact = f"\nDudas: https://wa.me/{wa}" if wa else ""
    what = "pago" if usdt else "transferencia"

    if payment.status == Payment.Status.COMPLETED:
        subject = f"✅ Pago aprobado — {raffle.name} ({payment.reference_code})"
        lines = [
            f"¡Hola {payment.buyer_name}! Confirmamos tu {what}. Ya estás participando.",
            "",
            f"Tu(s) número(s): {numbers}",
            f"Rifa: {raffle.name}" + (f" (organiza: {raffle.organizer_name})" if raffle.organizer_name else ""),
            f"Fecha del sorteo: {raffle.draw_date:%d-%m-%Y %H:%M}",
            f"Monto pagado: {payment.amount_display}",
            f"Código de compra: {payment.reference_code}",
        ]
        if usdt and payment.tx_hash:
            lines.append(f"TXID: {payment.tx_hash}")
        lines += [
            f"Nombre: {payment.buyer_name} · Contacto: {payment.buyer_phone}",
            "",
            f"Ver tu compra: {page}",
            "¡Mucha suerte!" + contact,
        ]
        head, color = "Pago aprobado", "#1f8f74"
    else:
        subject = f"❌ Pago no confirmado — {raffle.name} ({payment.reference_code})"
        lines = [
            f"Hola {payment.buyer_name}. No pudimos confirmar tu {what}, así que liberamos tus números ({numbers}).",
            "",
            f"Rifa: {raffle.name}",
            f"Monto esperado: {payment.amount_display} · Código: {payment.reference_code}",
            "",
            ("Si ya enviaste el pago, escríbenos con tu TXID para revisarlo." if usdt
             else "Si ya transferiste, escríbenos con tu comprobante para revisarlo.") + contact,
            f"Detalle: {page}",
        ]
        head, color = "Pago no confirmado", "#c0392b"

    text = "\n".join(lines)
    html = (
        f'<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;border:1px solid #ddd;border-radius:8px;overflow:hidden">'
        f'<div style="background:{color};color:#fff;padding:16px 20px;font-size:20px;font-weight:bold">{head}</div>'
        f'<div style="padding:20px;color:#222;line-height:1.5">'
        + "".join(f"<p style='margin:6px 0;word-break:break-all'>{escape(l)}</p>" if l else "<br>" for l in lines)
        + "</div></div>"
    )
    try:
        send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [payment.buyer_email], html_message=html)
        logger.info("Correo de resultado enviado al comprador de %s", payment.reference_code)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo enviar el correo al comprador de %s", payment.reference_code)


def notify_proof_submitted(payment_id: int) -> None:
    """Avisa al administrador de ESE mercado que un comprador dice haber pagado y hay que validar."""
    from raffles.models import Payment

    payment = Payment.objects.select_related("raffle").get(pk=payment_id)
    raffle = payment.raffle
    numbers = ", ".join(f"#{n}" for n in sorted(t.number for t in payment.tickets.all()))
    organizer = f" (organiza: {raffle.organizer_name})" if raffle.organizer_name else ""
    mod_link = _mod_link(payment)
    buyer = f"Comprador: {payment.buyer_name} · {payment.buyer_phone} · {payment.buyer_email or 'sin correo'}"

    if payment.is_usdt:
        wallets = " | ".join(str(w) for w in raffle.payment_wallets()) or "(no hay wallet configurada)"
        body = (
            "Un comprador avisó que envió el pago en USDT.\n\n"
            f"Código: {payment.reference_code}\n"
            f"Rifa: {raffle.name}{organizer}\n"
            f"Números: {numbers}\n"
            f"Debió enviar a (BEP20): {wallets}\n"
            f"Monto esperado: {payment.amount_display}\n"
            f"TXID: {payment.tx_hash}\n"
            f"Ver en BscScan: https://bscscan.com/tx/{payment.tx_hash}\n"
            f"{buyer}\n\n"
            f"👉 Verifica el abono y modera con un clic:\n{mod_link}\n"
        )
        subject = f"{_prefix('usdt')} Validar pago {payment.reference_code} — {payment.amount_display}"
    else:
        body = (
            "Un comprador avisó que transfirió.\n\n"
            f"Código (comentario de la transferencia): {payment.reference_code}\n"
            f"Rifa: {raffle.name}{organizer}\n"
            f"Números: {numbers}\n"
            "Debió transferir a: "
            + (" | ".join(str(a) for a in raffle.payment_accounts()) or "(no hay cuenta configurada)")
            + f"\nMonto esperado: {_clp(payment.amount)} CLP\n"
            f"N° de operación: {payment.buyer_reference}\n"
            f"{buyer}\n\n"
            f"👉 Revisa tu cartola y modera con un clic:\n{mod_link}\n"
        )
        subject = f"{_prefix('cl')} Validar pago {payment.reference_code} — {_clp(payment.amount)}"
    _send(subject, body, raffle.market)


def notify_raffle_progress(raffle_id: int) -> None:
    """
    Se llama después de confirmar cada pago. Envía (una sola vez cada uno), al administrador del mercado de la rifa:
      - un aviso cuando se vendió el 50% de los números,
      - un aviso cuando se vendieron todos.
    "Vendido" = pagado y confirmado.
    """
    from django.utils import timezone

    from raffles.models import Raffle, Ticket

    raffle = Raffle.objects.get(pk=raffle_id)
    total = raffle.total_tickets
    if not total:
        return
    prefix = _prefix(raffle.market)
    sold = raffle.tickets.filter(status=Ticket.Status.PAID).count()

    if sold * 2 >= total:
        # El UPDATE condicional garantiza que solo UNA petición "gana" y envía el correo.
        won = Raffle.objects.filter(pk=raffle.pk, half_sold_notified_at__isnull=True).update(
            half_sold_notified_at=timezone.now()
        )
        if won:
            _send(
                f"{prefix} 50% vendido: {raffle.name}",
                f"«{raffle.name}» ya vendió {sold} de {total} números ({round(sold / total * 100)}%).\n"
                f"Sorteo: {raffle.draw_date:%d-%m-%Y %H:%M}\n",
                raffle.market,
            )

    if sold >= total:
        _send(
            f"{prefix} ¡Rifa completa! {raffle.name}",
            f"Se pagaron los {total} números de «{raffle.name}».\n"
            f"Fecha del sorteo: {raffle.draw_date:%d-%m-%Y %H:%M}\n",
            raffle.market,
        )
