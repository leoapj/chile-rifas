"""Filtro de plantilla para pesos chilenos: {{ 12500|clp }} -> 12.500"""

from django import template

register = template.Library()


@register.filter
def clp(value) -> str:
    """Formatea un entero con punto como separador de miles (formato chileno)."""
    try:
        return f"{int(value):,}".replace(",", ".")
    except (TypeError, ValueError):
        return ""


@register.filter
def usdt(value) -> str:
    """Formatea un monto USDT: 12.5 -> 12.50 USDT (vacío/None = 0.00 USDT)."""
    try:
        return f"{float(value or 0):,.2f} USDT"
    except (TypeError, ValueError):
        return ""
