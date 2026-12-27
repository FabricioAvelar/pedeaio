from django.core.paginator import Paginator


def paginar(request, queryset, por_pagina=10):
    """Devolve (página, querystring dos outros filtros) para a partial paginacao.html.

    Página inválida ou fora do intervalo cai na primeira/última, sem erro 404.
    """
    pagina = Paginator(queryset, por_pagina).get_page(request.GET.get('pagina'))
    filtros = request.GET.copy()
    filtros.pop('pagina', None)
    return pagina, filtros.urlencode()
