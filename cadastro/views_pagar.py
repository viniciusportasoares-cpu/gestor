"""
GR Tático - contas a pagar da empresa (arquivo views_pagar.py).

Telas:
  /financeiro/pagar/                 lista do mês, com os totais e as atrasadas de meses anteriores
  /financeiro/pagar/nova/            lançar uma conta
  /financeiro/pagar/<id>/editar/     corrigir uma conta
  /financeiro/pagar/<id>/paga/       marcar como paga (data e valor)
  /financeiro/pagar/<id>/remover/    apagar uma conta lançada errado
  /financeiro/pagar/<mes>/abrir/     cria as contas do mês a partir das contas fixas
  /financeiro/pagar/fornecedores/    fornecedores (e a ficha de cada um, com histórico)
  /financeiro/pagar/parcelamentos/   parcelamentos e acordos, com quanto falta pagar

Só quem tem a chave "ver_contas_pagar" entra (perfil Financeiro e Admin).
"""

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import financeiro
from .fornecedores import abrir_mes
from .forms import AcordoForm, ContaFixaFormSet, ContaPagarForm, FornecedorForm, PagarContaForm
from .models import Acordo, CategoriaDespesa, ContaFixa, ContaPagar, Fornecedor
from .views import _ler_mes, _pagina

PERM_PAGAR = "cadastro.ver_contas_pagar"
ZERO = Decimal("0")

SITUACOES = {
    "atrasada": "Atrasada",
    "a_vencer": "A vencer",
    "negociacao": "Em negociação",
    "paga": "Paga",
}


def _mes_texto(d):
    return f"{d:%Y-%m}"


def _mes_seguinte(d):
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _mes_anterior(d):
    return date(d.year - (d.month == 1), 12 if d.month == 1 else d.month - 1, 1)


def _valor_pago(conta):
    return conta.valor_pago if conta.valor_pago is not None else conta.valor


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def contas_pagar(request):
    hoje = timezone.localdate()
    ano, mes = _ler_mes(request.GET.get("mes")) or (hoje.year, hoje.month)
    competencia = date(ano, mes, 1)
    filtro_sit = request.GET.get("situacao", "")
    filtro_cat = request.GET.get("categoria", "")

    contas = list(ContaPagar.objects.filter(competencia=competencia).select_related("fornecedor", "acordo"))
    totais = {"total": ZERO, "paga": ZERO, "atrasada": ZERO, "a_vencer": ZERO, "negociacao": ZERO}
    qtd = defaultdict(int)
    por_categoria = defaultdict(lambda: ZERO)
    for c in contas:
        c.sit = c.situacao(hoje)
        totais["total"] += c.valor
        totais[c.sit] += _valor_pago(c) if c.sit == "paga" else c.valor
        qtd[c.sit] += 1
        por_categoria[c.get_categoria_display()] += c.valor

    # Contas de meses anteriores que ainda não foram pagas (o que mais pesa no caixa)
    anteriores = list(ContaPagar.objects.filter(competencia__lt=competencia, paga=False).order_by("vencimento"))
    for c in anteriores:
        c.sit = c.situacao(hoje)
    total_anteriores = sum((c.valor for c in anteriores), ZERO)

    visiveis = [c for c in contas
                if (not filtro_sit or c.sit == filtro_sit) and (not filtro_cat or c.categoria == filtro_cat)]

    equipe = _equipe(request, competencia, por_categoria.get(CategoriaDespesa.FOLHA.label, ZERO))

    # contas fixas ativas que ainda não têm conta neste mês (o botão "Abrir o mês" cria)
    ja_no_mes = {c.conta_fixa_id for c in contas if c.conta_fixa_id}
    faltam_fixas = ContaFixa.objects.filter(ativa=True, fornecedor__ativo=True).exclude(pk__in=ja_no_mes).count()

    return render(request, "cadastro/contas_pagar.html", {
        "aba_fin": "pagar",
        "mes": _mes_texto(competencia),
        "nome_mes": f"{financeiro.MESES[mes - 1]} de {ano}",
        "anterior": _mes_texto(_mes_anterior(competencia)),
        "proximo": _mes_texto(_mes_seguinte(competencia)),
        "e_mes_atual": (ano, mes) == (hoje.year, hoje.month),
        "contas": visiveis,
        "qtd_total": len(contas),
        "totais": totais,
        "qtd": dict(qtd),
        "por_categoria": sorted(por_categoria.items(), key=lambda x: -x[1]),
        "anteriores": anteriores,
        "total_anteriores": total_anteriores,
        "situacoes": SITUACOES,
        "categorias": CategoriaDespesa.choices,
        "filtro_sit": filtro_sit,
        "filtro_cat": filtro_cat,
        "faltam_fixas": faltam_fixas,
        "aba_pagar": "mes",
        "equipe": equipe,
    })


def _equipe(request, competencia, folha_lancada):
    """
    Custo estimado de cada funcionário no mês: salário + VR (dias do calendário) + cesta
    + ajuda de custo + bonificação fixa. Sem horas extras e encargos (o contador calcula).
    Fica numa seção à parte e NÃO entra nos totais: a folha já costuma estar lançada
    como conta ("Pagamento 5º dia útil", "VALE"), e somar de novo contaria duas vezes.
    Só aparece para quem pode ver salário (Financeiro e Admin).
    """
    if not request.user.has_perm("cadastro.ver_financeiro_funcionarios"):
        return None
    from .models import Funcionario, SituacaoFuncionario, ValoresFolha
    from .views_rh import custo_mensal

    ref = ValoresFolha.atual()
    linhas = []
    for f in Funcionario.objects.exclude(situacao=SituacaoFuncionario.DESLIGADO).order_by("nome"):
        linhas.append({"func": f, "custo": custo_mensal(f, ref, competencia)})
    total = sum((l["custo"] or ZERO for l in linhas), ZERO)
    return {
        "linhas": linhas,
        "total": total,
        "folha_lancada": folha_lancada,
        "diferenca": total - folha_lancada,
        "sem_salario": sum(1 for l in linhas if not l["func"].salario),
    }


def _salvar_conta(request, conta, titulo, botao, competencia_padrao):
    form = ContaPagarForm(request.POST or None, instance=conta)
    voltar = reverse("cadastro:contas_pagar") + f"?mes={_mes_texto(conta.competencia or competencia_padrao)}"
    if request.method == "POST" and form.is_valid():
        conta = form.save(commit=False)
        # O mês da conta segue o vencimento; sem vencimento, fica no mês escolhido
        if conta.vencimento:
            conta.competencia = conta.vencimento.replace(day=1)
        elif not conta.competencia:
            conta.competencia = competencia_padrao
        if not conta.paga:
            conta.data_pagamento = None
            conta.valor_pago = None
        conta.save()
        messages.success(request, f"Conta salva: {conta.descricao}.")
        return redirect(reverse("cadastro:contas_pagar") + f"?mes={_mes_texto(conta.competencia)}")
    return _pagina(request, titulo=titulo, voltar=voltar, secoes=[("Conta", form)], botao=botao)


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def conta_nova(request):
    hoje = timezone.localdate()
    ano, mes = _ler_mes(request.GET.get("mes")) or (hoje.year, hoje.month)
    return _salvar_conta(request, ContaPagar(), "Nova conta a pagar", "Lançar conta", date(ano, mes, 1))


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def conta_editar(request, pk):
    conta = get_object_or_404(ContaPagar, pk=pk)
    return _salvar_conta(request, conta, f"Editar: {conta}", "Salvar", conta.competencia)


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def conta_paga(request, pk):
    """Marca como paga: pergunta só o dia e o valor (já preenchidos)."""
    conta = get_object_or_404(ContaPagar, pk=pk)
    voltar = reverse("cadastro:contas_pagar") + f"?mes={_mes_texto(conta.competencia)}"
    form = PagarContaForm(request.POST or None, initial={
        "data_pagamento": conta.data_pagamento or timezone.localdate(),
        "valor_pago": _valor_pago(conta),
    })
    if request.method == "POST" and form.is_valid():
        conta.paga = True
        conta.em_negociacao = False
        conta.data_pagamento = form.cleaned_data["data_pagamento"]
        valor = form.cleaned_data["valor_pago"]
        conta.valor_pago = None if valor == conta.valor else valor
        conta.save()
        messages.success(request, f"Paga: {conta.descricao}.")
        return redirect(voltar)
    return _pagina(request, titulo=f"Marcar como paga: {conta}", voltar=voltar,
                   secoes=[("Pagamento", form)], botao="Marcar como paga")


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def conta_remover(request, pk):
    conta = get_object_or_404(ContaPagar, pk=pk)
    voltar = reverse("cadastro:contas_pagar") + f"?mes={_mes_texto(conta.competencia)}"
    if request.method == "POST":
        texto = str(conta)
        conta.delete()
        messages.success(request, f"Removida: {texto}.")
        return redirect(voltar)
    return render(request, "cadastro/confirmar.html", {
        "titulo": "Remover esta conta a pagar?", "objeto": conta, "junto": [], "voltar": voltar,
    })


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
@require_POST
def abrir(request, mes):
    """Cria as contas do mês a partir das contas fixas dos fornecedores."""
    lido = _ler_mes(mes)
    if lido is None:
        return redirect("cadastro:contas_pagar")
    criadas = abrir_mes(date(lido[0], lido[1], 1))
    if criadas:
        messages.success(request, f"{criadas} conta(s) fixa(s) lançadas no mês. Confira os valores que mudam (luz, impostos...).")
    else:
        messages.info(request, "As contas fixas já estão todas neste mês.")
    return redirect(reverse("cadastro:contas_pagar") + f"?mes={mes}")


# ---------------------------------------------------------------------------
# Fornecedores
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def fornecedores(request):
    hoje = timezone.localdate()
    ano = hoje.year
    pago_ano, em_aberto = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for c in ContaPagar.objects.filter(fornecedor__isnull=False).only(
            "fornecedor_id", "valor", "valor_pago", "paga", "competencia"):
        if c.paga and c.competencia.year == ano:
            pago_ano[c.fornecedor_id] += _valor_pago(c)
        elif not c.paga and c.competencia <= date(hoje.year, hoje.month, 1):
            em_aberto[c.fornecedor_id] += c.valor
    fixas = defaultdict(lambda: ZERO)
    for f in ContaFixa.objects.filter(ativa=True):
        fixas[f.fornecedor_id] += f.valor

    mostrar_inativos = request.GET.get("inativos") == "1"
    lista = Fornecedor.objects.all() if mostrar_inativos else Fornecedor.objects.filter(ativo=True)
    linhas = [{"f": f, "fixo": fixas[f.pk], "pago_ano": pago_ano[f.pk], "aberto": em_aberto[f.pk]} for f in lista]
    return render(request, "cadastro/fornecedores.html", {
        "aba_fin": "pagar", "aba_pagar": "fornecedores",
        "linhas": linhas, "ano": ano, "mostrar_inativos": mostrar_inativos,
        "total_fixo": sum((l["fixo"] for l in linhas), ZERO),
        "sem_fornecedor": ContaPagar.objects.filter(fornecedor__isnull=True).count(),
    })


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def fornecedor_ficha(request, pk):
    f = get_object_or_404(Fornecedor, pk=pk)
    hoje = timezone.localdate()
    contas = list(f.contas.select_related("acordo", "conta_fixa").order_by("-competencia", "-vencimento"))
    for c in contas:
        c.sit = c.situacao(hoje)

    # Quanto foi pago por mês (últimos 12 meses com conta)
    por_mes = defaultdict(lambda: {"total": ZERO, "pago": ZERO})
    for c in contas:
        por_mes[c.competencia]["total"] += c.valor
        if c.paga:
            por_mes[c.competencia]["pago"] += _valor_pago(c)
    meses = [{"mes": m, "nome": f"{financeiro.MESES[m.month - 1][:3]}/{m.year}", **v}
             for m, v in sorted(por_mes.items(), reverse=True)[:12]]

    # O valor de cada conta fixa mudou com o tempo?
    mudancas = []
    for fixa in f.contas_fixas.all():
        anterior = None
        for c in sorted((c for c in contas if c.conta_fixa_id == fixa.pk), key=lambda c: c.competencia):
            if anterior is not None and c.valor != anterior.valor:
                mudancas.append({"fixa": fixa, "de": anterior.valor, "para": c.valor, "mes": c.competencia})
            anterior = c

    acordos = []
    for a in f.acordos.all():
        acordos.append(_resumo_acordo(a, hoje))

    return render(request, "cadastro/fornecedor_ficha.html", {
        "aba_fin": "pagar", "aba_pagar": "fornecedores",
        "f": f, "contas": contas[:24], "qtd_contas": len(contas), "meses": meses,
        "fixas": f.contas_fixas.all(), "mudancas": mudancas, "acordos": acordos,
        "pago_ano": sum((_valor_pago(c) for c in contas if c.paga and c.competencia.year == hoje.year), ZERO),
        "ano": hoje.year,
    })


def _fornecedor_form(request, fornecedor, titulo, botao):
    dados = request.POST if request.method == "POST" else None
    form = FornecedorForm(dados, instance=fornecedor)
    fixas = ContaFixaFormSet(dados, instance=fornecedor, prefix="fixas")
    voltar = (reverse("cadastro:fornecedor_ficha", args=[fornecedor.pk]) if fornecedor.pk
              else reverse("cadastro:fornecedores"))
    if request.method == "POST" and form.is_valid() and fixas.is_valid():
        with transaction.atomic():
            fornecedor = form.save()
            fixas.instance = fornecedor
            fixas.save()
        messages.success(request, f"Fornecedor salvo: {fornecedor.nome}.")
        return redirect("cadastro:fornecedor_ficha", pk=fornecedor.pk)
    return _pagina(
        request, titulo=titulo, voltar=voltar, secoes=[("Fornecedor", form)],
        conjuntos=[{
            "titulo": "Contas fixas (repetem todo mês)", "formset": fixas,
            "ajuda": "Uma linha para cada conta que se repete. Ex.: a operadora tem uma linha por chip/telefone. "
                     "O botão “Abrir o mês” cria estas contas com o dia e o valor daqui. "
                     "Desmarque “Ativa” quando parar de pagar.",
        }],
        botao=botao,
    )


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def fornecedor_novo(request):
    return _fornecedor_form(request, Fornecedor(), "Novo fornecedor", "Cadastrar fornecedor")


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def fornecedor_editar(request, pk):
    f = get_object_or_404(Fornecedor, pk=pk)
    return _fornecedor_form(request, f, f"Editar fornecedor: {f.nome}", "Salvar")


# ---------------------------------------------------------------------------
# Parcelamentos e acordos
# ---------------------------------------------------------------------------

def _resumo_acordo(a, hoje):
    parcelas = sorted(a.parcelas.all(), key=lambda c: (c.parcela or 0, c.vencimento or c.competencia))
    pagas = [c for c in parcelas if c.paga]
    abertas = [c for c in parcelas if not c.paga]
    for c in parcelas:
        c.sit = c.situacao(hoje)
    return {
        "a": a,
        "parcelas": parcelas,
        "no_site": len(parcelas),
        "pagas": len(pagas),
        "antes_do_site": max(a.total_parcelas - len(parcelas), 0),
        "pago": sum((_valor_pago(c) for c in pagas), ZERO),
        "falta": sum((c.valor for c in abertas), ZERO),
        "atrasadas": sum(1 for c in abertas if c.sit == "atrasada"),
        "proxima": abertas[0] if abertas else None,
        "ultima": parcelas[-1] if parcelas else None,
    }


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def acordos(request):
    hoje = timezone.localdate()
    lista = [_resumo_acordo(a, hoje) for a in Acordo.objects.select_related("fornecedor").prefetch_related("parcelas")]
    ativos = [r for r in lista if r["falta"] > 0]
    quitados = [r for r in lista if r["falta"] == 0]
    return render(request, "cadastro/acordos.html", {
        "aba_fin": "pagar", "aba_pagar": "acordos",
        "ativos": ativos, "quitados": quitados,
        "total_falta": sum((r["falta"] for r in ativos), ZERO),
    })


@login_required
@permission_required(PERM_PAGAR, raise_exception=True)
def acordo_novo(request):
    form = AcordoForm(request.POST or None, initial={"primeira_parcela": 1})
    voltar = reverse("cadastro:acordos")
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            acordo = Acordo.objects.create(
                fornecedor=d["fornecedor"], descricao=d["descricao"],
                total_parcelas=d["total_parcelas"], observacao=d["observacao"],
            )
            vence = d["primeiro_vencimento"]
            for numero in range(d["primeira_parcela"], d["total_parcelas"] + 1):
                ContaPagar.objects.create(
                    descricao=f"{d['fornecedor'].nome} · {d['descricao']}",
                    categoria=d["fornecedor"].categoria,
                    competencia=vence.replace(day=1),
                    vencimento=vence,
                    valor=d["valor_parcela"],
                    fornecedor=d["fornecedor"], acordo=acordo, parcela=numero,
                )
                # mesma data no mês seguinte (dia 31 vira o último dia do mês, se precisar)
                proximo = _mes_seguinte(vence)
                vence = proximo.replace(day=min(d["primeiro_vencimento"].day,
                                                calendar.monthrange(proximo.year, proximo.month)[1]))
        qtd = d["total_parcelas"] - d["primeira_parcela"] + 1
        messages.success(request, f"Parcelamento cadastrado: {qtd} parcela(s) lançadas nas contas a pagar.")
        return redirect(voltar)
    return _pagina(request, titulo="Novo parcelamento ou acordo", voltar=voltar,
                   secoes=[("Parcelamento", form)], botao="Cadastrar e lançar as parcelas")
