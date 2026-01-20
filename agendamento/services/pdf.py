"""
Serviço para geração de PDFs do sistema
"""
from io import BytesIO
from django.http import HttpResponse
from django.template.loader import render_to_string
from decimal import Decimal


def gerar_pdf_fechamento_anual(context):
    """
    Gera PDF do fechamento anual usando xhtml2pdf
    
    Args:
        context: Dicionário com dados do fechamento anual
        
    Returns:
        HttpResponse com PDF
    """
    try:
        from xhtml2pdf import pisa
        
        html_content = render_to_string('fechamento_anual_pdf.html', context)
        
        result = BytesIO()
        pdf = pisa.pisaDocument(
            BytesIO(html_content.encode("UTF-8")), 
            result,
            encoding='UTF-8'
        )
        
        if not pdf.err:
            response = HttpResponse(result.getvalue(), content_type='application/pdf')
            ano = context.get('ano_selecionado', 'todos')
            response['Content-Disposition'] = f'inline; filename="fechamento_anual_{ano}.pdf"'
            return response
        else:
            raise Exception(f"Erro ao gerar PDF: {pdf.err}")
            
    except ImportError:
        # Fallback: retornar HTML se xhtml2pdf não estiver instalado
        # Instale com: pip install xhtml2pdf
        html_content = render_to_string('fechamento_anual_pdf.html', context)
        response = HttpResponse(html_content, content_type='text/html')
        response['Content-Disposition'] = 'inline; filename="fechamento_anual.html"'
        return response
    except Exception as e:
        raise Exception(f"Erro ao gerar PDF: {str(e)}")


def formatar_moeda_br(valor):
    """
    Formata valor decimal para formato brasileiro de moeda
    
    Args:
        valor: Decimal ou float
        
    Returns:
        String formatada como R$ X.XXX,XX
    """
    if valor is None:
        return "R$ 0,00"
    
    if isinstance(valor, (int, float)):
        valor = Decimal(str(valor))
    
    valor_str = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {valor_str}"
