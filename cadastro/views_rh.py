"""
GR Tático - telas do RH (arquivo views_rh.py).

Separei as telas dos funcionários num arquivo próprio para o views.py
não ficar gigante: cada arquivo cuida de uma área do sistema.

Quem pode o quê:
  ver_funcionarios            -> cadastro completo (dados pessoais)          RH, Admin
  ver_financeiro_funcionarios -> salários, lançamentos do mês e planilha     RH, Financeiro, Admin
"""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import escalas, financeiro, folha
from .forms import (
    FuncionarioCadastroForm,
    FuncionarioFinanceiroForm,
    LancamentoFormSet,
    ValoresFolhaForm,
)
from .models import Funcionario, Instalacao, LancamentoFolha, SituacaoFuncionario, Turno, ValoresFolha
from .views import _ler_mes, _pagina

PERM_CADASTRO = "cadastro.ver_funcionarios"
PERM_FINANCEIRO = "cadastro.ver_financeiro_funcionarios"


def _pode(request, perm):
    return request.user.has_perm(perm)


def _exigir_algum(request):
    """Funcionários: precisa ter pelo menos uma das duas chaves."""
    if not (_pode(request, PERM_CADASTRO) or _pode(request, PERM_FINANCEIRO)):
        raise PermissionDenied


def _exigir(request, perm):
    if not _pode(request, perm):
        raise PermissionDenied


def dias_no_mes(func, competencia, ref):
    """
    Dias de trabalho no mês pelo calendário da pessoa (ver escalas.py).
    Afastado pelo INSS: 0. 12x36 sem dia de plantão cadastrado: usa o padrão dos valores de referência.
    """
    if func.situacao == SituacaoFuncionario.AFASTADO_INSS:
        return 0
    dias = escalas.dias_trabalho(func, competencia)
    return dias if dias is not None else ref.dias_padrao(func.escala)


def horas_noturnas_de(func, dias):
    """Turno noturno: 7 horas noturnas (22h às 5h) por dia trabalhado. Diurno: nada."""
    if func.turno == Turno.NOTURNO and dias:
        return Decimal(escalas.horas_noturnas(dias))
    return None


def custo_mensal(func, ref, competencia=None):
    """
    Custo base de um funcionário no mês: salário + ajuda de custo + VR (dias do calendário) + cesta + bonificação fixa.
    Não inclui horas extras nem encargos (INSS, FGTS...), que são calculados pelo contador.
    """
    if func.situacao == SituacaoFuncionario.DESLIGADO:
        return None
    competencia = competencia or timezone.localdate().replace(day=1)
    total = func.salario or Decimal("0")
    if func.situacao == SituacaoFuncionario.AFASTADO_INSS:
        return total  # igual à folha do mês: afastado não recebe VR, cesta nem ajuda de custo
    total += func.ajuda_custo_transporte or Decimal("0")
    total += func.bonificacao_fixa or Decimal("0")
    if func.recebe_vr and ref.vr_dia:
        total += ref.vr_dia * dias_no_mes(func, competencia, ref)
    if func.recebe_cesta and ref.cesta_basica:
        total += ref.cesta_basica
    return total


# ---------------------------------------------------------------------------
# Lista e ficha
# ---------------------------------------------------------------------------

@login_required
def funcionarios(request):
    _exigir_algum(request)
    mostrar_desligados = request.GET.get("desligados") == "1"
    busca = request.GET.get("q", "").strip()

    lista = Funcionario.objects.all()
    if not mostrar_desligados:
        lista = lista.exclude(situacao=SituacaoFuncionario.DESLIGADO)
    if busca:
        lista = lista.filter(nome__icontains=busca)

    ref = ValoresFolha.atual()
    ve_salario = _pode(request, PERM_FINANCEIRO)
    lista = list(lista)
    total = Decimal("0")
    for f in lista:
        f.custo = custo_mensal(f, ref) if ve_salario else None
        total += f.custo or 0

    return render(request, "cadastro/rh_lista.html", {
        "funcionarios": lista,
        "busca": busca,
        "mostrar_desligados": mostrar_desligados,
        "ve_salario": ve_salario,
        "total_custo": total,
        "pode_cadastrar": _pode(request, PERM_CADASTRO),
    })


@login_required
def funcionario_ficha(request, pk):
    _exigir_algum(request)
    func = get_object_or_404(Funcionario.objects.select_related("usuario"), pk=pk)
    ref = ValoresFolha.atual()
    ve_salario = _pode(request, PERM_FINANCEIRO)
    este_mes = timezone.localdate().replace(day=1)
    return render(request, "cadastro/rh_ficha.html", {
        "f": func,
        "nome_mes": financeiro.MESES[este_mes.month - 1],
        "dias_mes": escalas.dias_trabalho(func, este_mes),
        "plantoes": escalas.plantoes_do_mes(func, este_mes),
        "ve_cadastro": _pode(request, PERM_CADASTRO),
        "ve_salario": ve_salario,
        "custo": custo_mensal(func, ref) if ve_salario else None,
        "ref": ref,
        "lancamentos": func.lancamentos.order_by("-competencia")[:6] if ve_salario else [],
    })


# ---------------------------------------------------------------------------
# Cadastrar e editar
# ---------------------------------------------------------------------------

def _formulario_funcionario(request, func=None):
    novo = func is None
    if novo:
        func = Funcionario()
    dados = request.POST if request.method == "POST" else None

    # Cada parte só aparece para quem tem a chave dela
    secoes = []
    form_cadastro = form_fin = None
    if _pode(request, PERM_CADASTRO):
        form_cadastro = FuncionarioCadastroForm(dados, instance=func, prefix="cad")
        secoes.append(("Cadastro", form_cadastro))
    if _pode(request, PERM_FINANCEIRO):
        form_fin = FuncionarioFinanceiroForm(dados, instance=func, prefix="fin")
        secoes.append(("Salário e benefícios", form_fin))

    # lista (e não all(... for ...)) para conferir TODOS e mostrar todos os erros de uma vez
    if dados is not None and all([form.is_valid() for _, form in secoes]):
        with transaction.atomic():
            # os dois formulários mexem no MESMO funcionário: aplica um e depois o outro
            if form_cadastro:
                func = form_cadastro.save()
            if form_fin:
                form_fin.instance = func
                func = form_fin.save()
        messages.success(request, f"Funcionário {func.nome} salvo.")
        return redirect("cadastro:funcionario_ficha", pk=func.pk)

    return _pagina(
        request,
        titulo="Novo funcionário" if novo else f"Editar · {func.nome}",
        voltar=reverse("cadastro:funcionarios") if novo else reverse("cadastro:funcionario_ficha", args=[func.pk]),
        secoes=secoes,
    )


@login_required
def funcionario_novo(request):
    _exigir(request, PERM_CADASTRO)  # só quem cadastra cria funcionário
    return _formulario_funcionario(request)


@login_required
def funcionario_editar(request, pk):
    _exigir_algum(request)
    return _formulario_funcionario(request, get_object_or_404(Funcionario, pk=pk))


# ---------------------------------------------------------------------------
# Valores de referência
# ---------------------------------------------------------------------------

@login_required
def valores_folha(request):
    _exigir(request, PERM_FINANCEIRO)
    form = ValoresFolhaForm(request.POST or None, instance=ValoresFolha.atual())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Valores de referência salvos.")
        return redirect("cadastro:folha_mes")
    return _pagina(
        request,
        titulo="Valores de referência da folha",
        voltar=reverse("cadastro:folha_mes"),
        secoes=[("Valores", form)],
    )


# ---------------------------------------------------------------------------
# Folha do mês: lançamentos, totais e planilha do contador
# ---------------------------------------------------------------------------

def _mes_da_requisicao(request):
    hoje = timezone.localdate()
    ano, mes = _ler_mes(request.GET.get("mes")) or (hoje.year, hoje.month)
    return date(ano, mes, 1)


def _lancamentos(competencia):
    return LancamentoFolha.objects.filter(competencia=competencia).select_related("funcionario")


@login_required
def folha_mes(request):
    _exigir(request, PERM_FINANCEIRO)
    competencia = _mes_da_requisicao(request)
    ref = ValoresFolha.atual()
    lancamentos = _lancamentos(competencia)

    dados = request.POST if request.method == "POST" else None
    formset = LancamentoFormSet(dados, queryset=lancamentos, prefix="folha")
    if dados is not None and formset.is_valid():
        with transaction.atomic():
            for form in formset.forms:
                lanc = form.instance
                # turno noturno: as horas noturnas acompanham os dias (dias x 7), sempre
                if lanc.funcionario.turno == Turno.NOTURNO:
                    lanc.horas_noturnas = horas_noturnas_de(lanc.funcionario, lanc.dias_trabalhados)
                if form.has_changed() or lanc.funcionario.turno == Turno.NOTURNO:
                    lanc.save()
        messages.success(request, "Lançamentos salvos.")
        return redirect(reverse("cadastro:folha_mes") + f"?mes={competencia:%Y-%m}")

    # Totais do mês (com os valores salvos)
    totais = {chave: Decimal("0") for chave in ("salarios", "vr", "cesta", "ajuda", "bonificacao", "desconto")}
    for lanc in lancamentos:
        f = lanc.funcionario
        totais["salarios"] += f.salario or 0
        if f.situacao == SituacaoFuncionario.AFASTADO_INSS:
            continue
        if f.recebe_vr and ref.vr_dia:
            totais["vr"] += ref.vr_dia * lanc.dias_trabalhados
        if f.recebe_cesta and ref.cesta_basica:
            totais["cesta"] += ref.cesta_basica
        totais["ajuda"] += f.ajuda_custo_transporte or 0
        totais["bonificacao"] += lanc.bonificacao or 0
        totais["desconto"] += lanc.desconto or 0
    totais["custo"] = (totais["salarios"] + totais["vr"] + totais["cesta"] + totais["ajuda"]
                       + totais["bonificacao"] - totais["desconto"])

    # Para quem também vê o financeiro dos clientes: faturamento x folha
    comparacao = None
    if request.user.has_perm("cadastro.ver_financeiro"):
        faturamento = financeiro.resumo_geral(
            Instalacao.objects.select_related("cliente").prefetch_related("historico_chips__chip")
        )["faturamento"]
        sobra = faturamento - totais["custo"]
        comparacao = {"faturamento": faturamento, "sobra": sobra, "falta": -sobra}

    sem_plantao = Funcionario.objects.exclude(situacao=SituacaoFuncionario.DESLIGADO).filter(
        escala="12x36", plantao_referencia__isnull=True,
    )

    faltando = Funcionario.objects.exclude(situacao=SituacaoFuncionario.DESLIGADO).exclude(
        lancamentos__competencia=competencia
    ).count()

    anterior = competencia - timedelta(days=1)
    proximo = date(competencia.year + competencia.month // 12, competencia.month % 12 + 1, 1)
    return render(request, "cadastro/rh_folha.html", {
        "formset": formset,
        "competencia": competencia,
        "nome_mes": f"{financeiro.MESES[competencia.month - 1]} de {competencia.year}",
        "mes": f"{competencia:%Y-%m}",
        "anterior": f"{anterior:%Y-%m}",
        "proximo": f"{proximo:%Y-%m}",
        "totais": totais,
        "comparacao": comparacao,
        "faltando": faltando,
        "sem_plantao": sem_plantao,
        "dias_no_mes": len(escalas.dias_do_mes(competencia)),
        "ref": ref,
    })


@login_required
@require_POST  # só aceita o clique no botão (POST), nunca um simples link
def folha_abrir(request, mes):
    """Cria o lançamento do mês para quem ainda não tem, com os dias contados no calendário."""
    _exigir(request, PERM_FINANCEIRO)
    lido = _ler_mes(mes)
    if lido is None:
        raise PermissionDenied
    competencia = date(lido[0], lido[1], 1)
    ref = ValoresFolha.atual()

    criados = 0
    with transaction.atomic():
        for f in Funcionario.objects.exclude(situacao=SituacaoFuncionario.DESLIGADO):
            if f.lancamentos.filter(competencia=competencia).exists():
                continue
            dias = dias_no_mes(f, competencia, ref)
            LancamentoFolha.objects.create(
                funcionario=f,
                competencia=competencia,
                dias_trabalhados=dias,
                horas_noturnas=horas_noturnas_de(f, dias),
                bonificacao=f.bonificacao_fixa,
            )
            criados += 1
    messages.success(request, f"{criados} lançamento(s) criado(s) com os dias do calendário. Confira feriados e faltas.")
    return redirect(reverse("cadastro:folha_mes") + f"?mes={mes}")


@login_required
@require_POST
def folha_recalcular(request, mes):
    """
    Refaz os dias de todos do mês pelo calendário (e as horas noturnas junto).
    Bonificação: preenche só onde está vazia, com a bonificação fixa da pessoa.
    Atenção: troca os dias que alguém tenha digitado à mão.
    """
    _exigir(request, PERM_FINANCEIRO)
    lido = _ler_mes(mes)
    if lido is None:
        raise PermissionDenied
    competencia = date(lido[0], lido[1], 1)
    ref = ValoresFolha.atual()

    with transaction.atomic():
        for lanc in _lancamentos(competencia):
            f = lanc.funcionario
            lanc.dias_trabalhados = dias_no_mes(f, competencia, ref)
            lanc.horas_noturnas = horas_noturnas_de(f, lanc.dias_trabalhados)
            if lanc.bonificacao is None:
                lanc.bonificacao = f.bonificacao_fixa
            lanc.save()
    messages.success(request, "Dias recalculados pelo calendário de cada funcionário.")
    return redirect(reverse("cadastro:folha_mes") + f"?mes={mes}")


@login_required
def folha_planilha(request, mes):
    """Baixa a planilha do contador do mês, em Excel."""
    _exigir(request, PERM_FINANCEIRO)
    lido = _ler_mes(mes)
    if lido is None:
        raise PermissionDenied
    competencia = date(lido[0], lido[1], 1)
    ref = ValoresFolha.atual()
    lancamentos = _lancamentos(competencia).order_by("funcionario__nome")

    try:
        livro = folha.montar_planilha(
            empresa={
                "codigo_empresa": ref.codigo_empresa,
                "razao_social": ref.razao_social,
                "cnpj": ref.cnpj,
                "tipo_calculo": ref.tipo_calculo,
            },
            competencia=competencia,
            linhas=folha.linhas_do_mes(lancamentos, ref),
            referencias={
                "piso_salarial": ref.piso_salarial,
                "vt_unitario": ref.vt_unitario,
                "vr_dia": ref.vr_dia,
                "cesta_basica": ref.cesta_basica,
            },
        )
    except ImportError:
        messages.error(request, "Falta instalar a biblioteca openpyxl. No terminal: pip install openpyxl")
        return redirect(reverse("cadastro:folha_mes") + f"?mes={mes}")

    arquivo = BytesIO()  # um "arquivo" na memória, sem salvar no disco
    livro.save(arquivo)
    resposta = HttpResponse(
        arquivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resposta["Content-Disposition"] = f'attachment; filename="folha_{competencia:%Y_%m}.xlsx"'
    return resposta
