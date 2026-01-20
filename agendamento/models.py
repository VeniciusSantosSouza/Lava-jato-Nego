from django.db import models
from django.utils import timezone

class Cliente(models.Model):
    nome = models.CharField(max_length=100)
    whatsapp = models.CharField(max_length=100, blank=True, null=True, unique=True)
    
    def __str__(self):
        if self.whatsapp:
            return f"{self.nome} ({self.whatsapp})"
        return self.nome

class Agendamento(models.Model):
    STATUS_CHOICES = [
        ('agendado', 'Agendado'),
        ('concluido', 'Concluído'),
        ('cancelado', 'Cancelado'),
    ]

    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    nome_cliente_agendamento = models.CharField(max_length=100, blank=True, null=True, help_text='Nome digitado no momento da criação do agendamento')
    valor_lavagem = models.DecimalField(max_digits=10, decimal_places=2)
    data_agendamento = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='agendado')
    observacoes = models.TextField(blank=True, null=True)
    excluido = models.BooleanField(default=False, help_text='Indica se o agendamento foi excluído logicamente do histórico')
    data_criacao = models.DateTimeField(auto_now_add=True)
    data_atualizacao = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        nome_exibicao = self.nome_cliente_agendamento or self.cliente.nome
        return f"{nome_exibicao} - {self.data_agendamento.strftime('%d/%m/%Y %H:%M')}"
    
    def get_nome_display(self):
        """Retorna o nome do cliente para exibição, priorizando o nome digitado no agendamento"""
        return self.nome_cliente_agendamento or self.cliente.nome
    
    def is_hoje(self):
        """
        Verifica se o agendamento é do dia atual.
        Compara apenas a data (dia/mês/ano) usando timezone local,
        independentemente do horário.
        """
        hoje = timezone.localdate()
        # Converter para timezone local antes de extrair a data
        data_agendamento_local = timezone.localtime(self.data_agendamento).date()
        return data_agendamento_local == hoje

class EntradaManual(models.Model):
    TIPO_CHOICES = [
        ('PREFEITURA', 'Prefeitura'),
        ('TROCA_OLEO', 'Troca de Óleo'),
    ]

    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    data_criacao = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.get_tipo_display()} - R$ {self.valor}"

class FechamentoAnual(models.Model):
    ano = models.IntegerField()
    total_prefeitura = models.DecimalField(max_digits=10, decimal_places=2)
    total_troca_oleo = models.DecimalField(max_digits=10, decimal_places=2)
    total_lavagens = models.IntegerField(default=0)
    data_fechamento = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['ano']
        ordering = ['-ano']
    
    def __str__(self):
        return f"Fechamento {self.ano} - Pref: R$ {self.total_prefeitura} | Óleo: R$ {self.total_troca_oleo} | Lavagens: {self.total_lavagens}"
