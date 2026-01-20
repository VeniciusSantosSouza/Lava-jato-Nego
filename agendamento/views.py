from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import get_user_model, authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse, HttpResponseBadRequest
from django.db.models import Sum, Case, When, IntegerField, Count, Q
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape
from django.urls import resolve, NoReverseMatch
from django.core.cache import cache
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from datetime import date, timedelta, datetime
from decimal import Decimal, InvalidOperation
from collections import defaultdict
from .models import Cliente, Agendamento, EntradaManual, FechamentoAnual
from .forms import CriarUsuarioForm
from .services.pdf import gerar_pdf_fechamento_anual

User = get_user_model()


def is_admin(user):
    return user.is_authenticated and user.is_superuser


def is_staff(user):
    return user.is_authenticated and user.is_staff


@login_required
def agendamento(request):
    if request.method == 'POST':
        # Sanitizar e validar inputs
        nome_cliente = escape(request.POST.get('nome_cliente', '').strip()[:100])
        whatsapp = escape(request.POST.get('whatsapp', '').strip()[:100])
        valor_lavagem_str = request.POST.get('valor_Lavagem', '').strip()
        datetime_local = request.POST.get('data_agendamento', '').strip()

        # Validação de campos obrigatórios
        if not nome_cliente or not valor_lavagem_str or not datetime_local:
            messages.error(request, 'Por favor, preencha todos os campos obrigatórios.')
            return render(request, 'agendamento.html', {'pagina_ativa': 'agendar'})

        # Validação de data/hora
        try:
            if 'T' in datetime_local:
                data_agendamento = datetime.fromisoformat(datetime_local.replace('T', ' '))
            else:
                data_agendamento = datetime.strptime(datetime_local, '%Y-%m-%d %H:%M')
            
            # Converter para timezone aware se necessário
            if timezone.is_naive(data_agendamento):
                data_agendamento = timezone.make_aware(data_agendamento)
            
            # Validar que a data não é muito antiga ou muito futura
            agora = timezone.now()
            if data_agendamento < agora - timedelta(days=365):
                raise ValueError('Data muito antiga')
            if data_agendamento > agora + timedelta(days=365):
                raise ValueError('Data muito futura')
        except (ValueError, AttributeError):
            messages.error(request, 'Data e horário inválidos.')
            return render(request, 'agendamento.html', {'pagina_ativa': 'agendar'})

        # Validação de valor
        try:
            valor_lavagem = Decimal(valor_lavagem_str.replace(',', '.'))
            if valor_lavagem <= 0:
                raise ValueError('Valor deve ser maior que zero')
            if valor_lavagem > Decimal('999999.99'):
                raise ValueError('Valor muito alto')
        except (ValueError, InvalidOperation):
            messages.error(request, 'Valor da lavagem inválido. Selecione um valor válido.')
            return render(request, 'agendamento.html', {'pagina_ativa': 'agendar'})

        # Buscar ou criar cliente SEM atualizar dados existentes
        # Isso garante que agendamentos antigos não sejam afetados
        if whatsapp:
            # Com WhatsApp: buscar por WhatsApp (único)
            # Se o cliente já existe, usar o cliente existente (não atualizar nome)
            # Se não existe, criar novo cliente com o nome digitado
            cliente, created = Cliente.objects.get_or_create(
                whatsapp=whatsapp,
                defaults={'nome': nome_cliente}
            )
            # IMPORTANTE: Não atualizar o nome se o cliente já existia
            # Isso garante que agendamentos antigos mantenham o nome original
            # Cada agendamento novo usará o cliente existente com seu nome original
        else:
            # Sem WhatsApp: buscar por nome EXATO onde WhatsApp é NULL
            # Se encontrar cliente com nome exato, reutilizar (mas isso é raro sem WhatsApp)
            # Se não encontrar, criar novo cliente com o nome exato digitado
            # Isso garante que o nome digitado seja sempre salvo corretamente
            cliente = Cliente.objects.filter(
                nome=nome_cliente,
                whatsapp__isnull=True
            ).first()
            
            if not cliente:
                # Criar novo cliente com o nome exato digitado
                cliente = Cliente.objects.create(
                    nome=nome_cliente,
                    whatsapp=None
                )
            # Não atualizar o nome do cliente se já existe
            # O nome será armazenado no agendamento via nome_cliente_agendamento

        # Criar NOVO agendamento - sempre um novo registro com ID único
        # Armazenar o nome digitado no agendamento para manter independência
        novo_agendamento = Agendamento.objects.create(
            cliente=cliente,
            nome_cliente_agendamento=nome_cliente,  # Nome digitado no momento da criação
            valor_lavagem=valor_lavagem,
            data_agendamento=data_agendamento,
            status='agendado'  # Status padrão explícito
        )
        
        # Garantir que foi criado com ID único
        if not novo_agendamento.id:
            messages.error(request, 'Erro ao criar agendamento. Tente novamente.')
            return render(request, 'agendamento.html', {'pagina_ativa': 'agendar'})

        messages.success(request, f'Agendamento criado com sucesso para {escape(nome_cliente)}!')
        return redirect('agendamento')

    return render(request, 'agendamento.html', {'pagina_ativa': 'agendar'})


@login_required
def home(request):
    # Redireciona Staff não-superuser para agendamento
    if request.user.is_staff and not request.user.is_superuser:
        return redirect('agendamento')
    
    hoje = timezone.localdate()
    inicio_dia = timezone.make_aware(datetime.combine(hoje, datetime.min.time()))
    fim_dia = timezone.make_aware(datetime.combine(hoje, datetime.max.time()))

    agendamentos_hoje = Agendamento.objects.filter(
        status='agendado',
        data_agendamento__gte=inicio_dia,
        data_agendamento__lte=fim_dia
    ).count()

    lavagens_hoje = Agendamento.objects.filter(
        status='concluido',
        data_agendamento__gte=inicio_dia,
        data_agendamento__lte=fim_dia
    ).count()

    total_dia = Agendamento.objects.filter(
        status='concluido',
        data_agendamento__gte=inicio_dia,
        data_agendamento__lte=fim_dia
    ).aggregate(total=Sum('valor_lavagem'))['total'] or 0
    # Nota: Não filtra por excluido=False para preservar valores financeiros mesmo após exclusão lógica

    agendamentos = Agendamento.objects.filter(
        status='agendado',
        data_agendamento__gte=inicio_dia,
        data_agendamento__lte=fim_dia
    ).select_related('cliente').order_by('data_agendamento')[:5]

    return render(request, 'home.html', {
        'agendamentos': agendamentos,
        'agendamentos_hoje': agendamentos_hoje,
        'lavagens_hoje': lavagens_hoje,
        'total_dia': total_dia if total_dia else Decimal('0.00'),
        'pagina_ativa': 'home'
    })


@login_required
@user_passes_test(is_staff)
def todos_agendamentos(request):
    """
    Lista agendamentos ativos (não concluídos) do dia atual e futuros.
    Agendamentos concluídos não aparecem na lista principal para evitar poluição visual.
    """
    hoje = timezone.localdate()
    inicio_dia = timezone.make_aware(datetime.combine(hoje, datetime.min.time()))
    
    # Filtros opcionais via GET
    filtro_status = request.GET.get('status', '').strip()
    filtro_data = request.GET.get('data', '').strip()
    filtro_cliente = request.GET.get('cliente', '').strip()
    
    # Query base: apenas agendamentos ativos (não concluídos) do dia atual e futuros
    # Por padrão, exclui agendamentos concluídos para manter a lista limpa
    agendamentos_query = Agendamento.objects.filter(
        status__in=['agendado', 'cancelado'],  # Apenas status ativos
        data_agendamento__gte=inicio_dia  # Do dia atual em diante
    ).select_related('cliente')
    
    # Aplicar filtro de status se fornecido
    if filtro_status and filtro_status in ['agendado', 'cancelado']:
        agendamentos_query = agendamentos_query.filter(status=filtro_status)
    
    # Aplicar filtro de data se fornecido
    if filtro_data:
        try:
            data_filtro = date.fromisoformat(filtro_data)
            inicio_filtro = timezone.make_aware(datetime.combine(data_filtro, datetime.min.time()))
            fim_filtro = timezone.make_aware(datetime.combine(data_filtro, datetime.max.time()))
            agendamentos_query = agendamentos_query.filter(
                data_agendamento__gte=inicio_filtro,
                data_agendamento__lte=fim_filtro
            )
        except ValueError:
            # Data inválida, ignora o filtro
            pass
    
    # Aplicar filtro de cliente se fornecido (busca por nome)
    if filtro_cliente:
        # Limitar tamanho do filtro para evitar queries muito longas
        # e sanitizar entrada para segurança
        if len(filtro_cliente) <= 100:
            # Remover caracteres especiais perigosos e espaços extras
            filtro_cliente_limpo = filtro_cliente.strip()[:100]
            if filtro_cliente_limpo:
                agendamentos_query = agendamentos_query.filter(
                    cliente__nome__icontains=filtro_cliente_limpo
                )
    
    # Ordenar por data e hora (mais próximos primeiro), depois por ID para garantir ordem consistente
    agendamentos_list = agendamentos_query.order_by('data_agendamento', 'id')
    
    # Avaliar o QuerySet para garantir que todos os dados estão carregados
    # e cada registro é independente (usar list() para forçar avaliação imediata)
    # Isso garante que select_related('cliente') foi executado e os dados estão disponíveis
    # antes de passar para o template, evitando problemas de lazy evaluation
    agendamentos_list = list(agendamentos_list)

    return render(request, 'gereciamento.html', {
        'agendamentos': agendamentos_list,
        'hoje': hoje,
        'pagina_ativa': 'agendamentos',
        'filtro_status': filtro_status,
        'filtro_data': filtro_data,
        'filtro_cliente': filtro_cliente
    })


@login_required
@user_passes_test(is_staff)
def editar_agendamento(request, agendamento_id):
    try:
        agendamento = Agendamento.objects.get(id=agendamento_id)
    except Agendamento.DoesNotExist:
        messages.error(request, 'Agendamento não encontrado.')
        return redirect('todos_agendamentos')

    if request.method == 'POST':
        # Validar que estamos editando o agendamento correto (validação adicional de segurança)
        agendamento_id_post = request.POST.get('agendamento_id')
        if agendamento_id_post:
            try:
                if int(agendamento_id_post) != agendamento.id:
                    messages.error(request, 'Erro: ID do agendamento não corresponde.')
                    return redirect('todos_agendamentos')
            except (ValueError, TypeError):
                # Se o ID não for válido, ignorar (a URL já valida)
                pass
        
        datetime_local = request.POST.get('data_agendamento', '').strip()
        status = request.POST.get('status', '').strip()
        
        # Campos que serão atualizados (usar update_fields para segurança)
        campos_para_atualizar = []

        if datetime_local:
            try:
                dt_naive = datetime.fromisoformat(datetime_local.replace('T', ' '))
                nova_data = timezone.make_aware(dt_naive) if timezone.is_naive(dt_naive) else dt_naive
                agendamento.data_agendamento = nova_data
                campos_para_atualizar.append('data_agendamento')
            except ValueError:
                messages.error(request, 'Data e horário inválidos.')
                return render(request, 'editar_agendamento.html', {'agendamento': agendamento, 'pagina_ativa': 'agendamentos'})
        
        if status:
            # Validar que o status é um valor permitido
            if status in ['agendado', 'concluido', 'cancelado']:
                agendamento.status = status
                campos_para_atualizar.append('status')
        
        # Salvar apenas se houver campos para atualizar
        if campos_para_atualizar:
            # Sempre incluir data_atualizacao (campo auto)
            campos_para_atualizar.append('data_atualizacao')
            agendamento.save(update_fields=campos_para_atualizar)
            messages.success(request, 'Agendamento atualizado com sucesso!')
        else:
            messages.info(request, 'Nenhuma alteração foi feita.')

        return redirect('todos_agendamentos')

    return render(request, 'editar_agendamento.html', {'agendamento': agendamento, 'pagina_ativa': 'agendamentos'})


@login_required
@user_passes_test(is_staff)
def finalizar_agendamento(request, agendamento_id):
    try:
        agendamento = Agendamento.objects.get(id=agendamento_id)
        
        # Validações de segurança
        # Não permitir finalizar agendamentos já concluídos
        if agendamento.status == 'concluido':
            messages.error(request, 'Este agendamento já foi finalizado.')
            return redirect('todos_agendamentos')
        
        # Não permitir finalizar agendamentos de dias futuros
        # Apenas agendamentos do dia atual podem ser finalizados
        if not agendamento.is_hoje():
            messages.error(request, 'Apenas agendamentos do dia atual podem ser finalizados.')
            return redirect('todos_agendamentos')
        
        agendamento.status = 'concluido'
        agendamento.save(update_fields=['status', 'data_atualizacao'])
        messages.success(request, 'Agendamento finalizado com sucesso!')
    except Agendamento.DoesNotExist:
        messages.error(request, 'Agendamento não encontrado.')
    except Exception as e:
        messages.error(request, f'Erro ao finalizar agendamento: {str(e)}')

    return redirect('todos_agendamentos')


@login_required
@user_passes_test(is_admin)
def excluir_agendamento(request, agendamento_id):
    try:
        agendamento = Agendamento.objects.get(id=agendamento_id)
        cliente_nome = agendamento.get_nome_display()
        agendamento.delete()
        messages.success(request, f'Agendamento de {cliente_nome} excluído com sucesso!')
    except Agendamento.DoesNotExist:
        messages.error(request, 'Agendamento não encontrado.')
    except Exception as e:
        messages.error(request, f'Erro ao excluir agendamento: {str(e)}')

    return redirect('todos_agendamentos')


@login_required
@user_passes_test(is_staff)
def estatisticas_por_data(request):
    data_str = request.GET.get('data', '').strip()
    if not data_str:
        return JsonResponse({'error': 'Data não fornecida'}, status=400)

    # Validar formato e tamanho
    if len(data_str) > 10:
        return JsonResponse({'error': 'Data inválida'}, status=400)

    try:
        data_selecionada = date.fromisoformat(data_str)
        # Validar que a data não é muito antiga ou futura
        if data_selecionada < date(2000, 1, 1) or data_selecionada > date(2100, 12, 31):
            return JsonResponse({'error': 'Data fora do intervalo válido'}, status=400)
    except ValueError:
        return JsonResponse({'error': 'Data inválida'}, status=400)

    dias_ate_domingo = (data_selecionada.weekday() + 1) % 7
    inicio_semana = data_selecionada - timedelta(days=dias_ate_domingo)
    inicio_mes = date(data_selecionada.year, data_selecionada.month, 1)
    inicio_ano = date(data_selecionada.year, 1, 1)

    def contagem(status, inicio, fim):
        inicio_dt = timezone.make_aware(datetime.combine(inicio, datetime.min.time()))
        fim_dt = timezone.make_aware(datetime.combine(fim, datetime.max.time()))
        return Agendamento.objects.filter(
            status=status,
            data_agendamento__gte=inicio_dt,
            data_agendamento__lte=fim_dt
        ).count()

    return JsonResponse({
        'hoje_lavados': contagem('concluido', data_selecionada, data_selecionada),
        'semana_lavados': contagem('concluido', inicio_semana, data_selecionada),
        'mes_lavados': contagem('concluido', inicio_mes, data_selecionada),
        'ano_lavados': contagem('concluido', inicio_ano, data_selecionada),
        'hoje_agendados': contagem('agendado', data_selecionada, data_selecionada),
        'semana_agendados': contagem('agendado', inicio_semana, data_selecionada),
        'mes_agendados': contagem('agendado', inicio_mes, data_selecionada),
        'ano_agendados': contagem('agendado', inicio_ano, data_selecionada),
    })


@login_required
@user_passes_test(is_staff)
def financeiro(request):
    hoje = date.today()
    mes_filtro = request.GET.get('mes', None)
    ano_filtro = request.GET.get('ano', None)

    try:
        mes_selecionado = int(mes_filtro) if mes_filtro else hoje.month
        ano_selecionado = int(ano_filtro) if ano_filtro else hoje.year
        
        # Validar valores
        if mes_selecionado < 1 or mes_selecionado > 12:
            mes_selecionado = hoje.month
        if ano_selecionado < 2000 or ano_selecionado > 2100:
            ano_selecionado = hoje.year
            
        inicio_mes = date(ano_selecionado, mes_selecionado, 1)
        if mes_selecionado == 12:
            fim_mes = date(ano_selecionado, 12, 31)
        else:
            fim_mes = date(ano_selecionado, mes_selecionado + 1, 1) - timedelta(days=1)
    except (ValueError, TypeError):
        mes_selecionado = hoje.month
        ano_selecionado = hoje.year
        inicio_mes = date(hoje.year, hoje.month, 1)
        fim_mes = date(hoje.year, hoje.month + 1, 1) - timedelta(days=1)

    inicio_mes_dt = timezone.make_aware(datetime.combine(inicio_mes, datetime.min.time()))
    fim_mes_dt = timezone.make_aware(datetime.combine(fim_mes, datetime.max.time()))

    # Calcular totais do período selecionado (mês/ano)
    # Nota: Não filtra por excluido=False para preservar valores financeiros mesmo após exclusão lógica
    total_faturado = Agendamento.objects.filter(
        status='concluido',
        data_agendamento__gte=inicio_mes_dt,
        data_agendamento__lte=fim_mes_dt
    ).aggregate(total=Sum('valor_lavagem'))['total'] or 0

    quantidade_servicos = Agendamento.objects.filter(
        status='concluido',
        data_agendamento__gte=inicio_mes_dt,
        data_agendamento__lte=fim_mes_dt
    ).count()

    total_prefeitura = EntradaManual.objects.filter(
        tipo='PREFEITURA'
    ).aggregate(total=Sum('valor'))['total'] or 0

    total_troca_oleo = EntradaManual.objects.filter(
        tipo='TROCA_OLEO'
    ).aggregate(total=Sum('valor'))['total'] or 0

    agendamentos_concluidos = Agendamento.objects.filter(status='concluido')
    anos_unicos = set()
    for agendamento in agendamentos_concluidos:
        anos_unicos.add(agendamento.data_agendamento.year)
    
    anos_disponiveis = sorted(list(anos_unicos), reverse=True) if anos_unicos else [hoje.year]

    ano_atual = hoje.year
    
    primeiro_fechamento = FechamentoAnual.objects.order_by('ano').first()
    primeiro_agendamento = Agendamento.objects.order_by('data_agendamento').first()
    
    ano_inicial = 2026
    
    if primeiro_fechamento:
        ano_inicial = min(ano_inicial, primeiro_fechamento.ano)
    
    if primeiro_agendamento:
        ano_agendamento = primeiro_agendamento.data_agendamento.year
        ano_inicial = min(ano_inicial, ano_agendamento)
    
    anos_finalizacao = list(range(ano_inicial, ano_atual + 1))
    anos_finalizacao = sorted(anos_finalizacao, reverse=True)

    meses_nomes = [
        'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
        'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'
    ]

    return render(request, 'financeiro.html', {
        'total_faturado': total_faturado if total_faturado else Decimal('0.00'),
        'quantidade_servicos': quantidade_servicos,
        'total_prefeitura': total_prefeitura if total_prefeitura else Decimal('0.00'),
        'total_troca_oleo': total_troca_oleo if total_troca_oleo else Decimal('0.00'),
        'mes_selecionado': mes_selecionado,
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_disponiveis,
        'anos_finalizacao': anos_finalizacao,
        'ano_atual': ano_atual,
        'hoje': hoje,
        'mes_nome': meses_nomes[mes_selecionado - 1],
        'pagina_ativa': 'financeiro'
    })


@login_required
@user_passes_test(is_staff)
def incluir_entrada_manual(request):
    if request.method == 'POST':
        tipo = request.POST.get('tipo', '').strip()
        valor_str = request.POST.get('valor', '').strip()

        if not tipo or not valor_str:
            messages.error(request, 'Por favor, preencha todos os campos.')
            return redirect('financeiro')

        # Validar tipo (whitelist)
        if tipo not in ['PREFEITURA', 'TROCA_OLEO']:
            messages.error(request, 'Tipo inválido.')
            return redirect('financeiro')

        try:
            valor = Decimal(valor_str.replace(',', '.'))
            if valor <= 0:
                raise ValueError('Valor deve ser maior que zero')
            if valor > Decimal('999999999.99'):
                raise ValueError('Valor muito alto')
        except (ValueError, InvalidOperation):
            messages.error(request, 'Valor inválido.')
            return redirect('financeiro')

        EntradaManual.objects.create(tipo=tipo, valor=valor)
        tipo_nome = 'Prefeitura' if tipo == 'PREFEITURA' else 'Troca de Óleo'
        messages.success(request, f'Valor de {tipo_nome} incluído com sucesso!')
        return redirect('financeiro')

    return redirect('financeiro')


@login_required
@user_passes_test(is_staff)
def finalizar_ano(request):
    if request.method == 'POST':
        try:
            ano_selecionado_str = request.POST.get('ano_finalizacao', '').strip()
            
            if not ano_selecionado_str:
                messages.error(request, 'Por favor, selecione um ano para finalizar.')
                return redirect('financeiro')
            
            # Validar tamanho do input
            if len(ano_selecionado_str) > 4:
                messages.error(request, 'Ano inválido.')
                return redirect('financeiro')
            
            try:
                ano_selecionado = int(ano_selecionado_str)
                if ano_selecionado < 2000 or ano_selecionado > 2100:
                    raise ValueError('Ano inválido')
            except (ValueError, TypeError):
                messages.error(request, 'Ano inválido. Por favor, selecione um ano válido.')
                return redirect('financeiro')
            
            with transaction.atomic():
                total_prefeitura = EntradaManual.objects.filter(
                    tipo='PREFEITURA'
                ).aggregate(total=Sum('valor'))['total'] or 0
                
                total_troca_oleo = EntradaManual.objects.filter(
                    tipo='TROCA_OLEO'
                ).aggregate(total=Sum('valor'))['total'] or 0
                
                inicio_ano = timezone.make_aware(datetime.combine(date(ano_selecionado, 1, 1), datetime.min.time()))
                fim_ano = timezone.make_aware(datetime.combine(date(ano_selecionado, 12, 31), datetime.max.time()))
                
                # Nota: Não filtra por excluido=False para preservar valores financeiros mesmo após exclusão lógica
                total_lavagens = Agendamento.objects.filter(
                    status='concluido',
                    data_agendamento__gte=inicio_ano,
                    data_agendamento__lte=fim_ano
                ).count()
                
                if total_prefeitura == 0 and total_troca_oleo == 0:
                    messages.warning(request, 'Não há valores para finalizar.')
                    return redirect('financeiro')
                
                fechamento, created = FechamentoAnual.objects.get_or_create(
                    ano=ano_selecionado,
                    defaults={
                        'total_prefeitura': Decimal(str(total_prefeitura)),
                        'total_troca_oleo': Decimal(str(total_troca_oleo)),
                        'total_lavagens': total_lavagens,
                        'data_fechamento': timezone.now()
                    }
                )
                
                if not created:
                    fechamento.total_prefeitura = Decimal(str(total_prefeitura))
                    fechamento.total_troca_oleo = Decimal(str(total_troca_oleo))
                    fechamento.total_lavagens = total_lavagens
                    fechamento.data_fechamento = timezone.now()
                    fechamento.save()
                
                EntradaManual.objects.all().delete()
                
                messages.success(request, f'Ano {ano_selecionado} finalizado com sucesso! Valores zerados para novo ciclo.')
                return redirect('financeiro')
                
        except Exception as e:
            # Não expor detalhes do erro
            messages.error(request, 'Erro ao finalizar ano. Tente novamente.')
            return redirect('financeiro')
    
    return redirect('financeiro')


@login_required
@user_passes_test(is_staff)
def fechamento_anual(request):
    ano_filtro = request.GET.get('ano', None)
    
    fechamentos_query = FechamentoAnual.objects.all()
    
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
            # Validar intervalo
            if 2000 <= ano_selecionado <= 2100:
                fechamentos_query = fechamentos_query.filter(ano=ano_selecionado)
            else:
                ano_selecionado = None
        except (ValueError, TypeError):
            ano_selecionado = None
    else:
        ano_selecionado = None
    
    fechamentos = fechamentos_query.order_by('-ano')
    
    for fechamento in fechamentos:
        # Calcular valor total das lavagens concluídas do ano
        inicio_ano = timezone.make_aware(datetime.combine(date(fechamento.ano, 1, 1), datetime.min.time()))
        fim_ano = timezone.make_aware(datetime.combine(date(fechamento.ano, 12, 31), datetime.max.time()))
        
        # Nota: Não filtra por excluido=False para preservar valores financeiros mesmo após exclusão lógica
        valor_total_lavagens = Agendamento.objects.filter(
            status='concluido',
            data_agendamento__gte=inicio_ano,
            data_agendamento__lte=fim_ano
        ).aggregate(total=Sum('valor_lavagem'))['total'] or Decimal('0.00')
        
        # Atribuir valor total das lavagens
        fechamento.valor_total_lavagens = Decimal(str(valor_total_lavagens))
        
        # Total Geral do Ano = prefeitura + troca de óleo + valor das lavagens
        fechamento.total_geral = fechamento.total_prefeitura + fechamento.total_troca_oleo + fechamento.valor_total_lavagens
    
    anos_disponiveis = FechamentoAnual.objects.values_list('ano', flat=True).distinct().order_by('-ano')
    
    return render(request, 'fechamento_anual.html', {
        'fechamentos': fechamentos,
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_disponiveis,
        'pagina_ativa': 'financeiro'
    })


@login_required
@user_passes_test(is_staff)
def fechamento_anual_pdf(request):
    """
    Gera PDF do fechamento anual com os mesmos filtros da view principal
    """
    ano_filtro = request.GET.get('ano', None)
    
    fechamentos_query = FechamentoAnual.objects.all()
    
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
            # Validar intervalo
            if 2000 <= ano_selecionado <= 2100:
                fechamentos_query = fechamentos_query.filter(ano=ano_selecionado)
            else:
                ano_selecionado = None
        except (ValueError, TypeError):
            ano_selecionado = None
    else:
        ano_selecionado = None
    
    fechamentos = fechamentos_query.order_by('-ano')
    
    for fechamento in fechamentos:
        # Calcular valor total das lavagens concluídas do ano
        inicio_ano = timezone.make_aware(datetime.combine(date(fechamento.ano, 1, 1), datetime.min.time()))
        fim_ano = timezone.make_aware(datetime.combine(date(fechamento.ano, 12, 31), datetime.max.time()))
        
        # Nota: Não filtra por excluido=False para preservar valores financeiros mesmo após exclusão lógica
        valor_total_lavagens = Agendamento.objects.filter(
            status='concluido',
            data_agendamento__gte=inicio_ano,
            data_agendamento__lte=fim_ano
        ).aggregate(total=Sum('valor_lavagem'))['total'] or Decimal('0.00')
        
        # Atribuir valor total das lavagens
        fechamento.valor_total_lavagens = Decimal(str(valor_total_lavagens))
        
        # Total Geral do Ano = prefeitura + troca de óleo + valor das lavagens
        fechamento.total_geral = fechamento.total_prefeitura + fechamento.total_troca_oleo + fechamento.valor_total_lavagens
    
    context = {
        'fechamentos': fechamentos,
        'ano_selecionado': ano_selecionado,
        'data_geracao': timezone.now()
    }
    
    try:
        return gerar_pdf_fechamento_anual(context)
    except Exception as e:
        messages.error(request, f'Erro ao gerar PDF: {str(e)}')
        return redirect('fechamento_anual')


@login_required
def calendario(request):
    # Redireciona Staff não-superuser
    if request.user.is_staff and not request.user.is_superuser:
        return redirect('agendamento')
    
    hoje = timezone.localdate()
    mes_filtro = request.GET.get('mes', None)
    ano_filtro = request.GET.get('ano', None)
    
    # Ano padrão: 2026 ou o ano atual, o que for maior
    ano_padrao = max(2026, hoje.year)
    
    try:
        mes_selecionado = int(mes_filtro) if mes_filtro else hoje.month
        ano_selecionado = int(ano_filtro) if ano_filtro else ano_padrao
        
        # Validar valores
        if mes_selecionado < 1 or mes_selecionado > 12:
            mes_selecionado = hoje.month
        if ano_selecionado < 2026 or ano_selecionado > 2100:
            ano_selecionado = ano_padrao
    except (ValueError, TypeError):
        mes_selecionado = hoje.month
        ano_selecionado = ano_padrao
    
    primeiro_dia = date(ano_selecionado, mes_selecionado, 1)
    if mes_selecionado == 12:
        ultimo_dia = date(ano_selecionado, 12, 31)
    else:
        ultimo_dia = date(ano_selecionado, mes_selecionado + 1, 1) - timedelta(days=1)
    
    inicio_mes_dt = timezone.make_aware(datetime.combine(primeiro_dia, datetime.min.time()))
    fim_mes_dt = timezone.make_aware(datetime.combine(ultimo_dia, datetime.max.time()))
    
    agendamentos_mes = Agendamento.objects.filter(
        data_agendamento__gte=inicio_mes_dt,
        data_agendamento__lte=fim_mes_dt
    ).select_related('cliente')
    
    agendamentos_por_data = defaultdict(int)
    for agendamento in agendamentos_mes:
        data_agendamento_local = timezone.localtime(agendamento.data_agendamento).date()
        agendamentos_por_data[data_agendamento_local.isoformat()] += 1
    
    primeiro_dia_semana = (primeiro_dia.weekday() + 1) % 7
    
    dias_calendario = []
    for i in range(primeiro_dia_semana):
        dias_calendario.append(None)
    
    for dia in range(1, ultimo_dia.day + 1):
        data_atual = date(ano_selecionado, mes_selecionado, dia)
        data_iso = data_atual.isoformat()
        quantidade = agendamentos_por_data.get(data_iso, 0)
        dias_calendario.append({
            'dia': dia,
            'data': data_iso,
            'quantidade': quantidade,
            'eh_hoje': data_iso == hoje.isoformat()
        })
    
    total_celulas = len(dias_calendario)
    celulas_restantes = 42 - total_celulas
    for i in range(celulas_restantes):
        dias_calendario.append(None)
    
    meses_nomes = [
        'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
        'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'
    ]
    
    return render(request, 'calendario.html', {
        'ano_selecionado': ano_selecionado,
        'mes_selecionado': mes_selecionado,
        'mes_nome': meses_nomes[mes_selecionado - 1],
        'dias_calendario': dias_calendario,
        'pagina_ativa': 'calendario'
    })


@login_required
def agendamentos_por_data(request):
    data_str = request.GET.get('data', '').strip()
    
    if not data_str:
        return JsonResponse({'error': 'Data não fornecida'}, status=400)
    
    # Validar tamanho
    if len(data_str) > 10:
        return JsonResponse({'error': 'Data inválida'}, status=400)
    
    try:
        data_selecionada = date.fromisoformat(data_str)
        # Validar intervalo
        if data_selecionada < date(2000, 1, 1) or data_selecionada > date(2100, 12, 31):
            return JsonResponse({'error': 'Data fora do intervalo válido'}, status=400)
    except ValueError:
        return JsonResponse({'error': 'Data inválida'}, status=400)
    
    inicio_dia = timezone.make_aware(datetime.combine(data_selecionada, datetime.min.time()), timezone.get_current_timezone())
    fim_dia = timezone.make_aware(datetime.combine(data_selecionada, datetime.max.time()), timezone.get_current_timezone())
    
    agendamentos = Agendamento.objects.filter(
        data_agendamento__gte=inicio_dia,
        data_agendamento__lte=fim_dia
    ).select_related('cliente').order_by('data_agendamento')
    
    agendamentos_list = []
    for agendamento in agendamentos:
        data_agendamento_local = timezone.localtime(agendamento.data_agendamento)
        agendamentos_list.append({
            'id': agendamento.id,
            'cliente_nome': agendamento.get_nome_display(),
            'cliente_whatsapp': agendamento.cliente.whatsapp or 'Não informado',
            'horario': data_agendamento_local.strftime('%H:%M'),
            'valor': f"{agendamento.valor_lavagem:.2f}",
            'status': agendamento.status,
            'status_display': agendamento.get_status_display()
        })
    
    return JsonResponse({
        'data': data_selecionada.strftime('%d/%m/%Y'),
        'agendamentos': agendamentos_list
    })


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    
    # Proteção contra força bruta
    ip_address = request.META.get('REMOTE_ADDR', '')
    cache_key = f'login_attempts_{ip_address}'
    attempts = cache.get(cache_key, 0)
    
    if attempts >= 5:
        messages.error(request, 'Muitas tentativas de login. Tente novamente em alguns minutos.')
        return render(request, 'login.html', status=429)
    
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        
        # Validação básica
        if not username or not password:
            cache.set(cache_key, attempts + 1, 300)  # 5 minutos
            messages.error(request, 'Por favor, preencha todos os campos.')
            return render(request, 'login.html')
        
        # Limitar tamanho dos inputs
        if len(username) > 150 or len(password) > 128:
            cache.set(cache_key, attempts + 1, 300)
            messages.error(request, 'Dados inválidos.')
            return render(request, 'login.html')
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            # Login bem-sucedido - limpar tentativas
            cache.delete(cache_key)
            login(request, user)
            messages.success(request, f'Bem-vindo, {escape(user.username)}!')
            
            # Validar next_url para evitar open redirect
            next_url = request.GET.get('next', '')
            if next_url:
                # Verificar se é uma URL interna válida
                try:
                    resolve(next_url)
                    # Verificar se não começa com http:// ou https://
                    if not next_url.startswith(('http://', 'https://', '//')):
                        return redirect(next_url)
                except (NoReverseMatch, Exception):
                    pass
            
            # Redireciona Staff para agendamento, Superuser para home
            if user.is_staff and not user.is_superuser:
                return redirect('agendamento')
            return redirect('home')
        else:
            # Login falhou - incrementar tentativas
            cache.set(cache_key, attempts + 1, 300)
            messages.error(request, 'Usuário ou senha incorretos. Tente novamente.')
    
    return render(request, 'login.html')


@login_required
def logout_view(request):
    # Limpar sessão antes de fazer logout
    request.session.flush()
    logout(request)
    messages.success(request, 'Você foi deslogado com sucesso.')
    return redirect('login')


@login_required
@user_passes_test(is_admin)
def historico_agendamentos(request):
    """
    Página de histórico de agendamentos concluídos.
    Acessível APENAS para administradores (superuser).
    Bloqueia completamente usuários staff e comuns.
    """
    agendamentos_iniciais = Agendamento.objects.filter(
        status='concluido'
    ).select_related('cliente').order_by('-data_agendamento')[:50]
    
    return render(request, 'historico_agendamentos.html', {
        'pagina_ativa': 'historico',
        'agendamentos_iniciais': agendamentos_iniciais
    })


@login_required
@user_passes_test(is_admin)
def api_historico_agendamentos(request):
    """
    API para buscar histórico de agendamentos concluídos.
    Acessível APENAS para administradores (superuser).
    Lista todos os agendamentos com status='concluido'.
    """
    if request.method != 'GET':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    filtro_cliente = request.GET.get('cliente', '').strip()[:100]
    filtro_data = request.GET.get('data', '').strip()
    pagina = request.GET.get('page', '1')
    
    try:
        pagina = int(pagina)
        if pagina < 1:
            pagina = 1
    except (ValueError, TypeError):
        pagina = 1
    
    agendamentos_query = Agendamento.objects.filter(
        status='concluido'
    ).select_related('cliente')
    
    if filtro_data:
        try:
            data_filtro = date.fromisoformat(filtro_data)
            inicio_dia = timezone.make_aware(datetime.combine(data_filtro, datetime.min.time()), timezone.get_current_timezone())
            fim_dia = timezone.make_aware(datetime.combine(data_filtro, datetime.max.time()), timezone.get_current_timezone())
            agendamentos_query = agendamentos_query.filter(
                data_agendamento__gte=inicio_dia,
                data_agendamento__lte=fim_dia
            )
        except ValueError:
            pass
    
    if filtro_cliente:
        agendamentos_query = agendamentos_query.filter(
            cliente__nome__icontains=filtro_cliente
        )
    
    agendamentos_query = agendamentos_query.order_by('-data_agendamento')
    
    paginator = Paginator(agendamentos_query, 5)
    
    try:
        agendamentos_page = paginator.page(pagina)
    except PageNotAnInteger:
        agendamentos_page = paginator.page(1)
    except EmptyPage:
        agendamentos_page = paginator.page(paginator.num_pages)
    
    agendamentos_json = []
    for agendamento in agendamentos_page:
        data_agendamento_local = timezone.localtime(agendamento.data_agendamento)
        agendamentos_json.append({
            'id': agendamento.id,
            'cliente_nome': agendamento.get_nome_display(),
            'cliente_whatsapp': agendamento.cliente.whatsapp or 'Não informado',
            'valor_lavagem': str(agendamento.valor_lavagem),
            'data_agendamento': data_agendamento_local.strftime('%d/%m/%Y %H:%M'),
            'status': agendamento.status,
            'status_display': agendamento.get_status_display()
        })
    
    return JsonResponse({
        'agendamentos': agendamentos_json,
        'total': paginator.count,
        'pagina_atual': agendamentos_page.number,
        'total_paginas': paginator.num_pages,
        'tem_anterior': agendamentos_page.has_previous(),
        'tem_proxima': agendamentos_page.has_next(),
        'pagina_anterior': agendamentos_page.previous_page_number() if agendamentos_page.has_previous() else None,
        'pagina_proxima': agendamentos_page.next_page_number() if agendamentos_page.has_next() else None
    })


@login_required
@user_passes_test(is_admin)
def excluir_agendamento_historico(request, agendamento_id):
    """
    Exclui fisicamente um agendamento individual do histórico.
    Acessível APENAS para administradores (superuser).
    Remove o registro do banco de dados.
    
    Regras de validação:
    - Apenas status='concluido'
    - Data anterior ao mês atual
    - Não vinculado a fechamento anual
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    try:
        agendamento = Agendamento.objects.get(id=agendamento_id)
        
        if agendamento.status != 'concluido':
            return JsonResponse({'error': 'Apenas agendamentos concluídos podem ser excluídos do histórico'}, status=400)
        
        hoje = timezone.localdate()
        inicio_mes_atual = date(hoje.year, hoje.month, 1)
        inicio_mes_atual_dt = timezone.make_aware(datetime.combine(inicio_mes_atual, datetime.min.time()), timezone.get_current_timezone())
        
        data_agendamento_local = timezone.localtime(agendamento.data_agendamento)
        data_agendamento_date = data_agendamento_local.date()
        
        if data_agendamento_date >= inicio_mes_atual:
            return JsonResponse({'error': 'Apenas agendamentos de meses anteriores podem ser excluídos'}, status=400)
        
        ano_agendamento = data_agendamento_date.year
        if FechamentoAnual.objects.filter(ano=ano_agendamento).exists():
            return JsonResponse({'error': 'Não é possível excluir agendamentos de anos com fechamento anual realizado'}, status=400)
        
        cliente_nome = agendamento.get_nome_display()
        agendamento.delete()
        
        return JsonResponse({
            'success': True,
            'message': f'Agendamento de {escape(cliente_nome)} excluído do histórico com sucesso!'
        })
    except Agendamento.DoesNotExist:
        return JsonResponse({'error': 'Agendamento não encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'error': f'Erro ao excluir agendamento: {str(e)}'}, status=500)


@login_required
@user_passes_test(is_admin)
def excluir_todos_historico(request):
    """
    Exclui fisicamente todos os agendamentos do histórico.
    Acessível APENAS para administradores (superuser).
    Requer confirmação via POST.
    Remove os registros do banco de dados.
    
    Regras de validação:
    - Apenas status='concluido'
    - Data anterior ao mês atual
    - Não vinculados a fechamentos anuais
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    confirmacao = request.POST.get('confirmacao', '').strip()
    
    if confirmacao != 'CONFIRMAR':
        return JsonResponse({'error': 'Confirmação necessária para excluir todos os registros'}, status=400)
    
    try:
        hoje = timezone.localdate()
        inicio_mes_atual = date(hoje.year, hoje.month, 1)
        inicio_mes_atual_dt = timezone.make_aware(datetime.combine(inicio_mes_atual, datetime.min.time()), timezone.get_current_timezone())
        
        anos_com_fechamento = set(FechamentoAnual.objects.values_list('ano', flat=True))
        
        agendamentos_historicos = Agendamento.objects.filter(
            status='concluido',
            data_agendamento__lt=inicio_mes_atual_dt
        )
        
        if anos_com_fechamento:
            filtros_ano = Q()
            for ano in anos_com_fechamento:
                inicio_ano = timezone.make_aware(datetime.combine(date(ano, 1, 1), datetime.min.time()), timezone.get_current_timezone())
                fim_ano = timezone.make_aware(datetime.combine(date(ano, 12, 31), datetime.max.time()), timezone.get_current_timezone())
                filtros_ano |= Q(data_agendamento__gte=inicio_ano, data_agendamento__lte=fim_ano)
            
            if filtros_ano:
                agendamentos_historicos = agendamentos_historicos.exclude(filtros_ano)
        
        quantidade = agendamentos_historicos.count()
        
        if quantidade == 0:
            return JsonResponse({
                'success': True,
                'message': 'Nenhum agendamento histórico elegível para exclusão encontrado.',
                'quantidade': 0
            })
        
        agendamentos_historicos.delete()
        
        return JsonResponse({
            'success': True,
            'message': f'{quantidade} agendamento(s) histórico(s) excluído(s) do banco de dados com sucesso!',
            'quantidade': quantidade
        })
    except Exception as e:
        return JsonResponse({'error': 'Erro ao excluir agendamentos históricos'}, status=500)


@login_required
@user_passes_test(is_admin)
def configuracao(request):
    return render(request, 'configuracao.html', {
        'pagina_ativa': 'configuracao'
    })


@login_required
@user_passes_test(is_admin)
def criar_usuario(request):
    if request.method == 'POST':
        form = CriarUsuarioForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            email = form.cleaned_data['email']
            senha = form.cleaned_data['senha']
            is_staff = form.cleaned_data.get('is_staff', False)
            is_superuser = form.cleaned_data.get('is_superuser', False)

            try:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=senha,
                    is_staff=is_staff,
                    is_superuser=is_superuser
                )
                messages.success(request, f'Usuário {escape(username)} criado com sucesso!')
                return redirect('configuracao')
            except Exception as e:
                # Não expor detalhes do erro para evitar vazamento de informações
                messages.error(request, 'Erro ao criar usuário. Verifique os dados e tente novamente.')
    else:
        form = CriarUsuarioForm()

    return render(request, 'configuracao_criar_usuario.html', {
        'form': form,
        'pagina_ativa': 'configuracao'
    })


@login_required
@user_passes_test(is_admin)
def gerenciar_usuarios(request):
    usuarios = User.objects.all().order_by('-date_joined')
    
    # Adicionar informações sobre tipo de usuário
    usuarios_list = []
    for usuario in usuarios:
        tipo = 'Administrador' if usuario.is_superuser else ('Funcionário' if usuario.is_staff else 'Usuário')
        usuarios_list.append({
            'usuario': usuario,
            'tipo': tipo,
            'pode_excluir': usuario.id != request.user.id,  # Não pode excluir a si mesmo
            'pode_desativar': usuario.id != request.user.id,  # Não pode desativar a si mesmo
        })
    
    return render(request, 'gerenciar_usuarios.html', {
        'usuarios': usuarios_list,
        'pagina_ativa': 'configuracao'
    })


@login_required
@user_passes_test(is_admin)
def excluir_usuario(request, user_id):
    if request.method == 'POST':
        try:
            usuario = User.objects.get(id=user_id)
            
            # Não permitir auto-exclusão
            if usuario.id == request.user.id:
                messages.error(request, 'Você não pode excluir sua própria conta.')
                return redirect('gerenciar_usuarios')
            
            username = escape(usuario.username)
            usuario.delete()
            messages.success(request, f'Usuário {username} excluído com sucesso!')
        except User.DoesNotExist:
            messages.error(request, 'Usuário não encontrado.')
        except Exception as e:
            messages.error(request, 'Erro ao excluir usuário. Tente novamente.')
    
    return redirect('gerenciar_usuarios')


@login_required
@user_passes_test(is_admin)
def trocar_senha_usuario(request, user_id):
    if request.method == 'POST':
        try:
            usuario = User.objects.get(id=user_id)
            nova_senha = request.POST.get('nova_senha', '').strip()
            confirmar_senha = request.POST.get('confirmar_senha', '').strip()
            
            if not nova_senha or not confirmar_senha:
                messages.error(request, 'Por favor, preencha todos os campos.')
                return redirect('gerenciar_usuarios')
            
            if len(nova_senha) < 8:
                messages.error(request, 'A senha deve ter no mínimo 8 caracteres.')
                return redirect('gerenciar_usuarios')
            
            if nova_senha != confirmar_senha:
                messages.error(request, 'As senhas não coincidem.')
                return redirect('gerenciar_usuarios')
            
            if len(nova_senha) > 128:
                messages.error(request, 'Senha muito longa.')
                return redirect('gerenciar_usuarios')
            
            usuario.set_password(nova_senha)
            usuario.save()
            messages.success(request, f'Senha do usuário {escape(usuario.username)} alterada com sucesso!')
        except User.DoesNotExist:
            messages.error(request, 'Usuário não encontrado.')
        except Exception as e:
            messages.error(request, 'Erro ao alterar senha. Tente novamente.')
    
    return redirect('gerenciar_usuarios')


@login_required
@user_passes_test(is_admin)
def ativar_desativar_usuario(request, user_id):
    if request.method == 'POST':
        try:
            usuario = User.objects.get(id=user_id)
            
            # Não permitir auto-desativação
            if usuario.id == request.user.id:
                messages.error(request, 'Você não pode desativar sua própria conta.')
                return redirect('gerenciar_usuarios')
            
            usuario.is_active = not usuario.is_active
            usuario.save()
            
            acao = 'ativado' if usuario.is_active else 'desativado'
            messages.success(request, f'Usuário {escape(usuario.username)} {acao} com sucesso!')
        except User.DoesNotExist:
            messages.error(request, 'Usuário não encontrado.')
        except Exception as e:
            messages.error(request, 'Erro ao alterar status do usuário. Tente novamente.')
    
    return redirect('gerenciar_usuarios')
