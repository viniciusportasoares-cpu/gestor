"""
GR Tático - cálculos financeiros (arquivo financeiro.py).

Aqui ficam só as contas: quanto o cliente paga por mês, quanto custa,
quanto a GR ganhou nos equipamentos e quanto investiu em comodato.
As views chamam estas funções e mandam o resultado para o template.

Regra principal: se um valor NÃO foi informado, ele não entra na conta
e aparece como "pendente". Nunca inventamos valor.

Duas coisas diferentes, que não se misturam:
  - MENSAL: a mensalidade, que entra todo mês.
  - INSTALAÇÃO: o lucro nos equipamentos e serviços, que entra uma vez só.
"""

import calendar
import math
from datetime import date
from dataclasses import dataclass, field
from decimal import Decimal

from django.urls import reverse

from .models import SituacaoEquipamento

ZERO = Decimal("0")

# Cores dos gráficos (as mesmas da identidade da GR + apoio)
CORES = ["#0f2742", "#d90f17", "#2f7d4f", "#c98a00", "#5b6cc4", "#8a8f98", "#1d8a99"]


# ---------------------------------------------------------------------------
# Linhas da tabela "Equipamentos e serviços"
# ---------------------------------------------------------------------------

@dataclass
class Linha:
    """Uma linha da tabela financeira (um equipamento, um sensor, um serviço...)."""

    item: str
    situacao: str
    custo: Decimal | None
    cobrado: Decimal | None
    natureza: str  # "venda", "investimento" ou "pendente"
    editar_url: str

    @property
    def resultado(self):
        # Lucro (ou prejuízo) de uma venda: cobrado menos custo.
        if self.natureza == "venda":
            return self.cobrado - self.custo
        return None


def _natureza(situacao, custo, cobrado, sempre_venda=False):
    """
    Decide como o item entra nas contas:
      - venda: vendido ao cliente (ou serviço), com custo e preço informados
      - investimento: comodato ou da GR, com custo informado
      - pendente: falta alguma informação para calcular
    """
    tem_os_dois = custo is not None and cobrado is not None
    if sempre_venda or situacao == SituacaoEquipamento.VENDIDO:
        return "venda" if tem_os_dois else "pendente"
    if situacao in (SituacaoEquipamento.COMODATO, SituacaoEquipamento.DA_GR):
        return "investimento" if custo is not None else "pendente"
    return "pendente"  # situação não informada


def _linha(obj, url):
    return Linha(
        item=obj.nome_item,
        situacao=obj.get_situacao_display() or "Não informada",
        custo=obj.custo,
        cobrado=obj.preco_cobrado,
        natureza=_natureza(obj.situacao, obj.custo, obj.preco_cobrado),
        editar_url=url,
    )


# ---------------------------------------------------------------------------
# Mensal (o que entra todo mês)
# ---------------------------------------------------------------------------

@dataclass
class Mensal:
    mensalidade: Decimal | None
    custo_chips: Decimal = ZERO
    chips_sem_custo: int = 0

    @property
    def lucro(self):
        if self.mensalidade is None:
            return None
        return self.mensalidade - self.custo_chips


def mensal_instalacao(inst):
    """Mensalidade menos o custo dos chips que estão instalados agora."""
    m = Mensal(mensalidade=inst.mensalidade)
    for ligacao in inst.historico_chips.all():
        if ligacao.data_fim is not None:
            continue  # chip já retirado: não custa mais
        if ligacao.chip.custo_mensal is None:
            m.chips_sem_custo += 1
        else:
            m.custo_chips += ligacao.chip.custo_mensal
    return m


# ---------------------------------------------------------------------------
# Resumo de uma instalação e de um cliente
# ---------------------------------------------------------------------------

@dataclass
class ResumoInstalacao:
    instalacao: object
    mensal: Mensal
    linhas: list = field(default_factory=list)
    vendas_cobrado: Decimal = ZERO
    vendas_custo: Decimal = ZERO
    lucro_vendas: Decimal = ZERO
    investido: Decimal = ZERO
    meses_retorno: int | None = None
    pendentes: int = 0

    # atalhos para o template continuar simples
    @property
    def mensalidade(self):
        return self.mensal.mensalidade

    @property
    def custo_chips(self):
        return self.mensal.custo_chips

    @property
    def chips_sem_custo(self):
        return self.mensal.chips_sem_custo

    @property
    def lucro_mensal(self):
        return self.mensal.lucro


def resumo_instalacao(inst):
    """Junta todos os números de uma instalação."""
    r = ResumoInstalacao(instalacao=inst, mensal=mensal_instalacao(inst))
    valores_url = reverse("cadastro:valores_instalacao", args=[inst.pk])

    # 1. Itens instalados (cada um com custo e preço) e serviços
    for c in inst.centrais.all():
        r.linhas.append(_linha(c, valores_url))
        for z in c.zonas.all():
            r.linhas.append(_linha(z, valores_url))
    for e in inst.equipamentos.all():
        r.linhas.append(_linha(e, valores_url))
    for d in inst.gravadores.all():
        r.linhas.append(_linha(d, valores_url))
        for cam in d.cameras.all():
            r.linhas.append(_linha(cam, valores_url))
    for s in inst.servicos.all():
        nome = s.get_tipo_display() + (f" · {s.descricao}" if s.descricao else "")
        if s.data:
            nome += f" ({s.data:%d/%m/%Y})"
        r.linhas.append(Linha(
            item=nome,
            situacao="Serviço",
            custo=s.custo,
            cobrado=s.preco_cobrado,
            natureza=_natureza(None, s.custo, s.preco_cobrado, sempre_venda=True),
            editar_url=reverse("cadastro:editar_servico", args=[s.pk]),
        ))

    # 2. Totais das vendas e do investimento (comodato / da GR)
    for linha in r.linhas:
        if linha.natureza == "venda":
            r.vendas_cobrado += linha.cobrado
            r.vendas_custo += linha.custo
        elif linha.natureza == "investimento":
            r.investido += linha.custo
    r.lucro_vendas = r.vendas_cobrado - r.vendas_custo

    # 3. Em quantos meses a mensalidade paga o que a GR investiu
    lucro_mensal = r.mensal.lucro
    if r.investido > 0 and lucro_mensal is not None and lucro_mensal > 0:
        r.meses_retorno = math.ceil(r.investido / lucro_mensal)

    # 4. Quantas informações faltam
    r.pendentes = (
        sum(1 for linha in r.linhas if linha.natureza == "pendente")
        + r.mensal.chips_sem_custo
        + (1 if r.mensal.mensalidade is None else 0)
    )
    return r


def resumo_cliente(resumos):
    """Soma os resumos de todas as instalações de um cliente."""
    com_mensal = [r for r in resumos if r.mensalidade is not None]
    total = {
        "mensalidade": sum((r.mensalidade for r in com_mensal), ZERO),
        "lucro_mensal": sum((r.lucro_mensal for r in com_mensal), ZERO),
        "lucro_vendas": sum((r.lucro_vendas for r in resumos), ZERO),
        "investido": sum((r.investido for r in resumos), ZERO),
        "pendentes": sum(r.pendentes for r in resumos),
        "sem_mensalidade": len(resumos) - len(com_mensal),
    }
    total["grafico"] = grafico_pizza([
        ("Lucro mensal (entra todo mês)", total["lucro_mensal"]),
        ("Lucro nos equipamentos e serviços (uma vez, na instalação)", total["lucro_vendas"]),
    ])
    return total


# ---------------------------------------------------------------------------
# Gráfico de pizza (feito só com CSS, sem biblioteca)
# ---------------------------------------------------------------------------

def _ponto(fracao, raio=50):
    """Ponto na borda do círculo. fracao 0 = topo (meio-dia), andando no sentido do relógio."""
    angulo = 2 * math.pi * fracao - math.pi / 2
    return 50 + raio * math.cos(angulo), 50 + raio * math.sin(angulo)


def grafico_pizza(fatias):
    """
    Recebe [(rótulo, valor), ...] ou [(rótulo, valor, link), ...] e devolve:
      - "fatias": rótulo, valor, porcentagem, cor, link e o desenho ("d") de cada fatia
    O desenho é um SVG: cada fatia é um "caminho" (path) que começa no centro,
    vai até a borda, faz o arco e volta. Por ser um elemento separado,
    cada fatia pode ser um link: clicar abre a lista filtrada.
    Só valores maiores que zero entram (não existe fatia negativa).
    Devolve None se não houver nada para desenhar.
    """
    positivas = [(f[0], f[1], f[2] if len(f) > 2 else "") for f in fatias if f[1] is not None and f[1] > 0]
    total = sum((valor for _, valor, _ in positivas), ZERO)
    if total == 0:
        return None

    itens, inicio = [], 0.0
    for i, (rotulo, valor, link) in enumerate(positivas):
        fracao = float(valor / total)
        fim = inicio + fracao
        if fracao >= 0.9999:
            d = ""  # fatia única: o template desenha um círculo inteiro
        else:
            x1, y1 = _ponto(inicio)
            x2, y2 = _ponto(fim)
            arco_grande = 1 if fracao > 0.5 else 0
            d = f"M50,50 L{x1:.3f},{y1:.3f} A50,50 0 {arco_grande} 1 {x2:.3f},{y2:.3f} Z"
        itens.append({"rotulo": rotulo, "valor": valor, "pct": round(fracao * 100),
                      "cor": CORES[i % len(CORES)], "link": link, "d": d})
        inicio = fim
    return {"fatias": itens}


# ---------------------------------------------------------------------------
# Financeiro geral (todas as contas da empresa)
# ---------------------------------------------------------------------------

def resumo_geral(instalacoes, forma=None, dia=None, ver=None):
    """
    Monta o panorama do mês: quanto entra, em que dia e por qual forma de pagamento.
    forma / dia: filtram a lista "Todas as contas" (vem do clique no gráfico ou na tabela de dias).
    forma "nao_informada" = contas sem forma de pagamento.
    """
    contas, sem_mensalidade = [], []
    for inst in instalacoes:
        m = mensal_instalacao(inst)
        if m.mensalidade is None:
            sem_mensalidade.append(inst)
        else:
            contas.append({"inst": inst, "mensal": m})

    # Ordem do mês: dia 1, dia 2, ... e quem não tem dia vai para o fim
    contas.sort(key=lambda c: (c["inst"].dia_vencimento or 99, c["inst"].cliente.nome))

    # Agrupa por dia de vencimento
    por_dia = {}
    for c in contas:
        dia = c["inst"].dia_vencimento
        grupo = por_dia.setdefault(dia, {"dia": dia, "total": ZERO, "contas": []})
        grupo["total"] += c["mensal"].mensalidade
        grupo["contas"].append(c)

    # Agrupa por forma de pagamento (chave "nao_informada" para quem não tem)
    por_forma = {}
    for c in contas:
        chave = c["inst"].forma_pagamento or "nao_informada"
        nome = c["inst"].get_forma_pagamento_display() or "Não informada"
        item = por_forma.setdefault(chave, [nome, ZERO, f"?forma={chave}#contas"])
        item[1] += c["mensal"].mensalidade
    formas = sorted((tuple(v) for v in por_forma.values()), key=lambda f: f[1], reverse=True)

    # Filtro da lista de contas
    filtradas = contas
    filtro = ""
    if forma:
        filtradas = [c for c in filtradas if (c["inst"].forma_pagamento or "nao_informada") == forma]
        filtro = por_forma[forma][0] if forma in por_forma else "forma desconhecida"
    if dia:
        if dia == "sem":
            filtradas = [c for c in filtradas if not c["inst"].dia_vencimento]
        else:
            filtradas = [c for c in filtradas if str(c["inst"].dia_vencimento or "") == str(dia)]
        filtro = (filtro + " · " if filtro else "") + (f"dia {dia}" if dia != "sem" else "sem dia definido")

    # ?ver=... vem do clique nos números do topo: muda a ordem (ou filtra) a lista de contas
    if ver == "faturamento":
        filtradas = sorted(filtradas, key=lambda c: c["mensal"].mensalidade, reverse=True)
        filtro = (filtro + " · " if filtro else "") + "maiores mensalidades primeiro"
    elif ver == "chips":
        filtradas = sorted(
            (c for c in filtradas if c["mensal"].custo_chips or c["mensal"].chips_sem_custo),
            key=lambda c: c["mensal"].custo_chips, reverse=True)
        filtro = (filtro + " · " if filtro else "") + "contas com chip"
    elif ver == "lucro":
        filtradas = sorted(filtradas, key=lambda c: c["mensal"].lucro)
        filtro = (filtro + " · " if filtro else "") + "menor lucro primeiro"

    faturamento = sum((c["mensal"].mensalidade for c in contas), ZERO)
    custo_chips = sum((c["mensal"].custo_chips for c in contas), ZERO)
    return {
        "faturamento": faturamento,
        "custo_chips": custo_chips,
        "lucro": faturamento - custo_chips,
        "qtd_contas": len(contas),
        "chips_sem_custo": sum(c["mensal"].chips_sem_custo for c in contas),
        "sem_mensalidade": sem_mensalidade,
        "por_dia": list(por_dia.values()),
        "formas": formas,
        "grafico_formas": grafico_pizza(formas),
        "contas": filtradas,
        "filtro": filtro,
        "total_filtrado": sum((c["mensal"].mensalidade for c in filtradas), ZERO),
    }


# ---------------------------------------------------------------------------
# Recebimentos: o que foi pago de verdade em um mês
# ---------------------------------------------------------------------------

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def vencimento_no_mes(inst, ano, mes):
    """Data do vencimento da conta naquele mês. Dia 31 em fevereiro vira o último dia do mês."""
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    dia = inst.dia_vencimento or ultimo_dia  # sem dia definido: considera o fim do mês
    return date(ano, mes, min(dia, ultimo_dia))


def recebimentos_mes(instalacoes, ano, mes, hoje):
    """
    Para cada conta com mensalidade, diz se o mês está:
      pago, parcial (pagou menos), em aberto (ainda não venceu) ou atrasado.
    As instalações precisam vir com o pagamento do mês em "pagamentos_do_mes"
    (a view faz isso com Prefetch ... to_attr).
    """
    ultimo_dia = date(ano, mes, calendar.monthrange(ano, mes)[1])
    linhas = []
    totais = {"previsto": ZERO, "recebido": ZERO, "aberto": ZERO, "atrasado": ZERO}

    for inst in instalacoes:
        if inst.mensalidade is None:
            continue
        if inst.data_inicio and inst.data_inicio > ultimo_dia:
            continue  # o cliente ainda não era monitorado neste mês

        pagos = getattr(inst, "pagamentos_do_mes", [])
        pagamento = pagos[0] if pagos else None
        valor_pago = pagamento.valor if pagamento else ZERO
        falta = max(inst.mensalidade - valor_pago, ZERO)
        vencimento = vencimento_no_mes(inst, ano, mes)
        venceu = hoje > vencimento

        if falta == 0:
            status = "pago"
        elif pagamento:
            status = "parcial"
        elif venceu:
            status = "atrasado"
        else:
            status = "aberto"

        totais["previsto"] += inst.mensalidade
        totais["recebido"] += valor_pago
        if falta > 0:
            totais["atrasado" if venceu else "aberto"] += falta

        linhas.append({
            "inst": inst,
            "pagamento": pagamento,
            "vencimento": vencimento,
            "status": status,
            "falta": falta,
            "dias_atraso": (hoje - vencimento).days if (venceu and falta > 0) else 0,
        })

    linhas.sort(key=lambda l: (l["vencimento"], l["inst"].cliente.nome))
    return {
        "linhas": linhas,
        "totais": totais,
        "nome_mes": f"{MESES[mes - 1]} de {ano}",
        "qtd": {s: sum(1 for l in linhas if l["status"] == s) for s in ("pago", "parcial", "aberto", "atrasado")},
    }

