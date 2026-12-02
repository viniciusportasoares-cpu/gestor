"""
GR Tático - contas fixas dos fornecedores (arquivo fornecedores.py).

abrir_mes(competencia)  cria as contas do mês a partir das contas fixas
                        (botão "Abrir o mês" em Contas a pagar).

Na versão interna da empresa este arquivo também organiza as contas trazidas
da planilha antiga do financeiro. Na demonstração essa parte não existe.
"""

import calendar

from .models import ContaFixa, ContaPagar


def abrir_mes(competencia):
    """
    Cria as contas do mês a partir das contas fixas ativas (de fornecedores ativos).
    Não duplica: se a conta fixa já tem conta neste mês, pula.
    Devolve quantas criou.
    """
    ultimo = calendar.monthrange(competencia.year, competencia.month)[1]
    criadas = 0
    fixas = ContaFixa.objects.filter(ativa=True, fornecedor__ativo=True).select_related("fornecedor")
    for f in fixas:
        if ContaPagar.objects.filter(conta_fixa=f, competencia=competencia).exists():
            continue
        ContaPagar.objects.create(
            descricao=f.descricao,
            categoria=f.fornecedor.categoria,
            competencia=competencia,
            vencimento=competencia.replace(day=min(f.dia_vencimento, ultimo)) if f.dia_vencimento else None,
            valor=f.valor,
            fornecedor=f.fornecedor,
            conta_fixa=f,
        )
        criadas += 1
    return criadas
