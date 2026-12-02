"""
GR Tático - agenda e ordens de serviço (arquivo views_agenda.py).

Telas:
  /agenda/                          calendário do mês (compromissos + OS com dia marcado)
  /agenda/novo/                     marcar um compromisso (?data=2026-12-10 já preenche o dia)
  /agenda/<id>/editar/              mudar ou remover um compromisso
  /agenda/<id>/feito/               marcar como feito (ou desmarcar)
  /manutencoes/                     lista das ordens de serviço, com contadores
  /manutencoes/nova/                abrir uma OS (?instalacao=<id> já escolhe a conta)
  /manutencoes/<id>/                ficha da OS, com o histórico de mudanças
  /manutencoes/<id>/editar/         marcar dia, técnico, mudar situação
  /manutencoes/<id>/concluir/       concluir: pede o dia e o que foi feito
  /manutencoes/tipos/               tipos de OS (cadastrar, renomear, desativar)

Chaves (perfis.py):
  ver_agenda       Comercial, Financeiro, Técnico e Admin
  ver_manutencoes  Comercial, Financeiro, Técnico e Admin
"""

from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import agenda as ag
from . import financeiro, perfis
from .forms import CompromissoForm, ConcluirOSForm, OrdemServicoForm, TipoOSForm
from .models import (
    SITUACOES_ABERTAS,
    Cliente,
    Compromisso,
    Historico,
    Instalacao,
    OrdemServico,
    PrioridadeOS,
    SetorAgenda,
    SituacaoOS,
    TipoOS,
)
from .views import _ler_mes, _pagina

PERM_AGENDA = "cadastro.ver_agenda"
PERM_OS = "cadastro.ver_manutencoes"

# Setor que já vem escolhido quando a pessoa marca um compromisso
SETOR_DO_PERFIL = {"comercial": "comercial", "financeiro": "financeiro", "tecnico": "tecnico"}


# ---------------------------------------------------------------------------
# AGENDA
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_AGENDA, raise_exception=True)
def agenda(request):
    hoje = timezone.localdate()
    ano, mes = _ler_mes(request.GET.get("mes")) or (hoje.year, hoje.month)
    setor = request.GET.get("setor", "")
    if setor not in SetorAgenda.values:
        setor = ""
    # Perfil Técnico: só o setor Técnico, sem o Geral (ver perfis.so_tecnica)
    regra = ag.regra_do_perfil(request.user)
    so_tecnica = bool(regra)
    if so_tecnica:
        setor = regra["setor"]
    so_meus = request.GET.get("meus") == "1"
    ver_os = request.user.has_perm(PERM_OS)

    # O calendário mostra semanas inteiras: pode começar no fim do mês anterior
    semanas_datas = ag.CALENDARIO.monthdatescalendar(ano, mes)
    inicio, fim = semanas_datas[0][0], semanas_datas[-1][-1]
    usuario = request.user if so_meus else None
    itens = ag.itens_entre(min(inicio, hoje), max(fim, hoje + timedelta(days=6)), hoje,
                           ver_os=ver_os, setor=setor, usuario=usuario, com_geral=not so_tecnica)

    primeiro = date(ano, mes, 1)
    anterior = ag.somar_meses(primeiro, -1)
    seguinte = ag.somar_meses(primeiro, 1)
    sem_data = (OrdemServico.objects.filter(situacao__in=SITUACOES_ABERTAS, data_agendada__isnull=True).count()
                if ver_os else 0)

    return render(request, "cadastro/agenda.html", {
        "semanas": ag.grade_do_mes(ano, mes, hoje, itens),
        "proximos": ag.proximos_dias(hoje, itens),
        "nome_mes": f"{financeiro.MESES[mes - 1]} de {ano}",
        "mes": f"{ano}-{mes:02d}",
        "anterior": f"{anterior:%Y-%m}",
        "seguinte": f"{seguinte:%Y-%m}",
        "e_mes_atual": (ano, mes) == (hoje.year, hoje.month),
        "dias_semana": ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"],
        # O Técnico só tem o setor dele (a legenda de cores também)
        "setores": [(SetorAgenda.TECNICO, SetorAgenda.TECNICO.label)] if so_tecnica else SetorAgenda.choices,
        "so_tecnica": so_tecnica,
        "setor": setor,
        "so_meus": so_meus,
        "ver_os": ver_os,
        "sem_data": sem_data,
        "hoje": hoje,
    })


def _compromisso_visivel(request, pk):
    """
    Busca o compromisso. O Técnico só alcança os do setor Técnico: os outros
    dão "não encontrado", mesmo digitando o endereço direto.
    """
    qs = Compromisso.objects.all()
    if perfis.so_tecnica(request.user):
        qs = qs.filter(setor=SetorAgenda.TECNICO)
    return get_object_or_404(qs, pk=pk)


def _form_compromisso(request, **kwargs):
    """O formulário de compromisso. Para o Técnico, o único setor possível é o Técnico."""
    form = CompromissoForm(request.POST or None, **kwargs)
    if perfis.so_tecnica(request.user):
        form.fields["setor"].choices = [(SetorAgenda.TECNICO, SetorAgenda.TECNICO.label)]
    return form


def _voltar_agenda(compromisso=None):
    url = reverse("cadastro:agenda")
    return f"{url}?mes={compromisso.data:%Y-%m}" if compromisso else url


@login_required
@permission_required(PERM_AGENDA, raise_exception=True)
def compromisso_novo(request):
    inicial = {
        "data": request.GET.get("data") or timezone.localdate(),
        "responsavel": request.user.pk,
        "setor": SETOR_DO_PERFIL.get(perfis.perfil_de(request.user), SetorAgenda.GERAL),
    }
    cliente_id = request.GET.get("cliente")
    cliente = Cliente.objects.filter(pk=cliente_id).first() if _uuid(cliente_id) else None
    if cliente:
        inicial["cliente"] = cliente.pk
    form = _form_compromisso(request, initial=inicial)
    if request.method == "POST" and form.is_valid():
        c = form.save()
        messages.success(request, f"Marcado na agenda: {c.titulo}, {c.data:%d/%m}.")
        return redirect(_voltar_agenda(c))
    return _pagina(request, titulo="Novo compromisso", voltar=_voltar_agenda(),
                   secoes=[("Compromisso", form)], botao="Marcar na agenda", menu="agenda")


@login_required
@permission_required(PERM_AGENDA, raise_exception=True)
def compromisso_editar(request, pk):
    c = _compromisso_visivel(request, pk)
    form = _form_compromisso(request, instance=c)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Compromisso atualizado: {c.titulo}.")
        return redirect(_voltar_agenda(c))
    return _pagina(request, titulo=f"Compromisso · {c.titulo}", voltar=_voltar_agenda(c),
                   secoes=[("Compromisso", form)], menu="agenda",
                   remover=reverse("cadastro:compromisso_remover", args=[c.pk]))


@login_required
@permission_required(PERM_AGENDA, raise_exception=True)
def compromisso_remover(request, pk):
    c = _compromisso_visivel(request, pk)
    voltar = _voltar_agenda(c)
    if request.method == "POST":
        texto = str(c)
        c.delete()
        messages.success(request, f"Tirado da agenda: {texto}.")
        return redirect(voltar)
    return render(request, "cadastro/confirmar.html", {
        "titulo": "Tirar este compromisso da agenda?", "objeto": c, "junto": [], "voltar": voltar,
        "menu": "agenda",
    })


@login_required
@permission_required(PERM_AGENDA, raise_exception=True)
@require_POST
def compromisso_feito(request, pk):
    c = _compromisso_visivel(request, pk)
    c.concluido = not c.concluido
    c.save(update_fields=["concluido", "atualizado_em"])
    messages.success(request, f"{'Feito' if c.concluido else 'Reaberto'}: {c.titulo}.")
    return redirect(request.POST.get("voltar") or _voltar_agenda(c))


def _uuid(texto):
    """True se o texto parece um id (uuid). Evita erro com endereços digitados à mão."""
    import uuid
    try:
        uuid.UUID(str(texto))
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# MANUTENÇÕES E INSTALAÇÕES (ordens de serviço)
# ---------------------------------------------------------------------------

# Filtros rápidos no topo da lista
VISOES = [
    ("abertas", "Em aberto"),
    ("atrasadas", "Atrasadas"),
    ("hoje", "Hoje"),
    ("semana", "Próximos 7 dias"),
    ("sem_data", "Sem dia marcado"),
    ("concluidas", "Concluídas"),
    ("todas", "Todas"),
]
ORDEM_PRIORIDADE = {"urgente": 0, "alta": 1, "normal": 2, "baixa": 3}


def _visao(qs, visao, hoje):
    abertas = qs.filter(situacao__in=SITUACOES_ABERTAS)
    if visao == "atrasadas":
        return abertas.filter(data_agendada__lt=hoje)
    if visao == "hoje":
        return qs.filter(data_agendada=hoje).exclude(situacao=SituacaoOS.CANCELADA)
    if visao == "semana":
        return abertas.filter(data_agendada__range=(hoje, hoje + timedelta(days=6)))
    if visao == "sem_data":
        return abertas.filter(data_agendada__isnull=True)
    if visao == "concluidas":
        return qs.filter(situacao=SituacaoOS.CONCLUIDA).order_by("-data_conclusao", "-numero")
    if visao == "todas":
        return qs
    return abertas


@login_required
@permission_required(PERM_OS, raise_exception=True)
def manutencoes(request):
    hoje = timezone.localdate()
    visao = request.GET.get("ver", "abertas")
    if visao not in dict(VISOES):
        visao = "abertas"
    tipo = request.GET.get("tipo", "")
    tecnico = request.GET.get("tecnico", "")
    busca = request.GET.get("q", "").strip()
    so_meus = request.GET.get("meus") == "1"

    qs = OrdemServico.objects.select_related("cliente", "instalacao", "tecnico_responsavel", "tipo")
    if _uuid(tipo):
        qs = qs.filter(tipo_id=tipo)
    if tecnico == "nenhum":
        qs = qs.filter(tecnico_responsavel__isnull=True)
    elif tecnico.isdigit():  # o código de um usuário é um número
        qs = qs.filter(tecnico_responsavel_id=int(tecnico))
    if so_meus:
        qs = qs.filter(ag.filtro_meus(request.user))
    if busca:
        filtro = Q(cliente__nome__icontains=busca) | Q(instalacao__conta_sigma__icontains=busca) | Q(problema_relatado__icontains=busca)
        if busca.isdigit():
            filtro |= Q(numero=int(busca))
        qs = qs.filter(filtro)

    # Contadores (respeitam tipo/técnico/busca, para bater com a lista)
    contagem = {chave: _visao(qs, chave, hoje).count() for chave, _ in VISOES}

    lista = list(_visao(qs, visao, hoje))
    if visao not in ("concluidas", "todas"):
        # Atrasadas primeiro, depois por dia marcado (sem dia vai para o fim) e prioridade
        lista.sort(key=lambda o: (
            not o.atrasada(hoje), o.data_agendada is None, o.data_agendada or hoje,
            ORDEM_PRIORIDADE.get(o.prioridade, 9), o.numero,
        ))
    for o in lista:
        o.esta_atrasada = o.atrasada(hoje)
    pagina = Paginator(lista, 50).get_page(request.GET.get("pagina"))

    # Por tipo (só as em aberto), para o resumo ao lado.
    # Count(..., filter=...) conta no próprio banco, numa consulta só.
    por_tipo = (TipoOS.objects
                .annotate(qtd=Count("ordens", filter=Q(ordens__situacao__in=SITUACOES_ABERTAS)))
                .filter(qtd__gt=0)
                .order_by("nome"))  # contando, o Django esquece a ordem padrão: precisa pedir de novo

    filtros = request.GET.copy()
    filtros.pop("pagina", None)
    filtros.pop("ver", None)
    return render(request, "cadastro/manutencoes.html", {
        "pagina": pagina,
        "visoes": [(c, n, contagem[c]) for c, n in VISOES],
        "visao": visao,
        # Todos, inclusive os desativados: dá para procurar OS antigas deles
        "tipos": TipoOS.objects.all(),
        "tipo": tipo,
        # No filtro: quem tem o perfil Técnico, e também quem já foi técnico de
        # alguma OS (para achar as OS antigas de quem mudou de perfil ou saiu)
        "tecnicos": User.objects.filter(
            Q(pk__in=perfis.tecnicos()) | Q(os_como_tecnico__isnull=False)
        ).distinct().order_by("first_name", "username"),
        "tecnico": tecnico,
        "busca": busca,
        "so_meus": so_meus,
        "por_tipo": por_tipo,
        "filtros_sem_ver": filtros.urlencode(),
        "hoje": hoje,
    })


def _voltar_os(os=None):
    return reverse("cadastro:os_ficha", args=[os.pk]) if os else reverse("cadastro:manutencoes")


@login_required
@permission_required(PERM_OS, raise_exception=True)
def os_nova(request):
    inicial = {}
    inst_id = request.GET.get("instalacao")
    if _uuid(inst_id):
        inst = Instalacao.objects.filter(pk=inst_id).first()
        if inst:
            inicial["instalacao"] = inst.pk
    cli_id = request.GET.get("cliente")
    if _uuid(cli_id) and "instalacao" not in inicial:
        cliente = Cliente.objects.filter(pk=cli_id).first()
        if cliente:
            inicial["cliente"] = cliente.pk
            unica = list(cliente.instalacoes.all()[:2])
            if len(unica) == 1:
                inicial["instalacao"] = unica[0].pk
    if _uuid(request.GET.get("tipo")):
        inicial["tipo"] = request.GET["tipo"]
    if request.GET.get("data"):
        inicial["data_agendada"] = request.GET["data"]

    form = OrdemServicoForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        os = form.save(commit=False)
        os.criado_por = request.user
        os.save()
        messages.success(request, f"OS {os.numero} aberta para {os.cliente}.")
        return redirect(_voltar_os(os))
    return _pagina(request, titulo="Nova ordem de serviço", voltar=_voltar_os(),
                   secoes=[("Ordem de serviço", form)], botao="Abrir OS", menu="manutencoes")


@login_required
@permission_required(PERM_OS, raise_exception=True)
def os_ficha(request, pk):
    os = get_object_or_404(
        OrdemServico.objects.select_related("cliente", "instalacao", "tecnico_responsavel", "tipo", "criado_por",
                                            "anterior"),
        pk=pk,
    )
    hoje = timezone.localdate()
    # Histórico desta OS: quem mudou o quê (vem da tabela Historico)
    historico = Historico.objects.filter(objeto_id=str(os.pk)).order_by("-data")[:30]
    outras = (OrdemServico.objects.filter(cliente=os.cliente).exclude(pk=os.pk)
              .select_related("instalacao", "tipo")[:8])
    return render(request, "cadastro/os_ficha.html", {
        "os": os,
        "atrasada": os.atrasada(hoje),
        "historico": historico,
        "outras": outras,
        "seguintes": os.seguintes.all(),
        "ve_cliente": request.user.has_perm("cadastro.ver_clientes"),
    })


@login_required
@permission_required(PERM_OS, raise_exception=True)
def os_editar(request, pk):
    os = get_object_or_404(OrdemServico, pk=pk)
    form = OrdemServicoForm(request.POST or None, instance=os)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"OS {os.numero} atualizada.")
        return redirect(_voltar_os(os))
    return _pagina(request, titulo=f"Editar OS {os.numero}", voltar=_voltar_os(os),
                   secoes=[("Ordem de serviço", form)], menu="manutencoes",
                   remover=reverse("cadastro:os_remover", args=[os.pk]) if request.user.is_superuser else None)


def _juntar(dia, hora):
    """Dia + hora -> data e hora no fuso de São Paulo. Sem hora: None (não registrado)."""
    if not hora:
        return None
    return timezone.make_aware(datetime.combine(dia, hora))


@login_required
@permission_required(PERM_OS, raise_exception=True)
def os_concluir(request, pk):
    os = get_object_or_404(OrdemServico.objects.select_related("cliente"), pk=pk)
    # Se a OS já tem horários anotados, eles aparecem preenchidos
    form = ConcluirOSForm(request.POST or None, initial={
        "data_conclusao": os.data_conclusao or timezone.localdate(),
        "hora_inicio": timezone.localtime(os.inicio).time() if os.inicio else None,
        "hora_fim": timezone.localtime(os.fim).time() if os.fim else None,
        "servico_realizado": os.servico_realizado,
    })
    if request.method == "POST" and form.is_valid():
        dados = form.cleaned_data
        with transaction.atomic():
            os.situacao = SituacaoOS.CONCLUIDA
            os.data_conclusao = dados["data_conclusao"]
            os.servico_realizado = dados["servico_realizado"]
            # Dia da conclusão + hora digitada = início e fim reais. Hora vazia = não registrado.
            os.inicio = _juntar(dados["data_conclusao"], dados["hora_inicio"])
            os.fim = _juntar(dados["data_conclusao"], dados["hora_fim"])
            os.save()
            texto = f"OS {os.numero} concluída."
            # OS que se repete (ex.: preventiva): já deixa a próxima marcada, do mesmo tipo.
            # Vale para qualquer tipo com "Repetir a cada (meses)" preenchido.
            if os.repetir_meses and not os.seguintes.exists():
                proxima = OrdemServico.objects.create(
                    tipo=os.tipo,
                    situacao=SituacaoOS.AGENDADA,
                    prioridade=PrioridadeOS.NORMAL,
                    cliente=os.cliente,
                    instalacao=os.instalacao,
                    problema_relatado=f"{os.tipo}: repete a cada {os.repetir_meses} meses. Anterior: OS {os.numero}.",
                    data_agendada=ag.somar_meses(os.data_conclusao, os.repetir_meses),
                    tecnico_responsavel=os.tecnico_responsavel,
                    prevista_cobranca=os.prevista_cobranca,
                    repetir_meses=os.repetir_meses,
                    anterior=os,
                    criado_por=request.user,
                )
                texto += f" A próxima já ficou marcada: OS {proxima.numero}, {proxima.data_agendada:%d/%m/%Y}."
        messages.success(request, texto)
        return redirect(_voltar_os(os))
    return _pagina(request, titulo=f"Concluir OS {os.numero} · {os.cliente}", voltar=_voltar_os(os),
                   secoes=[("Conclusão", form)], botao="Concluir OS", menu="manutencoes")


@login_required
@permission_required(PERM_OS, raise_exception=True)
def os_remover(request, pk):
    """Apagar uma OS: só o Admin. Para o resto da equipe existe a situação "Cancelada"."""
    if not request.user.is_superuser:
        messages.error(request, "Só o Admin apaga ordens de serviço. Use a situação Cancelada.")
        return redirect("cadastro:os_ficha", pk=pk)
    os = get_object_or_404(OrdemServico, pk=pk)
    if request.method == "POST":
        texto = str(os)
        os.delete()
        messages.success(request, f"Removida: {texto}.")
        return redirect("cadastro:manutencoes")
    return render(request, "cadastro/confirmar.html", {
        "titulo": "Apagar esta ordem de serviço?", "objeto": os, "junto": [], "voltar": _voltar_os(os),
        "menu": "manutencoes",
    })


# ---------------------------------------------------------------------------
# TIPOS DE OS (lista cadastrável)
# Não existe "apagar": tipo que não serve mais é desativado. Assim as OS
# antigas continuam mostrando o tipo delas.
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_OS, raise_exception=True)
def tipos_os(request):
    # Quantas OS cada tipo já tem (todas, não só as em aberto)
    tipos = TipoOS.objects.annotate(qtd=Count("ordens")).order_by("-ativo", "nome")
    return render(request, "cadastro/tipos_os.html", {"tipos": tipos})


@login_required
@permission_required(PERM_OS, raise_exception=True)
def tipo_os_novo(request):
    form = TipoOSForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        tipo = form.save()
        messages.success(request, f"Tipo cadastrado: {tipo}.")
        return redirect("cadastro:tipos_os")
    return _pagina(request, titulo="Novo tipo de OS", voltar=reverse("cadastro:tipos_os"),
                   secoes=[("Tipo de OS", form)], botao="Cadastrar", menu="manutencoes")


@login_required
@permission_required(PERM_OS, raise_exception=True)
def tipo_os_editar(request, pk):
    tipo = get_object_or_404(TipoOS, pk=pk)
    form = TipoOSForm(request.POST or None, instance=tipo)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Tipo atualizado: {tipo}.")
        return redirect("cadastro:tipos_os")
    return _pagina(request, titulo=f"Tipo de OS · {tipo}", voltar=reverse("cadastro:tipos_os"),
                   secoes=[("Tipo de OS", form)], menu="manutencoes")
