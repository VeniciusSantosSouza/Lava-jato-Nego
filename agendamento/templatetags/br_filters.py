from django import template
from decimal import Decimal, InvalidOperation

register = template.Library()


@register.filter(name='br_moeda')
def br_moeda(value):
    """
    Formata um valor numérico no padrão brasileiro de moeda.
    Exemplos:
    - 10 → "10,00"
    - 10.5 → "10,50"
    - 1000 → "1.000,00"
    - 1234.56 → "1.234,56"
    """
    if value is None:
        return "0,00"
    
    try:
        if isinstance(value, str):
            value = Decimal(value.replace(',', '.'))
        elif isinstance(value, (int, float)):
            value = Decimal(str(value))
        elif not isinstance(value, Decimal):
            value = Decimal(str(value))
        
        value_str = f"{value:.2f}"
        partes = value_str.split('.')
        parte_inteira = partes[0]
        parte_decimal = partes[1] if len(partes) > 1 else "00"
        
        parte_inteira_formatada = ""
        for i, digito in enumerate(reversed(parte_inteira)):
            if i > 0 and i % 3 == 0:
                parte_inteira_formatada = '.' + parte_inteira_formatada
            parte_inteira_formatada = digito + parte_inteira_formatada
        
        return f"{parte_inteira_formatada},{parte_decimal}"
    except (ValueError, InvalidOperation, AttributeError):
        return "0,00"
