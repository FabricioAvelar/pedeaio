from decimal import Decimal

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_POST
from apps.core.paginacao import paginar
from apps.core.ajax import eh_ajax, login_required_ajax
from .pix import gerar_codigo_pix
from .taxas import TAXAS_ENTREGA
from apps.cupons.services import (
    SESSION_KEY as CUPOM_SESSION_KEY, CupomInvalido, cupom_da_sessao, validar_cupom,
)

from apps.usuarios.models import Endereco
from apps.produtos.models import Produto
from .models import Carrinho, ItemCarrinho, Pedido, ItemPedido, HistoricoStatus
from .forms import PagamentoForm


@login_required_ajax
def adicionar_produto(request, produto_id):
    # Adicionar muda dados, então só vale por POST. Um GET (por exemplo, depois do
    # login) apenas volta para o catálogo, sem mexer no carrinho.

    # Metódo AJAX: permite enviar e receber dados de um servidor em segundo plano
    # atualizando apenas partes de uma página sem recarregá-la inteira

    
    if request.method != 'POST':
        return redirect('produtos')

    produto = get_object_or_404(
        Produto,
        id=produto_id
    )

    if not produto.disponivel:
        mensagem = 'Este produto está indisponível no momento.'

        if eh_ajax(request):
            return JsonResponse({'ok': False, 'mensagem': mensagem, 'tipo': 'error'}, status=400)

        messages.error(request, mensagem)
        return redirect(request.META.get('HTTP_REFERER', 'produtos'))

    carrinho, criado = Carrinho.objects.get_or_create(
        usuario=request.user
    )

    item, criado = ItemCarrinho.objects.get_or_create(
        carrinho=carrinho,
        produto=produto
    )

    if not criado:
        item.quantidade += 1
        item.save()

    mensagem = f'"{produto.nome}" foi para o carrinho.'

    if eh_ajax(request):
        total = (
            ItemCarrinho.objects
            .filter(carrinho=carrinho)
            .aggregate(total=Sum('quantidade'))['total']
        ) or 0

        return JsonResponse({
            'ok': True,
            'mensagem': mensagem,
            'tipo': 'success',
            'quantidade_item': item.quantidade,
            'total_itens': total,
        })

    messages.success(request, mensagem)

    return redirect(
        request.META.get(
            'HTTP_REFERER',
            'produtos'
        )
    )


@login_required
def carrinhocompras(request):
    carrinho, criado = Carrinho.objects.get_or_create(
        usuario=request.user
    )

    itens = ItemCarrinho.objects.filter(
        carrinho=carrinho
    )

    total = sum(
        item.subtotal
        for item in itens
    )

    cupom, desconto = cupom_da_sessao(request, total)

    context = {
        'itens': itens,
        'total': total,
        'cupom': cupom,
        'desconto': desconto,
        'total_final': total - desconto,
    }

    return render(request, 'privado/carrinhocompras.html', context)

@login_required
def aumentar_quantidade(request, item_id):
    item = get_object_or_404(
        ItemCarrinho,
        id=item_id,
        carrinho__usuario=request.user
    )

    if not item.produto.disponivel:
        messages.error(request, 'Este produto está indisponível no momento.')
        return redirect(request.META.get('HTTP_REFERER', 'produtos'))

    item.quantidade += 1
    item.save()

    return redirect('carrinhocompras')


@login_required
def diminuir_quantidade(request, item_id):
    item = get_object_or_404(
        ItemCarrinho,
        id=item_id,
        carrinho__usuario=request.user
    )

    if item.quantidade > 1:
        item.quantidade -= 1
        item.save()

    else:
        item.delete()

    return redirect('carrinhocompras')


@login_required
def remover_produto(request, item_id):
    item = get_object_or_404(
        ItemCarrinho,
        id=item_id,
        carrinho__usuario=request.user
    )

    item.delete()

    return redirect('carrinhocompras')


@login_required
def finalizar_pedido(request):
    carrinho = get_object_or_404(Carrinho, usuario=request.user)
    itens = ItemCarrinho.objects.filter(carrinho=carrinho)

    if not itens.exists():
        messages.error(request, 'Seu carrinho está vazio.')
        return redirect('carrinhocompras')

    indisponiveis = [i.produto.nome for i in itens if not i.produto.disponivel]

    if indisponiveis:
        messages.error(
            request,
            'Remova do carrinho os itens indisponíveis: ' + ', '.join(indisponiveis) + '.'
        )
        return redirect('carrinhocompras')

    enderecos = Endereco.objects.filter(usuario=request.user)

    if not enderecos.exists():
        messages.info(request, 'Cadastre um endereço para continuar.')
        return redirect(reverse('endereco_cadastrar') + '?origem=carrinho')

    subtotal = sum(item.subtotal for item in itens)

    # taxa de cada endereço, só para exibir no HTML
    for endereco in enderecos:
        endereco.frete = TAXAS_ENTREGA.get(endereco.cidade)

    if request.method == 'POST':
        endereco_id = request.POST.get('endereco')

        if not endereco_id:
            messages.error(request, 'Selecione um endereço de entrega.')
            return redirect('finalizar_pedido')

        endereco = get_object_or_404(
            Endereco, id=endereco_id, usuario=request.user
        )

        taxa_entrega = TAXAS_ENTREGA.get(endereco.cidade)

        if taxa_entrega is None:
            messages.error(request, 'Não realizamos entregas para esta cidade.')
            return redirect('finalizar_pedido')

        codigo_cupom = request.session.get(CUPOM_SESSION_KEY)

        try:
            with transaction.atomic():
                cupom, desconto = None, Decimal('0.00')

                # confere o cupom de novo na hora de fechar
                if codigo_cupom:
                    cupom, desconto = validar_cupom(
                        codigo_cupom, request.user, subtotal, travar=True
                    )

                total = subtotal - desconto + taxa_entrega

                pedido = Pedido.objects.create(
                    usuario=request.user,
                    endereco=endereco,
                    taxa_entrega=taxa_entrega,
                    desconto=desconto,
                    cupom=cupom,
                    valor_total=total,
                )

                for item in itens:
                    ItemPedido.objects.create(
                        pedido=pedido,
                        produto=item.produto,
                        quantidade=item.quantidade,
                        preco_unitario=item.produto.preco,
                    )

                HistoricoStatus.objects.create(
                    pedido=pedido, status='Pendente', alterado_por=request.user
                )

                itens.delete()

        except CupomInvalido as erro:
            request.session.pop(CUPOM_SESSION_KEY, None)
            messages.error(
                request,
                f'O cupom {codigo_cupom} foi removido: {erro} '
                'Confira o novo total e confirme de novo.'
            )
            return redirect('finalizar_pedido')

        request.session.pop(CUPOM_SESSION_KEY, None)

        # NOVO: em vez da tela de sucesso, vai escolher o pagamento
        return redirect('pagamento', pedido_id=pedido.id)

    cupom, desconto = cupom_da_sessao(request, subtotal)

    context = {
        'itens': itens,
        'total': subtotal,
        'enderecos': enderecos,
        'cupom': cupom,
        'desconto': desconto,
    }
    return render(request, 'privado/finalizar_pedido.html', context)


@login_required
def pagar(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id, usuario=request.user)

    # já escolheu a forma de pagamento
    if pedido.forma_pagamento:
        return redirect('pedido_detalhes', pedido_id=pedido.id)

    form = PagamentoForm(request.POST or None, instance=pedido)

    if request.method == 'POST' and form.is_valid():
        troco = form.cleaned_data['troco_para']

        if troco and troco < pedido.valor_total:
            form.add_error(
                'troco_para',
                'O troco precisa ser maior que o total do pedido.'
            )
        else:
            pedido = form.save(commit=False)
            if pedido.forma_pagamento != 'Dinheiro':
                pedido.troco_para = None
            pedido.save(update_fields=['forma_pagamento', 'troco_para'])
            messages.success(request, 'Forma de pagamento registrada!')
            return redirect('pedido_detalhes', pedido_id=pedido.id)

    return render(request, 'privado/pagamento.html', {
        'pedido': pedido,
        'form': form,
        'codigo_pix': gerar_codigo_pix(pedido),
    })


@login_required
def sucesso(request):
    return render(request, 'privado/sucesso.html')


@login_required
def meus_pedidos(request):
    pedidos = Pedido.objects.filter(usuario=request.user).order_by('-criado_em')
    pagina, querystring = paginar(request, pedidos, 10)

    context = {
        'pedidos': pagina,
        'pagina': pagina,
        'querystring': querystring,
    }

    return render(request, 'privado/meus_pedidos.html', context)


@login_required
def pedido_detalhes(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id, usuario=request.user)
    return render(request, 'privado/pedido_detalhes.html',
                  {'pedido': pedido, 'subtotal': pedido.subtotal})


@login_required
def pedido_status(request, pedido_id):
    """Usada pelo JavaScript da página de acompanhamento."""
    pedido = get_object_or_404(Pedido, id=pedido_id, usuario=request.user)
    return JsonResponse({'status': pedido.status})


@login_required
@require_POST
def pedido_cancelar(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id, usuario=request.user)

    if not pedido.cliente_pode_cancelar:
        messages.error(
            request,
            'Este pedido já está em preparo e não pode mais ser cancelado por aqui. '
            'Fale com a loja.'
        )
        return redirect('pedido_detalhes', pedido_id=pedido.id)

    try:
        pedido.mudar_status('Cancelado', request.user)
    except ValueError as erro:
        messages.error(request, str(erro))
    else:
        if pedido.reembolso:
            messages.success(
                request,
                'Pedido cancelado. Como o Pix já foi pago, a loja fará o reembolso.'
            )
        else:
            messages.success(request, 'Pedido cancelado.')

    return redirect('pedido_detalhes', pedido_id=pedido.id)
