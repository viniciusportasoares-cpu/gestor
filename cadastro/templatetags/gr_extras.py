"""
GR Tático - filtros próprios para os templates (arquivo templatetags/gr_extras.py).

Uso no template:  {% load gr_extras %}  e depois  {{ valor|moeda }}
"""

from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def moeda(valor):
    """Mostra um número como dinheiro brasileiro: 1234.5 vira "R$ 1.234,50"."""
    if valor is None or valor == "":
        return "—"
    try:
        numero = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError):
        return valor
    sinal = "-" if numero < 0 else ""
    texto = f"{abs(numero):,.2f}"  # formato americano: 1,234.50
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")  # vira 1.234,50
    return f"{sinal}R$ {texto}"


@register.filter
def moeda_curta(valor):
    """Dinheiro resumido para espaços pequenos: 50747.06 vira "R$ 50,7 mil"; 1250000 vira "R$ 1,25 mi"."""
    if valor is None or valor == "":
        return "—"
    try:
        numero = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError):
        return valor
    sinal = "-" if numero < 0 else ""
    n = abs(numero)
    if n >= 1_000_000:
        return f"{sinal}R$ {n / 1_000_000:.2f} mi".replace(".", ",")
    if n >= 1_000:
        return f"{sinal}R$ {n / 1_000:.1f} mil".replace(".", ",")
    return moeda(valor)
