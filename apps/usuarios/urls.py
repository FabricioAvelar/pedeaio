from django.urls import path
from .views import (
    meus_dados,
    dados_pessoais,
    editar_perfil,
    meus_enderecos,
    endereco_cadastrar,
    endereco_editar,
    endereco_excluir,
    dashboard,
    clientes_gerenciar,
    cliente_alterar_perfil,
    cliente_alternar_ativo,
    clientes_historico,
)

urlpatterns = [
    path('dashboard/', dashboard, name='dashboard'),

    path('meus_dados/', meus_dados, name='meus_dados'),
    path('dados_pessoais/', dados_pessoais, name='dados_pessoais'),
    path('editar_perfil/', editar_perfil, name='editar_perfil'),
    
    path('enderecos/', meus_enderecos, name='meus_enderecos'),
    path('endereco/cadastrar/', endereco_cadastrar, name='endereco_cadastrar'),
    path('endereco/<int:endereco_id>/editar/', endereco_editar, name='endereco_editar'),
    path('endereco/<int:endereco_id>/excluir/', endereco_excluir, name='endereco_excluir'),

    path('clientes/', clientes_gerenciar, name='clientes_gerenciar'),
    path('clientes/historico/', clientes_historico, name='clientes_historico'),
    path('clientes/<str:ref>/perfil/', cliente_alterar_perfil, name='cliente_alterar_perfil'),
    path('clientes/<str:ref>/ativo/', cliente_alternar_ativo, name='cliente_alternar_ativo'),   
]