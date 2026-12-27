from decimal import Decimal

from django.contrib.auth.tokens import default_token_generator
from django.db.models import ProtectedError, Q
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.pagination import PageNumberPagination
from django.shortcuts import render, get_object_or_404
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView


from apps.pedidos.models import Carrinho, ItemCarrinho, Pedido, ItemPedido, HistoricoStatus
from apps.pedidos.taxas import TAXAS_ENTREGA
from apps.entregas.models import Entrega
from apps.usuarios.models import Usuario, Endereco, HistoricoUsuario
from apps.produtos.models import Categoria, Produto
from apps.core.senha import NovaSenhaForm, enviar_link_redefinicao
from apps.usuarios.gestao import (
    ErroGestao, alterar_ativo, alterar_perfil, filtrar_usuarios, usuario_por_ref,
)
from .permissions import IsStaffOrReadOnly, IsStaff
from .throttles import LoginRateThrottle, CadastroRateThrottle, SenhaRateThrottle
from .serializers import (
    UsuarioSerializer, UsuarioCadastroSerializer, EnderecoSerializer,
    CategoriaSerializer, ProdutoSerializer, ItemCarrinhoSerializer, 
    PedidoSerializer, EntregaSerializer,
    EsqueciSenhaSerializer, RedefinirSenhaSerializer, ClienteSerializer,
    AlterarPerfilSerializer, AlterarAtivoSerializer, HistoricoUsuarioSerializer,
    DisponibilidadeSerializer, CarrinhoSerializer, CriarPedidoSerializer, DetalheSerializer,
)


# Usuários
class LoginView(TokenObtainPairView):
    # Limita tentativas de login por IP (429 ao exceder)
    throttle_classes = [LoginRateThrottle]


@extend_schema(request=UsuarioCadastroSerializer, responses={201: OpenApiResponse(description='Conta criada. Devolve os dados do usuário e os tokens refresh/access.'), 400: DetalheSerializer})
@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([CadastroRateThrottle])
def cadastro(request):
    serializer = UsuarioCadastroSerializer(data=request.data)
    if serializer.is_valid():
        usuario = serializer.save()
        refresh = RefreshToken.for_user(usuario)
        return Response({
            'usuario': UsuarioSerializer(usuario).data,
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(methods=['GET'], responses=UsuarioSerializer)
@extend_schema(methods=['PUT', 'PATCH'], request=UsuarioSerializer, responses=UsuarioSerializer)
@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def eu(request):
    if request.method == 'GET':
        serializer = UsuarioSerializer(request.user)
        return Response(serializer.data)

    serializer = UsuarioSerializer(
        request.user,
        data=request.data,
        partial=(request.method == 'PATCH')
    )
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PaginaPadrao(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'por_pagina'
    max_page_size = 100


def responder_lista(request, lista, serializer_class, **kwargs):
    """Lista completa, como sempre foi; com ?page= ou ?por_pagina= devolve paginado
    ({count, next, previous, results}). Assim os clientes antigos não quebram."""
    parametros = request.query_params
    serializer_kwargs = {'many': True, 'context': {'request': request}, **kwargs}

    if 'page' in parametros or 'por_pagina' in parametros:
        paginador = PaginaPadrao()
        pagina = paginador.paginate_queryset(lista, request)
        return paginador.get_paginated_response(serializer_class(pagina, **serializer_kwargs).data)

    return Response(serializer_class(lista, **serializer_kwargs).data)


# Endereços
@extend_schema(methods=['GET'], responses=EnderecoSerializer(many=True))
@extend_schema(methods=['POST'], request=EnderecoSerializer, responses={201: EnderecoSerializer})
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def enderecos(request):
    if request.method == 'GET':
        serializer = EnderecoSerializer(request.user.enderecos.all(), many=True)
        return Response(serializer.data)

    serializer = EnderecoSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save(usuario=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=EnderecoSerializer, responses=EnderecoSerializer)
@api_view(['PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def endereco_atualizar(request, id):
    # Filtra pelo dono: o endereço de outro usuário responde 404
    endereco = get_object_or_404(Endereco, id=id, usuario=request.user)
    serializer = EnderecoSerializer(
        endereco,
        data=request.data,
        partial=(request.method == 'PATCH')
    )
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=None, responses={204: None, 409: DetalheSerializer})
@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def endereco_deletar(request, id):
    endereco = get_object_or_404(Endereco, id=id, usuario=request.user)
    try:
        endereco.delete()
    except ProtectedError:
        return Response(
            {'detail': 'Este endereço não pode ser excluído porque está vinculado a um ou mais pedidos.'},
            status=status.HTTP_409_CONFLICT
        )
    return Response(status=status.HTTP_204_NO_CONTENT)


# Categorias (leitura pública; escrita só is_staff)
@extend_schema(methods=['GET'], responses=CategoriaSerializer(many=True))
@extend_schema(methods=['POST'], request=CategoriaSerializer, responses={201: CategoriaSerializer})
@api_view(['GET', 'POST'])
@permission_classes([IsStaffOrReadOnly])
def categorias(request):
    if request.method == 'GET':
        serializer = CategoriaSerializer(Categoria.objects.order_by('nome'), many=True)
        return Response(serializer.data)

    serializer = CategoriaSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=CategoriaSerializer, responses=CategoriaSerializer)
@api_view(['PUT', 'PATCH'])
@permission_classes([IsStaffOrReadOnly])
def categoria_atualizar(request, id):
    categoria = get_object_or_404(Categoria, id=id)
    serializer = CategoriaSerializer(
        categoria,
        data=request.data,
        partial=(request.method == 'PATCH')
    )
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=None, responses={204: None, 409: DetalheSerializer})
@api_view(['DELETE'])
@permission_classes([IsStaffOrReadOnly])
def categoria_deletar(request, id):
    categoria = get_object_or_404(Categoria, id=id)
    try:
        categoria.delete()
    except ProtectedError:
        return Response(
            {'detail': 'Não é possível excluir esta categoria porque existem produtos vinculados a ela.'},
            status=status.HTTP_409_CONFLICT
        )
    return Response(status=status.HTTP_204_NO_CONTENT)


# Produtos (leitura pública; escrita só is_staff)
@extend_schema(methods=['GET'], responses=ProdutoSerializer(many=True))
@extend_schema(methods=['POST'], request=ProdutoSerializer, responses={201: ProdutoSerializer})
@api_view(['GET', 'POST'])
@permission_classes([IsStaffOrReadOnly])
def produtos(request):
    if request.method == 'GET':
        lista = Produto.objects.select_related('categoria').order_by('nome')

        # Mesmos filtros do site: ?buscar=texto&categoria=id
        busca = request.query_params.get('buscar', '').strip()
        categoria_id = request.query_params.get('categoria', '').strip()

        if busca:
            lista = lista.filter(Q(nome__icontains=busca) | Q(descricao__icontains=busca))
        if categoria_id.isdigit():
            lista = lista.filter(categoria_id=categoria_id)

        return responder_lista(request, lista, ProdutoSerializer)

    # Cadastro com imagem: enviar como multipart/form-data
    serializer = ProdutoSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(responses=ProdutoSerializer)
@api_view(['GET'])
@permission_classes([IsStaffOrReadOnly])
def produto_detalhes(request, id):
    produto = get_object_or_404(Produto, id=id)
    serializer = ProdutoSerializer(produto, context={'request': request})
    return Response(serializer.data)


@extend_schema(request=ProdutoSerializer, responses=ProdutoSerializer)
@api_view(['PUT', 'PATCH'])
@permission_classes([IsStaffOrReadOnly])
def produto_atualizar(request, id):
    produto = get_object_or_404(Produto, id=id)
    # PUT exige todos os campos (inclusive a imagem); use PATCH para mudar só alguns
    serializer = ProdutoSerializer(
        produto,
        data=request.data,
        partial=(request.method == 'PATCH'),
        context={'request': request}
    )
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(request=None, responses={204: None, 409: DetalheSerializer})
@api_view(['DELETE'])
@permission_classes([IsStaffOrReadOnly])
def produto_deletar(request, id):
    produto = get_object_or_404(Produto, id=id)
    try:
        produto.delete()
    except ProtectedError:
        return Response(
            {'detail': 'Este produto não pode ser excluído porque faz parte de um ou mais pedidos.'},
            status=status.HTTP_409_CONFLICT
        )
    return Response(status=status.HTTP_204_NO_CONTENT)


# Carrinho (sempre do usuário logado)
def montar_carrinho(request):
    """Monta a resposta padrão do carrinho: itens, total e quantidade de itens."""
    carrinho, criado = Carrinho.objects.get_or_create(usuario=request.user)
    itens = list(
        ItemCarrinho.objects
        .filter(carrinho=carrinho)
        .select_related('produto__categoria')
        .order_by('id')
    )
    total = sum((item.subtotal for item in itens), Decimal('0.00'))

    return {
        'itens': ItemCarrinhoSerializer(itens, many=True, context={'request': request}).data,
        'total': f'{total:.2f}',
        'quantidade_itens': len(itens),
    }


@extend_schema(responses=CarrinhoSerializer)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def carrinho(request):
    return Response(montar_carrinho(request))


@extend_schema(request=None, responses={200: CarrinhoSerializer, 400: DetalheSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def carrinho_adicionar(request, produto_id):
    produto = get_object_or_404(Produto, id=produto_id)

    if not produto.disponivel:
        return Response(
            {'detail': 'Este produto está indisponível no momento.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    carrinho, criado = Carrinho.objects.get_or_create(usuario=request.user)
    item, criado = ItemCarrinho.objects.get_or_create(carrinho=carrinho, produto=produto)

    # Igual ao site: se o produto já está no carrinho, soma 1
    if not criado:
        item.quantidade += 1
        item.save()

    return Response(
        montar_carrinho(request),
        status=status.HTTP_201_CREATED if criado else status.HTTP_200_OK
    )


@extend_schema(request=None, responses={200: CarrinhoSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def carrinho_aumentar(request, item_id):
    item = get_object_or_404(ItemCarrinho, id=item_id, carrinho__usuario=request.user)

    if not item.produto.disponivel:
        return Response(
            {'detail': 'Este produto está indisponível no momento.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    item.quantidade += 1
    item.save()
    return Response(montar_carrinho(request))


@extend_schema(request=None, responses={200: CarrinhoSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def carrinho_diminuir(request, item_id):
    item = get_object_or_404(ItemCarrinho, id=item_id, carrinho__usuario=request.user)

    # Igual ao site: com quantidade 1, diminuir remove o item
    if item.quantidade > 1:
        item.quantidade -= 1
        item.save()
    else:
        item.delete()

    return Response(montar_carrinho(request))


@extend_schema(request=None, responses={200: CarrinhoSerializer})
@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def carrinho_remover(request, item_id):
    item = get_object_or_404(ItemCarrinho, id=item_id, carrinho__usuario=request.user)
    item.delete()
    return Response(montar_carrinho(request))


# Pedidos
@extend_schema(methods=['GET'], responses=PedidoSerializer(many=True))
@extend_schema(methods=['POST'], request=CriarPedidoSerializer, responses={201: PedidoSerializer, 400: DetalheSerializer})
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def pedidos(request):

    # Listar pedidos do usuário autenticado
    if request.method == 'GET':
        lista = Pedido.objects.filter(
            usuario=request.user
        ).select_related(
            'endereco', 'entregador'
        ).prefetch_related(
            'itens__produto',
            'historico__alterado_por'
        ).order_by('-criado_em')

        return responder_lista(request, lista, PedidoSerializer)

    # Criar pedido a partir do carrinho
    carrinho, criado = Carrinho.objects.get_or_create(
        usuario=request.user
    )

    itens = list(
        ItemCarrinho.objects.filter(
            carrinho=carrinho
        ).select_related('produto')
    )

    if not itens:
        return Response(
            {'detail': 'Seu carrinho está vazio.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    indisponiveis = [
        item.produto.nome
        for item in itens
        if not item.produto.disponivel
    ]

    if indisponiveis:
        return Response(
            {
                'detail': 'Remova do carrinho os produtos indisponíveis.',
                'produtos': indisponiveis
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    endereco_id = request.data.get('endereco')

    if not endereco_id:
        return Response(
            {'detail': 'Informe o endereço de entrega.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    endereco = get_object_or_404(
        Endereco,
        id=endereco_id,
        usuario=request.user
    )

    taxa_entrega = TAXAS_ENTREGA.get(endereco.cidade)

    if taxa_entrega is None:
        return Response(
            {'detail': 'Não realizamos entregas para esta cidade.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    subtotal = sum(
        (item.subtotal for item in itens),
        Decimal('0.00')
    )

    total = subtotal + taxa_entrega

    with transaction.atomic():
        pedido = Pedido.objects.create(
            usuario=request.user,
            endereco=endereco,
            taxa_entrega=taxa_entrega,
            valor_total=total,
        )

        Entrega.objects.create(pedido=pedido)

        for item in itens:
            ItemPedido.objects.create(
                pedido=pedido,
                produto=item.produto,
                quantidade=item.quantidade,
                preco_unitario=item.produto.preco,
            )

        HistoricoStatus.objects.create(
            pedido=pedido,
            status='Pendente',
            alterado_por=request.user
        )

        ItemCarrinho.objects.filter(
            carrinho=carrinho
        ).delete()

    serializer = PedidoSerializer(
        pedido,
        context={'request': request}
    )

    return Response(
        serializer.data,
        status=status.HTTP_201_CREATED
    )


# Entregas

@extend_schema(responses=EntregaSerializer(many=True))
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def entregas(request):
    if not request.user.is_entregador:
        return Response(
            {'detail': 'Apenas entregadores podem acessar esta área.'},
            status=status.HTTP_403_FORBIDDEN
        )

    disponiveis = Entrega.objects.filter(
        pedido__status='Pronto para entrega',
        pedido__entregador__isnull=True
    ).select_related(
        'pedido', 'pedido__usuario', 'pedido__endereco'
    ).prefetch_related(
        'pedido__itens__produto',
        'pedido__historico'
    )

    minhas = Entrega.objects.filter(
        pedido__entregador=request.user
    ).select_related(
        'pedido', 'pedido__usuario', 'pedido__endereco'
    ).prefetch_related(
        'pedido__itens__produto',
        'pedido__historico'
    )

    return responder_lista(request, list(disponiveis) + list(minhas), EntregaSerializer)



@extend_schema(request=None, responses={200: EntregaSerializer, 400: DetalheSerializer, 403: DetalheSerializer, 409: DetalheSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def aceitar_entrega(request, pedido_id):
    if not request.user.is_entregador:
        return Response(
            {'detail': 'Apenas entregadores podem aceitar entregas.'},
            status=status.HTTP_403_FORBIDDEN
        )

    with transaction.atomic():
        atualizados = Pedido.objects.filter(
            id=pedido_id,
            status='Pronto para entrega',
            entregador__isnull=True
        ).update(
            entregador=request.user,
            status='Saiu para entrega'
        )

        if not atualizados:
            pedido = Pedido.objects.filter(id=pedido_id).first()

            if not pedido:
                return Response(
                    {'detail': 'Pedido não encontrado.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            if (
                pedido.status == 'Saiu para entrega'
                and pedido.entregador_id == request.user.pk
            ):
                entrega, _ = Entrega.objects.get_or_create(
                    pedido=pedido
                )

                if not entrega.data_saida:
                    entrega.iniciar_entrega()

                serializer = EntregaSerializer(
                    entrega,
                    context={'request': request}
                )
                return Response(serializer.data)

            if pedido.entregador_id is not None:
                return Response(
                    {'detail': 'Este pedido já foi aceito por outro entregador.'},
                    status=status.HTTP_409_CONFLICT
                )

            return Response(
                {'detail': f'Pedido indisponível. Status atual: {pedido.status}.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        pedido = Pedido.objects.get(id=pedido_id)

        HistoricoStatus.objects.create(
            pedido=pedido,
            status='Saiu para entrega',
            alterado_por=request.user
        )

        entrega, _ = Entrega.objects.get_or_create(
            pedido=pedido
        )

        if not entrega.data_saida:
            entrega.iniciar_entrega()

    serializer = EntregaSerializer(
        entrega,
        context={'request': request}
    )

    return Response(serializer.data, status=status.HTTP_200_OK)



@extend_schema(request=None, responses={200: EntregaSerializer, 400: DetalheSerializer, 403: DetalheSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def concluir_entrega(request, pedido_id):
    if not request.user.is_entregador:
        return Response(
            {'detail': 'Apenas entregadores podem concluir entregas.'},
            status=status.HTTP_403_FORBIDDEN
        )

    with transaction.atomic():
        pedido = Pedido.objects.filter(id=pedido_id).first()

        if not pedido:
            return Response(
                {'detail': 'Pedido não encontrado.'},
                status=status.HTTP_404_NOT_FOUND
            )

        if pedido.entregador_id != request.user.pk:
            return Response(
                {'detail': 'Este pedido não está atribuído a você.'},
                status=status.HTTP_403_FORBIDDEN
            )

        if pedido.status == 'Entregue':
            entrega = Entrega.objects.filter(pedido=pedido).first()

            if entrega:
                serializer = EntregaSerializer(
                    entrega,
                    context={'request': request}
                )
                return Response(serializer.data)

            return Response(
                {'detail': 'Pedido entregue, mas o registro da entrega não foi encontrado.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if pedido.status != 'Saiu para entrega':
            return Response(
                {'detail': f'Não é possível concluir. Status atual: {pedido.status}.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        pedido.mudar_status('Entregue', request.user)

        if not pedido.pago:
            pedido.marcar_como_pago()

        entrega, _ = Entrega.objects.get_or_create(
            pedido=pedido
        )

        if not entrega.data_conclusao:
            entrega.concluir_entrega()

    serializer = EntregaSerializer(
        entrega,
        context={'request': request}
    )

    return Response(serializer.data, status=status.HTTP_200_OK)


# Senha
@extend_schema(request=EsqueciSenhaSerializer, responses={200: None})
@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([SenhaRateThrottle])
def senha_esqueci(request):
    serializer = EsqueciSenhaSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    enviar_link_redefinicao(request._request, serializer.validated_data['email'])

    # Mesma resposta exista a conta ou não
    return Response({
        'detail': 'Se o e-mail estiver cadastrado, enviamos um link para criar uma nova senha.'
    })


@extend_schema(request=RedefinirSenhaSerializer, responses={200: None})
@api_view(['POST'])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def senha_redefinir(request):
    serializer = RedefinirSenhaSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    dados = serializer.validated_data

    try:
        cpf = force_str(urlsafe_base64_decode(dados['uid']))
        usuario = Usuario.objects.get(pk=cpf, is_active=True)
    except (TypeError, ValueError, OverflowError, Usuario.DoesNotExist):
        usuario = None

    if usuario is None or not default_token_generator.check_token(usuario, dados['token']):
        return Response(
            {'detail': 'Link inválido ou expirado. Peça um novo.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    form = NovaSenhaForm(usuario, {
        'new_password1': dados['password'],
        'new_password2': dados['password2'],
    })
    if not form.is_valid():
        return Response(form.errors, status=status.HTTP_400_BAD_REQUEST)

    form.save()
    return Response({'detail': 'Senha alterada. Entre com a nova senha.'})


# Estoque
@extend_schema(request=DisponibilidadeSerializer, responses={200: ProdutoSerializer})
@api_view(['POST'])
@permission_classes([IsStaff])
def produto_disponibilidade(request, id):
    """Sem corpo, inverte o estoque; com {"disponivel": true|false}, define o valor."""
    produto = get_object_or_404(Produto, id=id)

    serializer = DisponibilidadeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    produto.disponivel = serializer.validated_data.get('disponivel', not produto.disponivel)
    produto.save(update_fields=['disponivel'])

    return Response(ProdutoSerializer(produto, context={'request': request}).data)


# Gestão de clientes (administrador)
class PaginaClientes(PageNumberPagination):
    page_size = 15
    page_size_query_param = 'por_pagina'
    max_page_size = 100


def _cliente_ou_404(ref):
    alvo = usuario_por_ref(ref)
    if alvo is None:
        return None, Response({'detail': 'Conta não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
    return alvo, None


@extend_schema(responses=ClienteSerializer(many=True))
@api_view(['GET'])
@permission_classes([IsStaff])
def clientes(request):
    """Filtros: ?q= (nome, e-mail ou CPF), ?perfil=cliente|entregador|admin, ?status=ativos|inativos, ?page=, ?por_pagina="""
    paginador = PaginaClientes()
    pagina = paginador.paginate_queryset(filtrar_usuarios(request.query_params), request)
    return paginador.get_paginated_response(ClienteSerializer(pagina, many=True).data)


@extend_schema(request=AlterarPerfilSerializer, responses={200: ClienteSerializer})
@api_view(['PATCH'])
@permission_classes([IsStaff])
def cliente_perfil(request, ref):
    alvo, erro = _cliente_ou_404(ref)
    if erro:
        return erro

    serializer = AlterarPerfilSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        alterar_perfil(request.user, alvo, serializer.validated_data['perfil'])
    except ErroGestao as e:
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(ClienteSerializer(alvo).data)


@extend_schema(request=AlterarAtivoSerializer, responses={200: ClienteSerializer})
@api_view(['PATCH'])
@permission_classes([IsStaff])
def cliente_ativo(request, ref):
    alvo, erro = _cliente_ou_404(ref)
    if erro:
        return erro

    serializer = AlterarAtivoSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        alterar_ativo(request.user, alvo, serializer.validated_data['ativo'])
    except ErroGestao as e:
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(ClienteSerializer(alvo).data)


@extend_schema(responses=HistoricoUsuarioSerializer(many=True))
@api_view(['GET'])
@permission_classes([IsStaff])
def clientes_historico(request):
    """Quem alterou perfil/status de contas. Use ?cliente={ref} para uma conta só."""
    registros = HistoricoUsuario.objects.all()

    ref = request.query_params.get('cliente')
    if ref:
        alvo = usuario_por_ref(ref)
        registros = registros.filter(alvo=alvo) if alvo else registros.none()

    paginador = PaginaClientes()
    pagina = paginador.paginate_queryset(registros, request)
    return paginador.get_paginated_response(HistoricoUsuarioSerializer(pagina, many=True).data)


# Cancelamento pelo cliente
@extend_schema(request=None, responses={200: PedidoSerializer})
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def pedido_cancelar(request, id):
    """O cliente só cancela enquanto o pedido está Pendente. Pix já pago fica com reembolso pendente."""
    pedido = get_object_or_404(Pedido, id=id, usuario=request.user)

    if not pedido.cliente_pode_cancelar:
        return Response(
            {'detail': 'Este pedido já está em preparo e não pode mais ser cancelado por aqui.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        pedido.mudar_status('Cancelado', request.user)
    except ValueError as erro:
        return Response({'detail': str(erro)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(PedidoSerializer(pedido, context={'request': request}).data)
