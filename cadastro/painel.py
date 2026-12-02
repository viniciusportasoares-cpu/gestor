"""
GR Tático - contas da tela inicial (arquivo painel.py).

Funções pequenas que a view "inicio" usa para montar o painel:
  meses_anteriores()   os últimos N meses (dia 1 de cada), do mais antigo ao atual
  grafico_barras()     o gráfico de entradas x saídas em SVG, já com as alturas calculadas
  agenda_semana()      o que vence nos próximos 7 dias: a receber e a pagar
"""

from datetime import date, timedelta
from decimal import Decimal

from .financeiro import MESES

ZERO = Decimal("0")
DIAS_CURTOS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def meses_anteriores(hoje, quantos=6):
    meses = []
    ano, mes = hoje.year, hoje.month
    for _ in range(quantos):
        meses.append(date(ano, mes, 1))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return list(reversed(meses))


def grafico_barras(meses, entradas, saidas):
    """
    entradas / saidas: {mês: valor} ou None (quando a pessoa não pode ver aquela série).
    Devolve as barras com altura em % (a maior barra do gráfico = 100%).
    Mês sem nenhuma conta lançada fica marcado, para não parecer "gastou zero".
    """
    valores = []
    for serie in (entradas, saidas):
        if serie:
            valores += list(serie.values())
    maior = max(valores + [ZERO]) or Decimal("1")

    barras = []
    for m in meses:
        e = entradas.get(m, ZERO) if entradas is not None else None
        s = saidas.get(m, ZERO) if saidas is not None else None
        barras.append({
            "nome": MESES[m.month - 1][:3],
            "ano": m.year,
            "mes": f"{m:%Y-%m}",
            "entrada": e,
            "saida": s,
            # texto com ponto (ex.: "45.3"), porque vai direto no CSS (height: 45.3%)
            "h_entrada": f"{float(e / maior * 100):.1f}" if e else "0",
            "h_saida": f"{float(s / maior * 100):.1f}" if s else "0",
            "saldo": (e - s) if (e is not None and s is not None and s) else None,
        })
    return {"barras": barras, "tem_entradas": entradas is not None, "tem_saidas": saidas is not None}


def _rotulo_dia(d, hoje):
    if d == hoje:
        return "Hoje"
    if d == hoje + timedelta(days=1):
        return "Amanhã"
    return f"{DIAS_CURTOS[d.weekday()]} {d:%d/%m}"


def agenda_semana(hoje, linhas_receber=None, contas_pagar=None, limite=14):
    """
    linhas_receber: as linhas de financeiro.recebimentos_mes (cada conta com vencimento e status).
    contas_pagar:   contas a pagar ainda não pagas.
    Junta tudo o que vence de hoje até daqui a 6 dias, agrupado por dia.
    """
    fim = hoje + timedelta(days=6)
    itens = []
    for l in linhas_receber or []:
        if l["status"] in ("aberto", "parcial") and hoje <= l["vencimento"] <= fim and l["falta"] > 0:
            itens.append({
                "data": l["vencimento"], "tipo": "receber", "texto": l["inst"].cliente.nome,
                "detalhe": f"conta {l['inst'].conta_sigma}" if l["inst"].conta_sigma else "",
                "valor": l["falta"],
            })
    for c in contas_pagar or []:
        if c.vencimento and hoje <= c.vencimento <= fim:
            itens.append({
                "data": c.vencimento, "tipo": "pagar", "texto": c.descricao,
                "detalhe": c.fornecedor.nome if c.fornecedor_id and c.fornecedor.nome != c.descricao else "",
                "valor": c.valor,
            })
    itens.sort(key=lambda i: (i["data"], i["tipo"] != "pagar", -i["valor"]))

    total_receber = sum((i["valor"] for i in itens if i["tipo"] == "receber"), ZERO)
    total_pagar = sum((i["valor"] for i in itens if i["tipo"] == "pagar"), ZERO)
    mostrados = itens[:limite]
    dias = []
    for i in mostrados:
        if not dias or dias[-1]["data"] != i["data"]:
            dias.append({"data": i["data"], "rotulo": _rotulo_dia(i["data"], hoje), "itens": []})
        dias[-1]["itens"].append(i)
    return {
        "dias": dias,
        "escondidos": len(itens) - len(mostrados),
        "total_receber": total_receber,
        "total_pagar": total_pagar,
        "vazio": not itens,
    }
