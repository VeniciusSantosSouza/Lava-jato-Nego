from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.home, name='home'),
    path('agendamento/', views.agendamento, name='agendamento'),
    path('todos-agendamentos/', views.todos_agendamentos, name='todos_agendamentos'),
    path('editar-agendamento/<int:agendamento_id>/', views.editar_agendamento, name='editar_agendamento'),
    path('finalizar-agendamento/<int:agendamento_id>/', views.finalizar_agendamento, name='finalizar_agendamento'),
    path('excluir-agendamento/<int:agendamento_id>/', views.excluir_agendamento, name='excluir_agendamento'),
    path('api/estatisticas/', views.estatisticas_por_data, name='estatisticas_por_data'),
    path('financeiro/', views.financeiro, name='financeiro'),
    path('incluir-entrada-manual/', views.incluir_entrada_manual, name='incluir_entrada_manual'),
    path('finalizar-ano/', views.finalizar_ano, name='finalizar_ano'),
    path('fechamento-anual/', views.fechamento_anual, name='fechamento_anual'),
    path('fechamento-anual/pdf/', views.fechamento_anual_pdf, name='fechamento_anual_pdf'),
    path('calendario/', views.calendario, name='calendario'),
    path('api/agendamentos-por-data/', views.agendamentos_por_data, name='agendamentos_por_data'),
    path('configuracao/', views.configuracao, name='configuracao'),
    path('configuracao/criar-usuario/', views.criar_usuario, name='criar_usuario'),
    path('configuracao/gerenciar-usuarios/', views.gerenciar_usuarios, name='gerenciar_usuarios'),
    path('configuracao/excluir-usuario/<int:user_id>/', views.excluir_usuario, name='excluir_usuario'),
    path('configuracao/trocar-senha-usuario/<int:user_id>/', views.trocar_senha_usuario, name='trocar_senha_usuario'),
    path('configuracao/ativar-desativar-usuario/<int:user_id>/', views.ativar_desativar_usuario, name='ativar_desativar_usuario'),
    path('historico-agendamentos/', views.historico_agendamentos, name='historico_agendamentos'),
    path('api/historico-agendamentos/', views.api_historico_agendamentos, name='api_historico_agendamentos'),
]
