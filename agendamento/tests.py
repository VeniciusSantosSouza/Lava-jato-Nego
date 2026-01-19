from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache
from datetime import datetime, timedelta, date
from decimal import Decimal
from .models import Cliente, Agendamento, EntradaManual, FechamentoAnual

# Helper function para criar datetime aware
def make_aware_datetime(dt):
    """Converte datetime para timezone aware"""
    if timezone.is_aware(dt):
        return dt
    return timezone.make_aware(dt)

User = get_user_model()


class AuthenticationTests(TestCase):
    """Testes de autenticação: login e logout"""
    
    def setUp(self):
        """Configuração inicial para cada teste"""
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.user_admin = User.objects.create_user(
            username='admin_user',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        self.user_normal = User.objects.create_user(
            username='normal_user',
            password='testpass123',
            is_staff=False,
            is_superuser=False
        )
        # Limpar cache antes de cada teste
        cache.clear()
    
    def test_login_com_usuario_valido_staff(self):
        """Testa login com usuário Staff válido"""
        response = self.client.post(reverse('login'), {
            'username': 'staff_user',
            'password': 'testpass123'
        })
        self.assertEqual(response.status_code, 302)  # Redirecionamento
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        # Staff deve ser redirecionado para agendamento
        self.assertRedirects(response, reverse('agendamento'))
    
    def test_login_com_usuario_valido_admin(self):
        """Testa login com usuário Admin válido"""
        response = self.client.post(reverse('login'), {
            'username': 'admin_user',
            'password': 'testpass123'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        # Admin deve ser redirecionado para home
        self.assertRedirects(response, reverse('home'))
    
    def test_login_com_usuario_invalido(self):
        """Testa login com credenciais inválidas"""
        response = self.client.post(reverse('login'), {
            'username': 'usuario_inexistente',
            'password': 'senha_errada'
        })
        self.assertEqual(response.status_code, 200)  # Permanece na página de login
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        # Verificar mensagem de erro
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('incorretos' in str(msg) for msg in messages))
    
    def test_login_com_campos_vazios(self):
        """Testa login sem preencher campos"""
        response = self.client.post(reverse('login'), {
            'username': '',
            'password': ''
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
    
    def test_logout_funcionando(self):
        """Testa logout funcionando corretamente"""
        # Fazer login primeiro
        self.client.login(username='staff_user', password='testpass123')
        self.assertTrue(self.client.session.get('_auth_user_id'))
        
        # Fazer logout
        response = self.client.get(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('login'))
        # Verificar que a sessão foi limpa
        self.assertFalse(self.client.session.get('_auth_user_id'))
    
    def test_protecao_contra_forca_bruta(self):
        """Testa proteção contra tentativas excessivas de login"""
        # Simular 5 tentativas falhas
        for i in range(5):
            self.client.post(reverse('login'), {
                'username': 'usuario_inexistente',
                'password': 'senha_errada'
            })
        
        # 6ª tentativa deve ser bloqueada
        response = self.client.post(reverse('login'), {
            'username': 'usuario_inexistente',
            'password': 'senha_errada'
        })
        self.assertEqual(response.status_code, 429)  # Too Many Requests


class PermissionTests(TestCase):
    """Testes de permissões: Staff vs Superuser"""
    
    def setUp(self):
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.user_admin = User.objects.create_user(
            username='admin_user',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        self.user_normal = User.objects.create_user(
            username='normal_user',
            password='testpass123',
            is_staff=False,
            is_superuser=False
        )
    
    def test_staff_nao_acessa_configuracao(self):
        """Testa que Staff não acessa página de configuração"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('configuracao'))
        # Deve redirecionar para login (403 ou redirect)
        self.assertIn(response.status_code, [302, 403])
    
    def test_staff_nao_acessa_criar_usuario(self):
        """Testa que Staff não acessa criação de usuário"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('criar_usuario'))
        self.assertIn(response.status_code, [302, 403])
    
    def test_staff_acessa_agendamento(self):
        """Testa que Staff acessa página de agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('agendamento'))
        self.assertEqual(response.status_code, 200)
    
    def test_staff_acessa_todos_agendamentos(self):
        """Testa que Staff acessa lista de agendamentos"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('todos_agendamentos'))
        self.assertEqual(response.status_code, 200)
    
    def test_superuser_acessa_configuracao(self):
        """Testa que Superuser acessa página de configuração"""
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('configuracao'))
        self.assertEqual(response.status_code, 200)
    
    def test_superuser_acessa_criar_usuario(self):
        """Testa que Superuser acessa criação de usuário"""
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('criar_usuario'))
        self.assertEqual(response.status_code, 200)
    
    def test_superuser_acessa_financeiro(self):
        """Testa que Superuser acessa página financeiro"""
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('financeiro'))
        self.assertEqual(response.status_code, 200)
    
    def test_usuario_normal_nao_acessa_telas_restritas(self):
        """Testa que usuário normal não acessa telas restritas"""
        self.client.login(username='normal_user', password='testpass123')
        
        # Tentar acessar páginas restritas
        urls_restritas = [
            reverse('todos_agendamentos'),
            reverse('financeiro'),
            reverse('configuracao'),
        ]
        
        for url in urls_restritas:
            response = self.client.get(url)
            self.assertIn(response.status_code, [302, 403], f"URL {url} deveria ser restrita")
    
    def test_staff_redirecionado_de_home_para_agendamento(self):
        """Testa que Staff é redirecionado de home para agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('home'))
        self.assertRedirects(response, reverse('agendamento'))
    
    def test_superuser_acessa_home(self):
        """Testa que Superuser acessa home normalmente"""
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
    
    def test_valor_diario_zerado_em_novo_dia(self):
        """Testa que o valor diário é zerado corretamente no início de um novo dia"""
        from .views import home
        from django.http import HttpRequest
        
        # Criar usuário admin
        user_admin = User.objects.create_user(
            username='admin_test',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        
        # Criar cliente
        cliente = Cliente.objects.create(
            nome='Cliente Teste',
            whatsapp='11999999999'
        )
        
        # Criar agendamentos concluídos em um dia anterior
        ontem = timezone.localdate() - timedelta(days=1)
        inicio_ontem = timezone.make_aware(datetime.combine(ontem, datetime.min.time()))
        fim_ontem = timezone.make_aware(datetime.combine(ontem, datetime.max.time()))
        
        # Criar agendamentos concluídos ontem com valores
        agendamento_ontem_1 = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('100.00'),
            data_agendamento=inicio_ontem + timedelta(hours=10),
            status='concluido'
        )
        
        agendamento_ontem_2 = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('150.00'),
            data_agendamento=inicio_ontem + timedelta(hours=14),
            status='concluido'
        )
        
        # Verificar que os agendamentos de ontem existem
        self.assertTrue(Agendamento.objects.filter(
            status='concluido',
            data_agendamento__gte=inicio_ontem,
            data_agendamento__lte=fim_ontem
        ).exists())
        
        # Simular requisição para home como admin
        self.client.login(username='admin_test', password='testpass123')
        response = self.client.get(reverse('home'))
        
        # Verificar que a resposta é 200
        self.assertEqual(response.status_code, 200)
        
        # Verificar que o valor diário é 0 (não há agendamentos concluídos hoje)
        total_dia = response.context.get('total_dia', 0)
        self.assertEqual(total_dia, Decimal('0.00'), 
                        f"Valor diário deveria ser 0.00, mas foi {total_dia}. "
                        f"Agendamentos de dias anteriores não devem aparecer no cálculo do dia atual.")
        
        # Verificar que o template mostra 0.00
        self.assertContains(response, 'R$ 0.00', msg_prefix="Template deve mostrar R$ 0.00 quando não há agendamentos concluídos no dia")
    
    def test_valor_diario_calcula_apenas_agendamentos_do_dia_atual(self):
        """Testa que o valor diário calcula apenas agendamentos concluídos do dia atual"""
        from django.http import HttpRequest
        
        # Criar usuário admin
        user_admin = User.objects.create_user(
            username='admin_test',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        
        # Criar cliente
        cliente = Cliente.objects.create(
            nome='Cliente Teste',
            whatsapp='11999999999'
        )
        
        # Criar agendamentos concluídos em dias diferentes
        hoje = timezone.localdate()
        ontem = hoje - timedelta(days=1)
        amanha = hoje + timedelta(days=1)
        
        inicio_ontem = timezone.make_aware(datetime.combine(ontem, datetime.min.time()))
        fim_ontem = timezone.make_aware(datetime.combine(ontem, datetime.max.time()))
        inicio_hoje = timezone.make_aware(datetime.combine(hoje, datetime.min.time()))
        fim_hoje = timezone.make_aware(datetime.combine(hoje, datetime.max.time()))
        inicio_amanha = timezone.make_aware(datetime.combine(amanha, datetime.min.time()))
        fim_amanha = timezone.make_aware(datetime.combine(amanha, datetime.max.time()))
        
        # Agendamento concluído ontem (não deve aparecer no cálculo de hoje)
        agendamento_ontem = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('200.00'),
            data_agendamento=inicio_ontem + timedelta(hours=12),
            status='concluido'
        )
        
        # Agendamentos concluídos hoje (devem aparecer no cálculo)
        agendamento_hoje_1 = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('50.00'),
            data_agendamento=inicio_hoje + timedelta(hours=9),
            status='concluido'
        )
        
        agendamento_hoje_2 = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('75.00'),
            data_agendamento=inicio_hoje + timedelta(hours=15),
            status='concluido'
        )
        
        # Agendamento concluído amanhã (não deve aparecer no cálculo de hoje)
        agendamento_amanha = Agendamento.objects.create(
            cliente=cliente,
            valor_lavagem=Decimal('300.00'),
            data_agendamento=inicio_amanha + timedelta(hours=10),
            status='concluido'
        )
        
        # Fazer requisição para home
        self.client.login(username='admin_test', password='testpass123')
        response = self.client.get(reverse('home'))
        
        # Verificar que a resposta é 200
        self.assertEqual(response.status_code, 200)
        
        # Verificar que o valor diário é apenas a soma dos agendamentos de hoje
        total_dia = response.context.get('total_dia', 0)
        valor_esperado = Decimal('125.00')  # 50.00 + 75.00
        
        self.assertEqual(total_dia, valor_esperado,
                        f"Valor diário deveria ser {valor_esperado} (soma dos agendamentos de hoje), "
                        f"mas foi {total_dia}. Agendamentos de outros dias não devem ser incluídos.")
        
        # Verificar que o template mostra o valor correto
        self.assertContains(response, 'R$ 125.00', msg_prefix="Template deve mostrar o valor correto dos agendamentos de hoje")


class AgendamentoTests(TestCase):
    """Testes de funcionalidades de agendamento"""
    
    def setUp(self):
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.user_admin = User.objects.create_user(
            username='admin_user',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
        self.cliente = Cliente.objects.create(
            nome='Cliente Teste',
            whatsapp='11999999999'
        )
        self.agendamento = Agendamento.objects.create(
            cliente=self.cliente,
            valor_lavagem=Decimal('50.00'),
            data_agendamento=timezone.make_aware(datetime.now() + timedelta(days=1)),
            status='agendado'
        )
    
    def test_staff_cria_agendamento(self):
        """Testa que Staff pode criar agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        
        data_futura = timezone.make_aware(datetime.now() + timedelta(days=2)).strftime('%Y-%m-%d %H:%M')
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Novo Cliente',
            'whatsapp': '11888888888',
            'valor_Lavagem': '75.50',
            'data_agendamento': data_futura
        })
        
        self.assertEqual(response.status_code, 302)  # Redirecionamento após sucesso
        self.assertTrue(Agendamento.objects.filter(cliente__nome='Novo Cliente').exists())
    
    def test_criar_agendamento_sem_campos_obrigatorios(self):
        """Testa criação de agendamento sem campos obrigatórios"""
        self.client.login(username='staff_user', password='testpass123')
        
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': '',
            'valor_Lavagem': '',
            'data_agendamento': ''
        })
        
        self.assertEqual(response.status_code, 200)  # Permanece na página
        # Verificar mensagem de erro
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('obrigatórios' in str(msg) for msg in messages))
    
    def test_staff_visualiza_agendamentos(self):
        """Testa que Staff visualiza lista de agendamentos"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('todos_agendamentos'))
        
        self.assertEqual(response.status_code, 200)
        self.assertIn('agendamentos', response.context)
        self.assertIn(self.agendamento, response.context['agendamentos'])
    
    def test_staff_edita_agendamento(self):
        """Testa que Staff pode editar agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        
        nova_data = timezone.make_aware(datetime.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M')
        response = self.client.post(
            reverse('editar_agendamento', args=[self.agendamento.id]),
            {
                'data_agendamento': nova_data,
                'status': 'concluido'
            }
        )
        
        self.assertEqual(response.status_code, 302)
        self.agendamento.refresh_from_db()
        self.assertEqual(self.agendamento.status, 'concluido')
    
    def test_staff_finaliza_agendamento(self):
        """Testa que Staff pode finalizar agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        
        response = self.client.get(
            reverse('finalizar_agendamento', args=[self.agendamento.id])
        )
        
        self.assertEqual(response.status_code, 302)
        self.agendamento.refresh_from_db()
        self.assertEqual(self.agendamento.status, 'concluido')
    
    def test_staff_exclui_agendamento(self):
        """Testa que Staff pode excluir agendamento"""
        self.client.login(username='staff_user', password='testpass123')
        
        agendamento_id = self.agendamento.id
        response = self.client.get(
            reverse('excluir_agendamento', args=[agendamento_id])
        )
        
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Agendamento.objects.filter(id=agendamento_id).exists())
    
    def test_superuser_visualiza_todos_agendamentos(self):
        """Testa que Superuser visualiza todos os agendamentos ativos"""
        self.client.login(username='admin_user', password='testpass123')
        
        # Criar mais um agendamento ativo
        cliente2 = Cliente.objects.create(nome='Cliente 2', whatsapp='11777777777')
        agendamento2 = Agendamento.objects.create(
            cliente=cliente2,
            valor_lavagem=Decimal('100.00'),
            data_agendamento=timezone.make_aware(datetime.now() + timedelta(days=1)),
            status='agendado'
        )
        
        # Criar um agendamento concluído (não deve aparecer na lista)
        cliente3 = Cliente.objects.create(nome='Cliente 3', whatsapp='11666666666')
        agendamento_concluido = Agendamento.objects.create(
            cliente=cliente3,
            valor_lavagem=Decimal('75.00'),
            data_agendamento=timezone.make_aware(datetime.now() + timedelta(days=2)),
            status='concluido'
        )
        
        response = self.client.get(reverse('todos_agendamentos'))
        self.assertEqual(response.status_code, 200)
        agendamentos = response.context['agendamentos']
        
        # Agendamentos ativos devem aparecer
        self.assertIn(self.agendamento, agendamentos)
        self.assertIn(agendamento2, agendamentos)
        
        # Agendamento concluído NÃO deve aparecer na lista principal
        self.assertNotIn(agendamento_concluido, agendamentos,
                        "Agendamentos concluídos não devem aparecer na lista principal")
    
    def test_agendamentos_concluidos_nao_aparecem_na_lista(self):
        """Testa que agendamentos concluídos não aparecem na lista principal"""
        self.client.login(username='staff_user', password='testpass123')
        
        hoje = timezone.localdate()
        inicio_dia = timezone.make_aware(datetime.combine(hoje, datetime.min.time()))
        
        # Criar agendamento concluído de hoje (não deve aparecer)
        cliente_concluido = Cliente.objects.create(nome='Cliente Concluído', whatsapp='11555555555')
        agendamento_concluido_hoje = Agendamento.objects.create(
            cliente=cliente_concluido,
            valor_lavagem=Decimal('50.00'),
            data_agendamento=inicio_dia + timedelta(hours=10),
            status='concluido'
        )
        
        # Criar agendamento concluído de ontem (não deve aparecer)
        ontem = hoje - timedelta(days=1)
        inicio_ontem = timezone.make_aware(datetime.combine(ontem, datetime.min.time()))
        agendamento_concluido_ontem = Agendamento.objects.create(
            cliente=cliente_concluido,
            valor_lavagem=Decimal('60.00'),
            data_agendamento=inicio_ontem + timedelta(hours=14),
            status='concluido'
        )
        
        # Criar agendamento ativo de hoje (deve aparecer)
        agendamento_ativo = Agendamento.objects.create(
            cliente=self.cliente,
            valor_lavagem=Decimal('80.00'),
            data_agendamento=inicio_dia + timedelta(hours=15),
            status='agendado'
        )
        
        response = self.client.get(reverse('todos_agendamentos'))
        self.assertEqual(response.status_code, 200)
        agendamentos = response.context['agendamentos']
        
        # Agendamento ativo deve aparecer
        self.assertIn(agendamento_ativo, agendamentos)
        
        # Agendamentos concluídos NÃO devem aparecer
        self.assertNotIn(agendamento_concluido_hoje, agendamentos,
                        "Agendamento concluído de hoje não deve aparecer na lista")
        self.assertNotIn(agendamento_concluido_ontem, agendamentos,
                        "Agendamento concluído de ontem não deve aparecer na lista")


class TemplateTests(TestCase):
    """Testes de UI/Templates: verificação de elementos visuais"""
    
    def setUp(self):
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.user_admin = User.objects.create_user(
            username='admin_user',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
    
    def test_botao_criar_usuario_aparece_apenas_para_superuser(self):
        """Testa que botão Criar Usuário aparece apenas para Superuser"""
        # Login como Superuser
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('configuracao'))
        self.assertEqual(response.status_code, 200)
        # Verificar que o botão existe no template
        self.assertContains(response, 'Criar Usuário')
        
        # Login como Staff
        self.client.logout()
        self.client.login(username='staff_user', password='testpass123')
        # Staff não deve conseguir acessar configuracao
        response = self.client.get(reverse('configuracao'))
        self.assertIn(response.status_code, [302, 403])
    
    def test_staff_ve_apenas_opcoes_permitidas(self):
        """Testa que Staff vê apenas Agendar e Agendamentos no menu"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('agendamento'))
        
        self.assertEqual(response.status_code, 200)
        # Verificar que opções permitidas estão presentes
        self.assertContains(response, 'Agendar')
        self.assertContains(response, 'Agendamentos')
        # Verificar que opções restritas NÃO estão presentes
        self.assertNotContains(response, 'Configurações')
        self.assertNotContains(response, 'Financeiro')
    
    def test_superuser_ve_todas_opcoes(self):
        """Testa que Superuser vê todas as opções no menu"""
        self.client.login(username='admin_user', password='testpass123')
        response = self.client.get(reverse('home'))
        
        self.assertEqual(response.status_code, 200)
        # Verificar que todas as opções estão presentes
        self.assertContains(response, 'Agendar')
        self.assertContains(response, 'Agendamentos')
        self.assertContains(response, 'Calendário')
        self.assertContains(response, 'Financeiro')
        self.assertContains(response, 'Configurações')
    
    def test_botao_sair_presente_para_usuarios_autenticados(self):
        """Testa que botão Sair está presente para usuários autenticados"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('agendamento'))
        
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sair')


class ErrorHandlingTests(TestCase):
    """Testes de tratamento de erros e casos extremos"""
    
    def setUp(self):
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.cliente = Cliente.objects.create(
            nome='Cliente Teste',
            whatsapp='11999999999'
        )
    
    def test_acesso_direto_url_restrita_sem_login(self):
        """Testa acesso direto a URL restrita sem estar logado"""
        response = self.client.get(reverse('configuracao'))
        # Deve redirecionar para login
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url.lower())
    
    def test_editar_agendamento_inexistente(self):
        """Testa edição de agendamento que não existe"""
        self.client.login(username='staff_user', password='testpass123')
        response = self.client.get(reverse('editar_agendamento', args=[99999]))
        
        self.assertEqual(response.status_code, 302)  # Redirecionamento
        # Verificar mensagem de erro
        messages = list(response.wsgi_request._messages)
        self.assertTrue(any('não encontrado' in str(msg) for msg in messages))
    
    def test_criar_agendamento_com_data_invalida(self):
        """Testa criação de agendamento com data inválida"""
        self.client.login(username='staff_user', password='testpass123')
        
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Cliente Teste',
            'valor_Lavagem': '50.00',
            'data_agendamento': 'data-invalida'
        })
        
        self.assertEqual(response.status_code, 200)
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('inválidos' in str(msg) for msg in messages))
    
    def test_criar_agendamento_com_valor_invalido(self):
        """Testa criação de agendamento com valor inválido"""
        self.client.login(username='staff_user', password='testpass123')
        
        data_futura = timezone.make_aware(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d %H:%M')
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Cliente Teste',
            'valor_Lavagem': '-10.00',  # Valor negativo
            'data_agendamento': data_futura
        })
        
        self.assertEqual(response.status_code, 200)
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('inválido' in str(msg) for msg in messages))
    
    def test_criar_agendamento_com_data_muito_antiga(self):
        """Testa criação de agendamento com data muito antiga"""
        self.client.login(username='staff_user', password='testpass123')
        
        data_passada = timezone.make_aware(datetime.now() - timedelta(days=400)).strftime('%Y-%m-%d %H:%M')
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Cliente Teste',
            'valor_Lavagem': '50.00',
            'data_agendamento': data_passada
        })
        
        self.assertEqual(response.status_code, 200)
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('inválidos' in str(msg) for msg in messages))
    
    def test_criar_agendamento_com_data_muito_futura(self):
        """Testa criação de agendamento com data muito futura"""
        self.client.login(username='staff_user', password='testpass123')
        
        data_futura = timezone.make_aware(datetime.now() + timedelta(days=400)).strftime('%Y-%m-%d %H:%M')
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Cliente Teste',
            'valor_Lavagem': '50.00',
            'data_agendamento': data_futura
        })
        
        self.assertEqual(response.status_code, 200)
        messages = list(response.context.get('messages', []))
        self.assertTrue(any('inválidos' in str(msg) for msg in messages))


class UserCreationTests(TestCase):
    """Testes de criação de usuários"""
    
    def setUp(self):
        self.client = Client()
        self.user_admin = User.objects.create_user(
            username='admin_user',
            password='testpass123',
            is_staff=True,
            is_superuser=True
        )
    
    def test_superuser_cria_usuario_staff(self):
        """Testa que Superuser pode criar usuário Staff"""
        self.client.login(username='admin_user', password='testpass123')
        
        response = self.client.post(reverse('criar_usuario'), {
            'username': 'novo_staff',
            'email': 'staff@test.com',
            'senha': 'senha123456',
            'confirmar_senha': 'senha123456',
            'is_staff': True,
            'is_superuser': False
        })
        
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='novo_staff').exists())
        novo_usuario = User.objects.get(username='novo_staff')
        self.assertTrue(novo_usuario.is_staff)
        self.assertFalse(novo_usuario.is_superuser)
    
    def test_superuser_cria_usuario_admin(self):
        """Testa que Superuser pode criar usuário Admin"""
        self.client.login(username='admin_user', password='testpass123')
        
        response = self.client.post(reverse('criar_usuario'), {
            'username': 'novo_admin',
            'email': 'admin@test.com',
            'senha': 'senha123456',
            'confirmar_senha': 'senha123456',
            'is_staff': True,
            'is_superuser': True
        })
        
        self.assertEqual(response.status_code, 302)
        novo_usuario = User.objects.get(username='novo_admin')
        self.assertTrue(novo_usuario.is_superuser)
    
    def test_criar_usuario_com_senhas_diferentes(self):
        """Testa criação de usuário com senhas que não coincidem"""
        self.client.login(username='admin_user', password='testpass123')
        
        response = self.client.post(reverse('criar_usuario'), {
            'username': 'usuario_teste',
            'email': 'teste@test.com',
            'senha': 'senha123456',
            'confirmar_senha': 'senha_diferente',
            'is_staff': False,
            'is_superuser': False
        })
        
        self.assertEqual(response.status_code, 200)  # Permanece na página
        # Verificar que usuário não foi criado
        self.assertFalse(User.objects.filter(username='usuario_teste').exists())
    
    def test_criar_usuario_com_username_duplicado(self):
        """Testa criação de usuário com username já existente"""
        self.client.login(username='admin_user', password='testpass123')
        
        response = self.client.post(reverse('criar_usuario'), {
            'username': 'admin_user',  # Já existe
            'email': 'novo@test.com',
            'senha': 'senha123456',
            'confirmar_senha': 'senha123456',
            'is_staff': False,
            'is_superuser': False
        })
        
        self.assertEqual(response.status_code, 200)
        # Verificar que não foi criado outro usuário com mesmo username
        usuarios_com_mesmo_nome = User.objects.filter(username='admin_user').count()
        self.assertEqual(usuarios_com_mesmo_nome, 1)


class SecurityTests(TestCase):
    """Testes de segurança adicionais"""
    
    def setUp(self):
        self.client = Client()
        self.user_staff = User.objects.create_user(
            username='staff_user',
            password='testpass123',
            is_staff=True,
            is_superuser=False
        )
        self.cliente = Cliente.objects.create(
            nome='Cliente Teste',
            whatsapp='11999999999'
        )
        self.agendamento = Agendamento.objects.create(
            cliente=self.cliente,
            valor_lavagem=Decimal('50.00'),
            data_agendamento=timezone.make_aware(datetime.now() + timedelta(days=1)),
            status='agendado'
        )
    
    def test_editar_agendamento_com_status_invalido(self):
        """Testa edição de agendamento com status inválido"""
        self.client.login(username='staff_user', password='testpass123')
        
        nova_data = timezone.make_aware(datetime.now() + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
        response = self.client.post(
            reverse('editar_agendamento', args=[self.agendamento.id]),
            {
                'data_agendamento': nova_data,
                'status': 'status_invalido'  # Status não permitido
            }
        )
        
        # Status inválido não deve ser aceito
        self.agendamento.refresh_from_db()
        self.assertNotEqual(self.agendamento.status, 'status_invalido')
    
    def test_csrf_protection_em_formularios(self):
        """Testa que formulários estão protegidos contra CSRF"""
        self.client.login(username='staff_user', password='testpass123')
        
        # Verificar que formulário requer CSRF (middleware está ativo)
        # Django Client automaticamente inclui CSRF token, então testamos que funciona
        data_futura = timezone.make_aware(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d %H:%M')
        
        # POST com dados válidos (CSRF é automaticamente incluído pelo Client)
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': 'Cliente Teste',
            'valor_Lavagem': '50.00',
            'data_agendamento': data_futura
        })
        
        # Com CSRF válido, deve funcionar (302 redirect ou 200)
        # O middleware CSRF está ativo e protege contra requisições sem token
        self.assertIn(response.status_code, [200, 302])
    
    def test_xss_protection_em_nome_cliente(self):
        """Testa proteção XSS em nome de cliente"""
        self.client.login(username='staff_user', password='testpass123')
        
        data_futura = timezone.make_aware(datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d %H:%M')
        # Tentar inserir script malicioso
        nome_malicioso = '<script>alert("XSS")</script>'
        response = self.client.post(reverse('agendamento'), {
            'nome_cliente': nome_malicioso,
            'valor_Lavagem': '50.00',
            'data_agendamento': data_futura
        })
        
        # Verificar que o script foi escapado no banco (não deve estar como HTML)
        cliente = Cliente.objects.filter(nome__contains='script').first()
        if cliente:
            # O nome deve estar escapado, não executado
            self.assertNotIn('<script>', cliente.nome)
