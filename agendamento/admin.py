from django.contrib import admin
from .models import Cliente, Agendamento, EntradaManual, FechamentoAnual


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('nome', 'whatsapp', 'total_agendamentos')
    search_fields = ('nome',)
    readonly_fields = ('total_agendamentos',)
    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('nome', 'whatsapp')
        }),
        ('Estatísticas', {
            'fields': ('total_agendamentos',),
            'classes': ('collapse',)
        }),
    )
    
    def total_agendamentos(self, obj):
        try:
            return obj.agendamento_set.count()
        except Exception:
            return 0
    total_agendamentos.short_description = 'Total de Agendamentos'


@admin.register(Agendamento)
class AgendamentoAdmin(admin.ModelAdmin):
    list_display = ('get_nome_display', 'cliente', 'data_agendamento', 'valor_lavagem', 'status')
    list_filter = ('status',)
    search_fields = ('nome_cliente_agendamento', 'cliente__nome', 'cliente__whatsapp')
    readonly_fields = ('data_criacao', 'data_atualizacao')
    
    fieldsets = (
        ('Informações do Agendamento', {
            'fields': ('cliente', 'nome_cliente_agendamento', 'data_agendamento', 'valor_lavagem', 'status')
        }),
        ('Datas', {
            'fields': ('data_criacao', 'data_atualizacao'),
            'classes': ('collapse',)
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('cliente')


@admin.register(EntradaManual)
class EntradaManualAdmin(admin.ModelAdmin):
    list_display = ('tipo', 'valor', 'data_criacao')
    list_filter = ('tipo',)
    search_fields = ('tipo',)
    readonly_fields = ('data_criacao',)
    ordering = ('-data_criacao',)
    
    fieldsets = (
        ('Informações da Entrada', {
            'fields': ('tipo', 'valor')
        }),
        ('Data', {
            'fields': ('data_criacao',),
            'classes': ('collapse',)
        }),
    )


@admin.register(FechamentoAnual)
class FechamentoAnualAdmin(admin.ModelAdmin):
    list_display = ('ano', 'total_prefeitura', 'total_troca_oleo', 'total_lavagens', 'total_geral', 'data_fechamento')
    list_filter = ('ano',)
    search_fields = ('ano',)
    readonly_fields = ('data_fechamento', 'total_geral')
    ordering = ('-ano',)
    
    fieldsets = (
        ('Informações do Fechamento', {
            'fields': ('ano', 'total_prefeitura', 'total_troca_oleo', 'total_lavagens', 'total_geral')
        }),
        ('Data', {
            'fields': ('data_fechamento',),
            'classes': ('collapse',)
        }),
    )
    
    def total_geral(self, obj):
        try:
            return obj.total_prefeitura + obj.total_troca_oleo
        except Exception:
            return 0
    total_geral.short_description = 'Total Geral'
