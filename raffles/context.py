"""Variables disponibles en todas las plantillas."""

from .models import allowed_markets


def markets(request):
    """
    mod_markets: paneles a los que puede entrar el usuario actual (para mostrar el botón «Moderar» solo a quien corresponde).
    market / is_usdt: mercado del panel de moderación abierto (lo fija el decorador staff_required).
    """
    market = getattr(request, "market", None)
    return {
        "mod_markets": allowed_markets(request.user) if hasattr(request, "user") else set(),
        "mod_market": market,
        "mod_is_usdt": market == "usdt",
    }
