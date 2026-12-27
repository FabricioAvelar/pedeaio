from apps.core.exportacao import Secao

from .services import clientes, entregas, produtos, vendas

def secoes():
    resumo = vendas.resumo_geral()
    tempo = entregas.tempo_medio('Saiu para entrega', 'Entregue')

    return [
        Secao('Resumo geral', ['Indicador', 'Valor'], [
            ['Faturamento (R$)', resumo['faturamento'] or 0],
            ['Pedidos válidos', resumo['qtd_pedidos']],
            ['Ticket médio (R$)', resumo['ticket_medio'] or 0],
            ['Total de taxas de entrega (R$)', resumo['total_taxas'] or 0],
            ['Taxa de entrega média (R$)', entregas.taxa_media() or 0],
            ['Clientes cadastrados', clientes.total_clientes()],
            ['Tempo médio da rota (min)', round(tempo.total_seconds() / 60) if tempo else None],
        ], nota='Pedidos cancelados não entram nos valores.'),
        Secao('Faturamento por mês', ['Mês', 'Pedidos', 'Faturamento (R$)'], [
            [l['mes'].strftime('%m/%Y'), l['qtd'], l['total']] for l in vendas.faturamento_por_mes()
        ]),
        Secao('Produtos mais vendidos', ['Produto', 'Quantidade', 'Receita (R$)'], [
            [l['produto__nome'], l['qtd'], l['receita']] for l in produtos.mais_vendidos()
        ]),
        Secao('Vendas por categoria', ['Categoria', 'Quantidade', 'Receita (R$)'], [
            [l['produto__categoria__nome'] or '—', l['qtd'], l['receita']]
            for l in produtos.vendas_por_categoria()
        ]),
        Secao('Pedidos por status', ['Status', 'Pedidos'], [
            [l['status'], l['qtd']] for l in entregas.pedidos_por_status()
        ]),
        Secao('Receita por forma de pagamento', ['Forma', 'Pedidos', 'Total (R$)'], [
            [l['forma_pagamento'], l['qtd'], l['total']] for l in entregas.receita_por_forma_pagamento()
        ]),
        Secao('Pedidos por cidade', ['Cidade', 'Estado', 'Pedidos'], [
            [l['endereco__cidade'], l['endereco__estado'], l['qtd']] for l in entregas.pedidos_por_cidade()
        ]),
        Secao('Clientes que mais compram', ['Cliente', 'Pedidos', 'Total (R$)'], [
            [l['usuario__username'], l['qtd'], l['total']] for l in clientes.clientes_que_mais_compram()
        ]),
        Secao('Entregas por entregador', ['Entregador', 'E-mail', 'Entregas'], [
            [l['entregador__first_name'], l['entregador__email'], l['qtd']]
            for l in entregas.entregas_por_entregador()
        ]),
    ]
