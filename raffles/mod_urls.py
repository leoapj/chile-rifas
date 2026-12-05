"""
Rutas del panel de moderación. Se montan DOS veces en config/urls.py (Chile en /moderar/ y USDT en /usdt/moderar/),
con el mismo app_name «mod» y distinto namespace; cada montaje inyecta el kwarg `market`.
"""

from django.contrib.auth.views import LogoutView
from django.urls import path

from . import mod_views as v

urlpatterns = [
    path("login/", v.ModLoginView.as_view(), name="login"),
    path("salir/", LogoutView.as_view(), name="logout"),
    path("", v.dashboard, name="dashboard"),
    path("liberar-vencidas/", v.release_expired, name="release-expired"),
    # pagos
    path("pagos/", v.payment_list, name="payments"),
    path("pagos/masivo/", v.payment_bulk, name="payment-bulk"),
    path("pagos/<int:pk>/", v.payment_detail, name="payment-detail"),
    path("pagos/<int:pk>/accion/", v.payment_action, name="payment-action"),
    # rifas
    path("rifas/", v.raffle_list, name="raffles"),
    path("rifas/nueva/", v.raffle_form, name="raffle-new"),
    path("rifas/<int:pk>/", v.raffle_detail, name="raffle-detail"),
    path("rifas/<int:pk>/editar/", v.raffle_form, name="raffle-edit"),
    path("rifas/<int:pk>/accion/", v.raffle_action, name="raffle-action"),
    path("rifas/<int:pk>/venta-manual/", v.manual_sale, name="manual-sale"),
    path("rifas/<int:pk>/exportar.csv", v.raffle_export, name="raffle-export"),
    path("rifas/<int:pk>/numero/<int:number>/", v.ticket_action, name="ticket-action"),
    # cuentas, configuración, moderadores
    path("cuentas/", v.account_list, name="accounts"),
    path("cuentas/nueva/", v.account_form, name="account-new"),
    path("cuentas/<int:pk>/editar/", v.account_form, name="account-edit"),
    path("cuentas/<int:pk>/accion/", v.account_action, name="account-action"),
    # wallets (solo existen en el panel USDT; en el de Chile responden 404)
    path("wallets/", v.wallet_list, name="wallets"),
    path("wallets/nueva/", v.wallet_form, name="wallet-new"),
    path("wallets/<int:pk>/editar/", v.wallet_form, name="wallet-edit"),
    path("wallets/<int:pk>/accion/", v.wallet_action, name="wallet-action"),
    path("configuracion/", v.site_config, name="config"),
    path("moderadores/", v.user_list, name="users"),
    path("moderadores/nuevo/", v.user_create, name="user-new"),
    path("moderadores/<int:pk>/accion/", v.user_action, name="user-action"),
]
