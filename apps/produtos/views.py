from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.contrib import messages
from django.http import JsonResponse

from apps.core.paginacao import paginar
from apps.core.ajax import eh_ajax, login_required_ajax

# Usuário
from .models import Produto, Categoria
from .forms import ProdutoForm, CategoriaForm
from apps.favoritos.services import ids_favoritos


@login_required
def produto_gerenciar(request):
    if not request.user.is_staff:
        return redirect('index')

    produto_form = ProdutoForm()

    if request.method == 'POST':
        if 'cadastrar_produto' in request.POST:
            produto_form = ProdutoForm(
                request.POST,
                request.FILES
            )

            if produto_form.is_valid():
                produto_form.save()
                return redirect('produto_gerenciar')

    produtos = Produto.objects.select_related('categoria').all()

    context = {
        'produto_form': produto_form,
        'produtos': produtos,
    }

    return render(request, 'privado/produto_gerenciar.html', context)

@login_required
def produto_editar(request, id):
    if not request.user.is_staff:
        return redirect('index')

    produto = get_object_or_404(
        Produto,
        id=id
    )

    if request.method == 'POST':
        produto_form = ProdutoForm(
            request.POST,
            request.FILES,
            instance=produto
        )

        if produto_form.is_valid():
            produto_form.save()
            return redirect('produto_gerenciar')

    else:
        produto_form = ProdutoForm(
            instance=produto
        )

    produtos = Produto.objects.select_related('categoria').all()

    context = {
        'produto_form': produto_form,
        'produtos': produtos,
    }

    return render(request, 'privado/produto_gerenciar.html', context)

@login_required_ajax
def produto_alternar_disponibilidade(request, id):
    if not request.user.is_staff:
        if eh_ajax(request):
            return JsonResponse(
                {
                    'ok': False,
                    'mensagem': 'Apenas administradores podem alterar o estoque.',
                    'tipo': 'error',
                },
                status=403,
            )
        return redirect('index')

    if request.method == 'POST':
        produto = get_object_or_404(
            Produto,
            id=id
        )

        produto.disponivel = not produto.disponivel
        produto.save(update_fields=['disponivel'])

        if produto.disponivel:
            mensagem = f'"{produto.nome}" voltou ao estoque.'
            tipo = 'success'
        else:
            mensagem = f'"{produto.nome}" foi marcado como esgotado.'
            tipo = 'info'

        if eh_ajax(request):
            return JsonResponse({
                'ok': True,
                'disponivel': produto.disponivel,
                'mensagem': mensagem,
                'tipo': tipo,
            })

        getattr(messages, tipo)(request, mensagem)

    return redirect('produto_gerenciar')

@login_required
def produto_remover(request, id):
    if not request.user.is_staff:
        return redirect('index')

    if request.method == 'POST':
        produto = get_object_or_404(
            Produto,
            id=id
        )

        try:
            produto.delete()

        except ProtectedError:
            messages.error(
                request,
                'Este produto não pode ser excluído porque faz parte de um ou mais pedidos.'
            )

    return redirect('produto_gerenciar')

def produtos(request):
    busca = request.GET.get('buscar', '').strip()
    categoria_id = request.GET.get('categoria', '').strip()
    categorias = Categoria.objects.all().order_by('nome')
    produtos = Produto.objects.select_related('categoria').order_by('categoria__nome', 'nome')

    if busca:
        produtos = produtos.filter(
            Q(nome__icontains=busca) |
            Q(descricao__icontains=busca)
        )

    if categoria_id:
        produtos = produtos.filter(
            categoria_id=categoria_id
        )

    # A paginação é por produto; cada página é agrupada por categoria em uma única consulta
    pagina, querystring = paginar(request, produtos, 12)

    categorias_com_produtos = []

    for produto in pagina:
        if not categorias_com_produtos or categorias_com_produtos[-1]['categoria'].id != produto.categoria_id:
            categorias_com_produtos.append({'categoria': produto.categoria, 'produtos': []})
        categorias_com_produtos[-1]['produtos'].append(produto)

    context = {
        'categorias': categorias,
        'categorias_com_produtos': categorias_com_produtos,
        'busca': busca,
        'categoria': categoria_id,
        'pagina': pagina,
        'querystring': querystring,
        'favoritos_ids': ids_favoritos(request.user),
    }

    return render(request, 'produtos.html', context)

def produto_detalhes(request, id):
    produto = get_object_or_404(
        Produto,
        id=id
    )

    context = {
        'produto': produto,
        'favorito': produto.id in ids_favoritos(request.user),
    }

    return render(request, 'produto_detalhes.html', context)

@login_required
def categoria_gerenciar(request):
    if not request.user.is_staff:
        return redirect('index')

    if request.method == 'POST':
        form = CategoriaForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect('categoria_gerenciar')

    else:
        form = CategoriaForm()

    categorias = Categoria.objects.all().order_by('nome')

    context = {
        'form': form,
        'categorias': categorias
    }

    return render(request, 'privado/categoria_gerenciar.html', context)

@login_required
def categoria_editar(request, id):
    if not request.user.is_staff:
        return redirect('index')

    categoria = get_object_or_404(
        Categoria,
        id=id
    )

    if request.method == 'POST':
        form = CategoriaForm(
            request.POST,
            instance=categoria
        )

        if form.is_valid():
            form.save()
            return redirect('categoria_gerenciar')

    else:
        form = CategoriaForm(
            instance=categoria
        )

    categorias = Categoria.objects.all().order_by('nome')

    context = {
        'form': form,
        'categoria': categoria,
        'categorias': categorias
    }

    return render(request, 'privado/categoria_gerenciar.html', context)

@login_required
def categoria_remover(request, id):
    if not request.user.is_staff:
        return redirect('index')

    categoria = get_object_or_404(Categoria, id=id)

    if request.method == 'POST':
        try:
            categoria.delete()

        except ProtectedError:
            messages.error(
                request,
                'Não é possível excluir esta categoria porque existem produtos vinculados a ela.'
            )

    return redirect('categoria_gerenciar')