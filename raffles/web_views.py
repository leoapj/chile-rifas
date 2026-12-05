"""
Páginas HTML (render en servidor). Consumen la API de views.py vía fetch().

Cada vista sirve UN mercado, indicado por la ruta: "/" es Chile y "/usdt/" es USDT. Las rutas de un mercado
nunca muestran datos del otro: una rifa o un pago del otro mercado responde 404.
"""

import json

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie

from .models import Market, Payment, Raffle, SiteConfiguration
from .services.reservations import release_expired_reservations


def _ui(market: str) -> dict:
    """Textos y plantilla base propios de cada mercado."""
    if market == Market.USDT:
        return {
            "market": market, "is_usdt": True, "base_template": "usdt/base.html", "brand": "Rifas USDT",
            "home_url": reverse("usdt-home"),
        }
    return {
        "market": market, "is_usdt": False, "base_template": "base.html", "brand": "Chile Raffle",
        "home_url": reverse("home"),
    }


def home(request, market=Market.CHILE):
    release_expired_reservations(market)
    raffles = list(Raffle.objects.filter(status=Raffle.Status.ACTIVE, market=market).order_by("draw_date"))
    for raffle in raffles:
        raffle.available = raffle.tickets_available_count()
        raffle.sold = raffle.tickets_sold_count()
        raffle.percent = round(raffle.sold / raffle.total_tickets * 100) if raffle.total_tickets else 0
        raffle.almost_out = 0 < raffle.available <= raffle.total_tickets * 0.2

    # Rifa destacada: la que tiene el sorteo más cercano. Se muestra como boleto grande con su tablero real.
    now = timezone.now()
    upcoming = [r for r in raffles if r.draw_date >= now]
    featured = (upcoming or raffles or [None])[0]
    featured_cells = list(featured.tickets.order_by("number").values("number", "status")[:60]) if featured else []

    return render(
        request,
        "raffles/home.html",
        {
            **_ui(market),
            "raffles": raffles,
            "featured": featured,
            "featured_cells": featured_cells,
            "numbers_sold": sum(r.sold for r in raffles),
            "winners": Raffle.objects.filter(status=Raffle.Status.FINISHED, winner_ticket__isnull=False, market=market)
            .select_related("winner_ticket").order_by("-draw_date")[:3],
            "config": SiteConfiguration.load(market),
        },
    )


def usdt_home(request):
    return home(request, market=Market.USDT)


@ensure_csrf_cookie
def raffle_detail_page(request, slug, market=Market.CHILE):
    release_expired_reservations(market)
    raffle = get_object_or_404(Raffle, slug=slug, status=Raffle.Status.ACTIVE, market=market)
    config = SiteConfiguration.load(market)
    og_image = ""
    if raffle.image:
        og_image = request.build_absolute_uri(raffle.image.url) if not raffle.image.url.startswith("http") else raffle.image.url
    return render(
        request,
        "raffles/detail.html",
        {
            **_ui(market),
            "raffle": raffle,
            "og_image": og_image,
            "page_url": request.build_absolute_uri(),
            "tickets": list(raffle.tickets.order_by("number").values("number", "status")),
            "reservation_minutes": config.ticket_reservation_minutes,
            "max_tickets": config.max_tickets_per_purchase,
            "price_units_js": json.dumps(raffle.price_units),
            "share_text_js": json.dumps(f"¡Mira esta rifa: {raffle.name}! Número desde {raffle.price_short}"),
            "max_tickets_js": json.dumps(config.max_tickets_per_purchase),
            "market_js": json.dumps(market),
        },
    )


def usdt_raffle_detail_page(request, slug):
    return raffle_detail_page(request, slug, market=Market.USDT)


@ensure_csrf_cookie
def payment_status_page(request, public_id, market=Market.CHILE):
    release_expired_reservations(market)
    payment = get_object_or_404(
        Payment.objects.select_related("raffle"), public_id=public_id, raffle__market=market
    )
    config = SiteConfiguration.load(market)
    return render(
        request,
        "raffles/payment_status.html",
        {
            **_ui(market),
            "payment": payment,
            "ticket_numbers": sorted(t.number for t in payment.tickets.all()),
            "bank_accounts": payment.raffle.payment_accounts() if market == Market.CHILE else [],
            "wallets": payment.raffle.payment_wallets() if market == Market.USDT else [],
            "config": config,
            "requires_proof": payment.status == Payment.Status.PENDING and not payment.has_proof,
        },
    )


def usdt_payment_status_page(request, public_id):
    return payment_status_page(request, public_id, market=Market.USDT)


def healthz(request):
    """Responde 'ok' sin tocar la base de datos. Úsalo para el monitor que mantiene despierto el servidor."""
    return HttpResponse("ok", content_type="text/plain")
