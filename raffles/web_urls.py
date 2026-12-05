"""Rutas de las páginas HTML. Chile en la raíz; el mercado USDT bajo /usdt/."""

from django.urls import path

from . import web_views

urlpatterns = [
    path("healthz/", web_views.healthz, name="healthz"),
    # Chile
    path("", web_views.home, name="home"),
    path("rifa/<slug:slug>/", web_views.raffle_detail_page, name="raffle-detail-page"),
    path("pago/<uuid:public_id>/", web_views.payment_status_page, name="payment-status-page"),
    # USDT
    path("usdt/", web_views.usdt_home, name="usdt-home"),
    path("usdt/rifa/<slug:slug>/", web_views.usdt_raffle_detail_page, name="usdt-raffle-detail-page"),
    path("usdt/pago/<uuid:public_id>/", web_views.usdt_payment_status_page, name="usdt-payment-status-page"),
]
