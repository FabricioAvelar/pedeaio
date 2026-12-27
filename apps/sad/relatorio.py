from apps.core.exportacao import Secao

from .services import cardapio, clientes, demanda, entregas


def secoes():
    analise_cardapio = cardapio.analise()
    analise_demanda = demanda.analise()
    analise_clientes = clientes.analise()
    etapas, gargalo = entregas.gargalos()
    cancel = entregas.cancelamento()
    dias = analise_cardapio['dias']

    return [
        Secao(f'Cardápio: curva ABC (últimos {dias} dias)',
              ['Produto', 'Categoria', 'Disponível', 'Qtd', 'Receita (R$)', '% da receita', 'Classe', 'Ação', 'Observação'],
              [[l['produto'], l['categoria'], l['disponivel'], l['qtd'], l['receita'],
                l['participacao'], l['classe'], l['acao'], l['observacao']]
               for l in analise_cardapio['linhas']]),
        Secao(f'Demanda: picos por dia da semana (últimos {analise_demanda["dias"]} dias)',
              ['Dia', 'Faixa', 'Pedidos no pico', 'Média semanal', 'Entregadores sugeridos'],
              [[p['dia'], p['faixa'], p['pedidos'], p['media_semanal'], p['entregadores']]
               for p in analise_demanda['picos']],
              nota=f'Capacidade considerada: {analise_demanda["capacidade"]} entregas por entregador por hora.'),
        Secao('Demanda: pedidos por hora', ['Hora', 'Pedidos'], [
            [f'{h:02d}h', qtd] for h, qtd in enumerate(analise_demanda['por_hora'])
        ]),
        Secao('Entregas: tempo por etapa',
              ['Etapa', 'Tempo médio (min)', 'Meta (min)', 'Situação', 'Gargalo', 'Recomendação'],
              [[e['etapa'], e['minutos'], e['meta'], e['situacao'], e['gargalo'], e['dica']] for e in etapas],
              nota=f'Etapa gargalo: {gargalo}.' if gargalo else ''),
        Secao(f'Cancelamentos (últimos {dias} dias)',
              ['Pedidos', 'Cancelados', 'Taxa (%)', 'Limite (%)', 'Em alerta'],
              [[cancel['total'], cancel['cancelados'], cancel['taxa_pct'], cancel['limite_pct'], cancel['alerta']]]),
        Secao('Clientes: segmentos', ['Segmento', 'Clientes'], [
            ['Ativos', analise_clientes['resumo']['ativos']],
            ['Em risco', analise_clientes['resumo']['em_risco']],
            ['Inativos', analise_clientes['resumo']['inativos']],
            ['Nunca compraram', analise_clientes['nunca_compraram']],
        ]),
        Secao('Clientes a reativar',
              ['Nome', 'E-mail', 'Segmento', 'Dias sem comprar', 'Pedidos', 'Total (R$)', 'Sugestão'],
              [[c['nome'], c['email'], c['segmento'], c['dias_sem_comprar'], c['pedidos'], c['total'], c['sugestao']]
               for c in analise_clientes['lista']]),
    ]
