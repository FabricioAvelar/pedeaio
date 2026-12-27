from django.db import models, transaction
from django.utils import timezone

from apps.usuarios.models import Usuario, Endereco
from apps.produtos.models import Produto

class Carrinho(models.Model):
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE
    )

class ItemCarrinho(models.Model):
    carrinho = models.ForeignKey(
        Carrinho,
        on_delete=models.CASCADE
    )
    produto = models.ForeignKey(
        Produto,
        on_delete=models.CASCADE
    )
    quantidade = models.IntegerField(default=1)

    @property
    def subtotal(self):
        return self.produto.preco * self.quantidade


class Pedido(models.Model):
    STATUS_CHOICES = [
        ('Pendente', 'Pendente'),
        ('Preparando', 'Preparando'),
        ('Pronto para entrega', 'Pronto para entrega'),
        ('Saiu para entrega', 'Saiu para entrega'),
        ('Entregue', 'Entregue'),
        ('Cancelado', 'Cancelado'),
    ]

    FORMA_PAGAMENTO_CHOICES = [
        ('Pix', 'Pix'),
        ('Cartão', 'Cartão (na entrega)'),
        ('Dinheiro', 'Dinheiro (na entrega)'),
    ]

    # de qual status o pedido pode ir para quais
    TRANSICOES = {
        'Pendente': ['Preparando', 'Cancelado'],
        'Preparando': ['Pronto para entrega', 'Cancelado'],
        'Pronto para entrega': ['Saiu para entrega', 'Cancelado'],
        'Saiu para entrega': ['Entregue'],
        'Entregue': [],
        'Cancelado': [],
    }

    # etapas mostradas na linha do tempo do cliente
    ETAPAS = ['Pendente', 'Preparando', 'Pronto para entrega',
              'Saiu para entrega', 'Entregue']

    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='pedidos'
    )
    endereco = models.ForeignKey(
        Endereco, on_delete=models.PROTECT, related_name='pedidos'
    )
    valor_total = models.DecimalField(max_digits=10, decimal_places=2)
    taxa_entrega = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    desconto = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    cupom = models.ForeignKey( 'cupons.Cupom', on_delete=models.PROTECT, null=True, blank=True, related_name='pedidos')
    status = models.CharField(
        max_length=30, choices=STATUS_CHOICES, default='Pendente'
    )
    forma_pagamento = models.CharField(
        max_length=20, choices=FORMA_PAGAMENTO_CHOICES, blank=True, default=''
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    # NOVOS
    pago = models.BooleanField(default=False)
    pago_em = models.DateTimeField(null=True, blank=True)
    troco_para = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    entregador = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='entregas', limit_choices_to={'is_entregador': True},
    )

    # Pix já pago e pedido cancelado: o dinheiro precisa voltar para o cliente
    REEMBOLSO_PENDENTE = 'Pendente'
    REEMBOLSO_FEITO = 'Feito'
    REEMBOLSO_CHOICES = [
        ('', 'Não se aplica'),
        (REEMBOLSO_PENDENTE, 'Pendente'),
        (REEMBOLSO_FEITO, 'Feito'),
    ]
    reembolso = models.CharField(
        max_length=10, choices=REEMBOLSO_CHOICES, blank=True, default=''
    )
    reembolso_em = models.DateTimeField(null=True, blank=True)

    @property
    def subtotal(self):
        return self.valor_total - self.taxa_entrega + self.desconto

    @property
    def etapas(self):
        """Lista usada na linha do tempo (vazia se cancelado)."""
        if self.status == 'Cancelado':
            return []
        atual = self.ETAPAS.index(self.status)
        return [
            {'nome': nome, 'feita': i < atual, 'atual': i == atual}
            for i, nome in enumerate(self.ETAPAS)
        ]

    @property
    def cliente_pode_cancelar(self):
        """O cliente só cancela enquanto a cozinha ainda não começou."""
        return self.status == 'Pendente'

    @transaction.atomic
    def mudar_status(self, novo_status, usuario=None):
        if novo_status not in self.TRANSICOES.get(self.status, []):
            raise ValueError(
                f'Não é possível ir de {self.status} para {novo_status}.'
            )

        # UPDATE condicionado ao status que esta cópia viu: se outra pessoa mudou
        # o pedido nesse meio tempo (dois cliques, duas abas), nada é gravado.
        alteracoes = {'status': novo_status}
        if novo_status == 'Cancelado' and self.pago and self.forma_pagamento == 'Pix':
            alteracoes['reembolso'] = self.REEMBOLSO_PENDENTE

        atualizados = Pedido.objects.filter(
            pk=self.pk, status=self.status
        ).update(**alteracoes)

        if not atualizados:
            self.refresh_from_db(fields=['status'])
            raise ValueError(
                f'O pedido já mudou para "{self.status}". Atualize a página.'
            )

        for campo, valor in alteracoes.items():
            setattr(self, campo, valor)

        HistoricoStatus.objects.create(
            pedido=self, status=novo_status, alterado_por=usuario
        )

    def marcar_reembolso_feito(self):
        if self.reembolso != self.REEMBOLSO_PENDENTE:
            raise ValueError('Este pedido não tem reembolso pendente.')
        self.reembolso = self.REEMBOLSO_FEITO
        self.reembolso_em = timezone.now()
        self.save(update_fields=['reembolso', 'reembolso_em'])

    def marcar_como_pago(self):
        self.pago = True
        self.pago_em = timezone.now()
        self.save(update_fields=['pago', 'pago_em'])

    def __str__(self):
        return f'Pedido #{self.id} - {self.usuario.username}'


class HistoricoStatus(models.Model):
    pedido = models.ForeignKey(
        Pedido, on_delete=models.CASCADE, related_name='historico'
    )
    status = models.CharField(max_length=30)
    alterado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+'
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['criado_em']

    def __str__(self):
        return f'#{self.pedido_id} → {self.status}'


class ItemPedido(models.Model):
    pedido = models.ForeignKey(
        Pedido, on_delete=models.CASCADE, related_name='itens'
    )
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    quantidade = models.PositiveIntegerField()
    preco_unitario = models.DecimalField(max_digits=8, decimal_places=2)

    @property
    def subtotal(self):
        return self.preco_unitario * self.quantidade

    def __str__(self):
        return f'{self.quantidade}x {self.produto.nome}'