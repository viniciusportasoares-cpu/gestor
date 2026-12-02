"""
GR Tático - quantos dias cada funcionário trabalha no mês (arquivo escalas.py).

A conta segue o calendário de verdade, então um mês de 31 dias pode dar
mais dias trabalhados do que um de 30. Este arquivo não usa nada do Django:
são só contas com datas.

5x2:   a pessoa trabalha todo dia, menos nos 2 dias de folga da semana dela
       (pode ser sábado e domingo, quarta e quinta, segunda e terça...).
12x36: a pessoa trabalha dia sim, dia não. Basta saber UM dia de plantão
       dela; o resto o sistema descobre contando de 2 em 2 dias.

Feriados não entram na conta automática: ajuste na folha do mês.
"""

import calendar
from datetime import date

HORAS_NOTURNAS_POR_DIA = 7  # das 22h às 5h = 7 horas

NOMES_DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]  # 0 = segunda ... 6 = domingo


def dias_do_mes(competencia):
    """Todas as datas do mês: 1, 2, 3... até 28, 29, 30 ou 31."""
    total = calendar.monthrange(competencia.year, competencia.month)[1]
    return [date(competencia.year, competencia.month, dia) for dia in range(1, total + 1)]


def _dentro_do_contrato(dia, admissao, desligamento):
    """Não conta dias antes da admissão nem depois do desligamento."""
    if admissao and dia < admissao:
        return False
    if desligamento and dia > desligamento:
        return False
    return True


def dias_5x2(competencia, folgas, admissao=None, desligamento=None):
    """Conta os dias do mês que NÃO caem nos dias de folga da pessoa."""
    return sum(
        1 for dia in dias_do_mes(competencia)
        if dia.weekday() not in folgas and _dentro_do_contrato(dia, admissao, desligamento)
    )


def dias_12x36(competencia, plantao, admissao=None, desligamento=None):
    """
    Conta os plantões do mês. "plantao" é qualquer dia em que a pessoa trabalhou.
    Se a distância até o plantão for um número par de dias, é dia de trabalho.
    """
    return sum(
        1 for dia in dias_do_mes(competencia)
        if (dia - plantao).days % 2 == 0 and _dentro_do_contrato(dia, admissao, desligamento)
    )


def dias_trabalho(func, competencia):
    """
    Dias de trabalho do funcionário no mês, pelo calendário.
    Devolve None quando falta informação (12x36 sem um dia de plantão cadastrado).
    """
    admissao, desligamento = func.data_admissao, func.data_desligamento
    if func.escala == "12x36":
        if not func.plantao_referencia:
            return None
        return dias_12x36(competencia, func.plantao_referencia, admissao, desligamento)
    return dias_5x2(competencia, {func.folga_1, func.folga_2}, admissao, desligamento)


def horas_noturnas(dias):
    return dias * HORAS_NOTURNAS_POR_DIA


def descricao(func):
    """Texto curto para a tela: "5x2 · folga qua e qui" ou "12x36 · plantões nos dias ímpares de nov"."""
    if func.escala == "12x36":
        if not func.plantao_referencia:
            return "12x36 · falta informar um dia de plantão"
        return "12x36"
    a, b = sorted({func.folga_1, func.folga_2})
    return f"5x2 · folga {NOMES_DIAS[a]} e {NOMES_DIAS[b]}"


def plantoes_do_mes(func, competencia):
    """Lista os dias do mês em que a pessoa do 12x36 trabalha (para mostrar na ficha)."""
    if func.escala != "12x36" or not func.plantao_referencia:
        return []
    return [d.day for d in dias_do_mes(competencia) if (d - func.plantao_referencia).days % 2 == 0]
