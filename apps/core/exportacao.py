"""Exportação de relatórios em CSV e PDF.

Um relatório é uma lista de seções; cada seção tem título, cabeçalhos e linhas.
O mesmo formato alimenta o CSV e o PDF, então SIG e SAD só precisam montar as seções.
"""
import csv
import io
from datetime import datetime
from decimal import Decimal

from django.http import Http404, HttpResponse
from django.utils import timezone


class Secao:
    def __init__(self, titulo, cabecalhos, linhas, nota=''):
        self.titulo = titulo
        self.cabecalhos = cabecalhos
        self.linhas = [list(l) for l in linhas]
        self.nota = nota


def _texto(valor):
    if valor is None:
        return '—'
    if isinstance(valor, bool):
        return 'Sim' if valor else 'Não'
    if isinstance(valor, (Decimal, float)):
        return f'{valor:.2f}'.replace('.', ',')
    if isinstance(valor, datetime):
        return timezone.localtime(valor).strftime('%d/%m/%Y %H:%M')
    return str(valor)


def _celula_csv(valor):
    """Evita que o Excel execute fórmulas vindas de nomes digitados por clientes."""
    texto = _texto(valor)
    if texto[:1] in ('=', '+', '-', '@') and not _eh_numero(texto):
        return "'" + texto
    return texto


def _eh_numero(texto):
    try:
        float(texto.replace(',', '.'))
        return True
    except ValueError:
        return False


def nome_arquivo(prefixo, extensao):
    return f'{prefixo}-{timezone.localdate():%Y-%m-%d}.{extensao}'


def resposta_csv(titulo, secoes, prefixo):
    """CSV com ';' e BOM UTF-8: abre direto no Excel em português, com acentos corretos."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=';', lineterminator='\r\n')
    escritor.writerow([titulo])
    escritor.writerow([f'Gerado em {timezone.localtime():%d/%m/%Y %H:%M}'])

    for secao in secoes:
        escritor.writerow([])
        escritor.writerow([secao.titulo])
        if secao.nota:
            escritor.writerow([secao.nota])
        escritor.writerow(secao.cabecalhos)
        if not secao.linhas:
            escritor.writerow(['Sem dados'])
        for linha in secao.linhas:
            escritor.writerow([_celula_csv(v) for v in linha])

    resposta = HttpResponse(
        '\ufeff' + saida.getvalue(), content_type='text/csv; charset=utf-8'
    )
    resposta['Content-Disposition'] = f'attachment; filename="{nome_arquivo(prefixo, "csv")}"'
    return resposta


def resposta_pdf(titulo, secoes, prefixo):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    estilos = getSampleStyleSheet()
    pequeno = ParagraphStyle('pequeno', parent=estilos['BodyText'], fontSize=8, leading=10)
    cabecalho = ParagraphStyle(
        'cab', parent=pequeno, textColor=colors.white, fontName='Helvetica-Bold'
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, title=titulo, author='PedeAió',
        leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
    )
    largura = A4[0] - 3 * cm

    historia = [
        Paragraph(escape(titulo), estilos['Title']),
        Paragraph(f'Gerado em {timezone.localtime():%d/%m/%Y %H:%M}', pequeno),
        Spacer(1, 0.4 * cm),
    ]

    for secao in secoes:
        historia.append(Paragraph(escape(secao.titulo), estilos['Heading3']))
        if secao.nota:
            historia.append(Paragraph(escape(secao.nota), pequeno))
            historia.append(Spacer(1, 0.1 * cm))

        if not secao.linhas:
            historia.append(Paragraph('Sem dados.', pequeno))
            historia.append(Spacer(1, 0.3 * cm))
            continue

        dados = [[Paragraph(escape(str(c)), cabecalho) for c in secao.cabecalhos]]
        for linha in secao.linhas:
            dados.append([Paragraph(escape(_texto(v)), pequeno) for v in linha])

        tabela = Table(dados, colWidths=[largura / len(secao.cabecalhos)] * len(secao.cabecalhos), repeatRows=1)
        tabela.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#c0392b')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f5f5')]),
            ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#cccccc')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        historia.append(tabela)
        historia.append(Spacer(1, 0.4 * cm))

    def rodape(canvas, documento):
        canvas.saveState()
        canvas.setFont('Helvetica', 8)
        canvas.drawRightString(A4[0] - 1.5 * cm, 0.8 * cm, f'PedeAió · página {documento.page}')
        canvas.restoreState()

    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)

    resposta = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    resposta['Content-Disposition'] = f'attachment; filename="{nome_arquivo(prefixo, "pdf")}"'
    return resposta


def exportar(formato, titulo, secoes, prefixo):
    if formato == 'csv':
        return resposta_csv(titulo, secoes, prefixo)
    if formato == 'pdf':
        return resposta_pdf(titulo, secoes, prefixo)
    raise Http404('Formato de exportação inválido.')
