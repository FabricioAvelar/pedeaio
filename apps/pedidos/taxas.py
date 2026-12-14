from decimal import Decimal

# TAXA DE ENTREGA POR CIDADE (R$); cidade fora da lista não recebe entrega
TAXAS_ENTREGA = {
    'Canguaretama': Decimal('5.00'),
    'Barra do Cunhaú': Decimal('7.00'),
    'Goianinha': Decimal('8.00'),
    'Natal': Decimal('15.00'),
}
