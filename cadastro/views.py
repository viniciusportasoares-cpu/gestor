"""
GR Tático - páginas do site (arquivo views.py).

Uma "view" é uma função que recebe o pedido do navegador (request),
busca os dados no banco e devolve uma página pronta (um template preenchido).
"""

from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Min, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from django.urls import reverse
from django.utils import timezone
from datetime import date, timedelta
from decimal import Decimal

ZERO = Decimal("0")

from . import agenda as ag
from . import financeiro, geo, painel, perfis
from .auditoria import registrar
from .templatetags.gr_extras import moeda
from .forms import (
    AdicionarChipForm,
    CameraFormSet,
    CentralForm,
    ChipForm,
    ClienteForm,
    DVRForm,
    EditarUsuarioForm,
    EquipamentoForm,
    InstalacaoForm,
    NovoUsuarioForm,
    PagamentoForm,
    ParticaoFormSet,
    RetirarChipForm,
    VALORES_FORMSETS,
    ServicoForm,
    TrocarSenhaForm,
    ZonaFormSet,
)
from .models import (
    DVR,
    Camera,
    Central,
    Chip,
    ChipInstalacao,
    Cliente,
    ContaPagar,
    Equipamento,
    Funcionario,
    Historico,
    Instalacao,
    LancamentoFolha,
    OrdemServico,
    SITUACOES_ABERTAS,
    Pagamento,
    Servico,
    SituacaoChip,
    SituacaoFuncionario,
    FormaPagamento,
    GrupoCliente,
    Validacao,
    Zona,
)


# Nome da permissão de financeiro (criada no models.py, em Instalacao.Meta)
PERM_FINANCEIRO = "cadastro.ver_financeiro"
PERM_CLIENTES = "cadastro.ver_clientes"
PERM_FUNCIONARIOS = "cadastro.ver_funcionarios"


def pode_financeiro(request):
    """True se a pessoa logada pode ver valores e pagamentos."""
    return request.user.has_perm(PERM_FINANCEIRO)


DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


@login_required
def inicio(request):
    """
    Painel inicial: um bloco grande para cada área que a pessoa pode usar,
    com um número "vivo" em cada um, e uma lista do que precisa de atenção.
    """
    u = request.user
    agora = timezone.localtime()
    hoje = agora.date()
    nome_mes = financeiro.MESES[hoje.month - 1]
    blocos, atencao = [], []
    numeros = []                                   # cartões "o mês em números"
    entradas_mes = saidas_mes = None               # para o gráfico de 6 meses
    linhas_receber, contas_abertas = None, None    # para a agenda da semana
    meses = painel.meses_anteriores(hoje)

    def plural(n, um, varios):
        return f"{n} {um if n == 1 else varios}"

    if u.has_perm(PERM_CLIENTES):
        contas = Instalacao.objects.count()
        blocos.append({
            "icone": "clientes", "titulo": "Clientes", "url": reverse("cadastro:lista_clientes"),
            "valor": Cliente.objects.count(), "detalhe": plural(contas, "conta monitorada", "contas monitoradas"),
        })

    if u.has_perm(PERM_FINANCEIRO):
        competencia = date(hoje.year, hoje.month, 1)
        instalacoes = list(
            Instalacao.objects.select_related("cliente").prefetch_related(
                Prefetch("historico_chips", queryset=ChipInstalacao.objects.select_related("chip")),
                Prefetch("pagamentos", queryset=Pagamento.objects.filter(competencia=competencia),
                         to_attr="pagamentos_do_mes"),
            )
        )
        geral = financeiro.resumo_geral(instalacoes)
        rec = financeiro.recebimentos_mes(instalacoes, hoje.year, hoje.month, hoje)
        linhas_receber = rec["linhas"]
        numeros.append({"rotulo": f"A receber em {nome_mes}", "valor": rec["totais"]["previsto"],
                        "detalhe": "mensalidades do mês", "url": reverse("cadastro:recebimentos")})
        numeros.append({"rotulo": "Já recebido", "valor": rec["totais"]["recebido"], "tom": "positivo",
                        "detalhe": f"{rec['qtd']['pago']} pagamento{'s' if rec['qtd']['pago'] != 1 else ''}",
                        "url": reverse("cadastro:recebimentos")})
        entradas_mes = {m: ZERO for m in meses}
        for p in Pagamento.objects.filter(competencia__gte=meses[0]).values("competencia", "valor"):
            entradas_mes[p["competencia"]] = entradas_mes.get(p["competencia"], ZERO) + p["valor"]
        blocos.append({
            "icone": "financeiro", "titulo": "Financeiro", "url": reverse("cadastro:financeiro_geral"),
            "valor": geral["faturamento"], "moeda": True, "detalhe": "em mensalidades por mês",
        })
        blocos.append({
            "icone": "recebimentos", "titulo": "Recebimentos", "url": reverse("cadastro:recebimentos"),
            "valor": rec["totais"]["recebido"], "moeda": True, "detalhe": f"recebido em {nome_mes}",
        })
        if rec["qtd"]["atrasado"]:
            atencao.append({"texto": plural(rec["qtd"]["atrasado"], "mensalidade atrasada", "mensalidades atrasadas")
                            + f" em {nome_mes}", "url": reverse("cadastro:recebimentos")})
        if geral["sem_mensalidade"]:
            atencao.append({"texto": plural(len(geral["sem_mensalidade"]), "conta sem mensalidade informada",
                                            "contas sem mensalidade informada"),
                            "url": reverse("cadastro:financeiro_geral")})

    ve_func = u.has_perm(PERM_FUNCIONARIOS) or u.has_perm("cadastro.ver_financeiro_funcionarios")
    if ve_func:
        ativos = Funcionario.objects.exclude(situacao=SituacaoFuncionario.DESLIGADO)
        afastados = ativos.filter(situacao__in=[SituacaoFuncionario.AFASTADO, SituacaoFuncionario.AFASTADO_INSS]).count()
        blocos.append({
            "icone": "funcionarios", "titulo": "Funcionários", "url": reverse("cadastro:funcionarios"),
            "valor": ativos.count(),
            "detalhe": plural(afastados, "afastado", "afastados") if afastados else "na equipe",
        })
    if u.has_perm("cadastro.ver_financeiro_funcionarios"):
        competencia = date(hoje.year, hoje.month, 1)
        aberta = LancamentoFolha.objects.filter(competencia=competencia).exists()
        blocos.append({
            "icone": "folha", "titulo": "Folha do mês", "url": reverse("cadastro:folha_mes"),
            "valor": nome_mes.capitalize(), "detalhe": "lançamentos abertos" if aberta else "ainda não aberta",
        })
        if not aberta:
            atencao.append({"texto": f"A folha de {nome_mes} ainda não foi aberta", "url": reverse("cadastro:folha_mes")})

    if u.has_perm("cadastro.ver_contas_pagar"):
        # Contas a pagar: o que ainda falta pagar no mês e o que já atrasou (de qualquer mês)
        competencia = date(hoje.year, hoje.month, 1)
        abertas = list(ContaPagar.objects.filter(paga=False).select_related("fornecedor"))
        contas_abertas = abertas
        abertas = [c for c in abertas if c.competencia <= competencia]
        atrasadas = [c for c in abertas if c.situacao(hoje) == "atrasada"]
        falta_mes = sum((c.valor for c in abertas if c.competencia == competencia), Decimal("0"))
        total_mes = sum((c.valor for c in ContaPagar.objects.filter(competencia=competencia)), ZERO)
        numeros.append({"rotulo": f"A pagar em {nome_mes}", "valor": total_mes, "detalhe": f"falta {moeda(falta_mes)}",
                        "url": reverse("cadastro:contas_pagar")})
        saidas_mes = {m: ZERO for m in meses}
        for c in ContaPagar.objects.filter(competencia__gte=meses[0]).values("competencia", "valor"):
            saidas_mes[c["competencia"]] = saidas_mes.get(c["competencia"], ZERO) + c["valor"]
        if u.has_perm(PERM_FINANCEIRO):
            saldo = numeros[0]["valor"] - total_mes
            numeros.append({"rotulo": "Saldo previsto do mês", "valor": saldo,
                            "tom": "negativo" if saldo < 0 else "positivo",
                            "detalhe": "mensalidades menos contas do mês"})
        blocos.append({
            "icone": "pagar", "titulo": "Contas a pagar", "url": reverse("cadastro:contas_pagar"),
            "valor": falta_mes, "moeda": True, "detalhe": f"falta pagar em {nome_mes}",
        })
        if atrasadas:
            total = sum((c.valor for c in atrasadas), Decimal("0"))
            atencao.append({
                "texto": plural(len(atrasadas), "conta a pagar atrasada", "contas a pagar atrasadas")
                + f" ({moeda(total)})",
                "url": reverse("cadastro:contas_pagar"),
            })

    # Agenda e manutenções
    hoje_agenda = None
    ve_agenda, ve_os = u.has_perm("cadastro.ver_agenda"), u.has_perm("cadastro.ver_manutencoes")
    if ve_agenda:
        # Técnico: só o que é da técnica (ver agenda.regra_do_perfil)
        hoje_agenda = ag.itens_entre(hoje, hoje, hoje, ver_os=ve_os, **ag.regra_do_perfil(u)).get(hoje, [])
        pendentes = sum(1 for i in hoje_agenda if not i["feito"])
        blocos.append({
            "icone": "agenda", "titulo": "Agenda", "url": reverse("cadastro:agenda"),
            "valor": pendentes, "detalhe": plural(pendentes, "item hoje", "itens hoje"),
        })
    if ve_os:
        abertas_os = OrdemServico.objects.filter(situacao__in=SITUACOES_ABERTAS)
        blocos.append({
            "icone": "ferramenta", "titulo": "Manutenções", "url": reverse("cadastro:manutencoes"),
            "valor": abertas_os.count(), "detalhe": "ordens de serviço em aberto",
        })
        atrasadas_os = abertas_os.filter(data_agendada__lt=hoje).count()
        if atrasadas_os:
            atencao.append({"texto": plural(atrasadas_os, "ordem de serviço atrasada", "ordens de serviço atrasadas"),
                            "url": reverse("cadastro:manutencoes") + "?ver=atrasadas", "os": True})
        sem_dia = abertas_os.filter(data_agendada__isnull=True).count()
        if sem_dia:
            atencao.append({"texto": plural(sem_dia, "ordem de serviço sem dia marcado", "ordens de serviço sem dia marcado"),
                            "url": reverse("cadastro:manutencoes") + "?ver=sem_data", "os": True})

    # Técnico: o "Precisa de atenção" conta só as OS. Hoje os outros avisos já
    # dependem de chaves que ele não tem; esta linha garante a regra mesmo
    # se um aviso novo for criado no futuro.
    if perfis.so_tecnica(u):
        atencao = [a for a in atencao if a.get("os")]

    if u.is_superuser:
        blocos.append({
            "icone": "equipe", "titulo": "Equipe", "url": reverse("cadastro:equipe"),
            "valor": User.objects.filter(is_active=True).count(), "detalhe": "acessos ativos",
        })
        hoje_qtd = Historico.objects.filter(data__date=hoje).count()
        blocos.append({
            "icone": "historico", "titulo": "Histórico", "url": reverse("cadastro:historico"),
            "valor": hoje_qtd, "detalhe": "alteração hoje" if hoje_qtd == 1 else "alterações hoje",
        })

    # Atalhos para o que mais se faz no dia a dia
    atalhos = []
    if ve_os:
        atalhos.append({"icone": "ferramenta", "texto": "Nova ordem de serviço", "url": reverse("cadastro:os_nova")})
    if ve_agenda:
        atalhos.append({"icone": "agenda", "texto": "Novo compromisso", "url": reverse("cadastro:compromisso_novo")})
    if u.has_perm(PERM_FINANCEIRO):
        atalhos.append({"icone": "recebimentos", "texto": "Registrar pagamento", "url": reverse("cadastro:recebimentos")})
    if u.has_perm("cadastro.ver_contas_pagar"):
        atalhos.append({"icone": "pagar", "texto": "Nova conta a pagar", "url": reverse("cadastro:conta_nova")})
        atalhos.append({"icone": "financeiro", "texto": "Contas do mês", "url": reverse("cadastro:contas_pagar")})
    if u.has_perm(PERM_CLIENTES):
        atalhos.append({"icone": "clientes", "texto": "Novo cliente", "url": reverse("cadastro:novo_cliente")})
        atalhos.append({"icone": "mapa", "texto": "Mapa de clientes", "url": reverse("cadastro:mapa_clientes")})
    if u.has_perm("cadastro.ver_financeiro_funcionarios"):
        atalhos.append({"icone": "folha", "texto": "Folha do mês", "url": reverse("cadastro:folha_mes")})

    grafico = None
    if entradas_mes is not None or saidas_mes is not None:
        grafico = painel.grafico_barras(meses, entradas_mes, saidas_mes)
    semana = None
    if linhas_receber is not None or contas_abertas is not None:
        semana = painel.agenda_semana(hoje, linhas_receber, contas_abertas)
    recentes = Historico.objects.order_by("-data")[:6] if u.is_superuser else None

    hora = agora.hour
    saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    return render(request, "cadastro/painel.html", {
        "blocos": blocos,
        "atencao": atencao,
        "numeros": numeros,
        "grafico": grafico,
        "semana": semana,
        "hoje_agenda": hoje_agenda,
        "recentes": recentes,
        "atalhos": atalhos,
        "nome_mes": nome_mes,
        "saudacao": saudacao,
        "nome": u.first_name or u.username,
        "data_extenso": f"{DIAS_SEMANA[hoje.weekday()]}, {hoje.day} de {nome_mes} de {hoje.year}",
    })


# @login_required = só quem fez login pode abrir esta página.
# Quem não fez login é mandado para a tela de entrada.
@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def lista_clientes(request):
    """
    Lista de clientes com busca, filtros, contadores e páginas.
    Tudo vem no endereço (?q=...&grupo=comercio&cidade=ibiuna&pagina=2), então dá para
    salvar ou mandar o link de uma lista filtrada.
    """
    busca = request.GET.get("q", "").strip()
    f_grupo = request.GET.get("grupo", "")
    f_validacao = request.GET.get("validacao", "")
    f_cidade = request.GET.get("cidade", "")
    f_forma = request.GET.get("forma", "")
    f_sem_mensal = request.GET.get("sem_mensalidade") == "1"
    f_aviso = request.GET.get("aviso") == "1"

    clientes = Cliente.objects.all()
    if busca:
        # Q permite combinar condições com "ou" ( | ):
        # nome, razão social ou alguma conta Sigma contém o texto.
        clientes = clientes.filter(
            Q(nome__icontains=busca) | Q(razao_social__icontains=busca)
            | Q(instalacoes__conta_sigma__icontains=busca)
        ).distinct()
    clientes = (
        clientes.annotate(primeira_conta=Min("instalacoes__conta_sigma"))
        .order_by(F("primeira_conta").asc(nulls_last=True), "nome")
        .prefetch_related("instalacoes")
    )

    # Monta uma "linha" por cliente com o que a tabela e os filtros precisam
    linhas = []
    for c in clientes:
        insts = list(c.instalacoes.all())
        com_valor = [i.mensalidade for i in insts if i.mensalidade is not None]
        cidade_nome = next((cidade_do_endereco(i.endereco) for i in insts if cidade_do_endereco(i.endereco)), "")
        linhas.append({
            "c": c,
            "contas": [i.conta_sigma for i in insts if i.conta_sigma],
            "cidade": cidade_nome,
            "cidade_chave": _chave(cidade_nome),
            "mensalidade": sum(com_valor, Decimal("0")) if com_valor else None,
            "dia": next((i.dia_vencimento for i in insts if i.dia_vencimento), None),
            "formas": {i.forma_pagamento for i in insts if i.forma_pagamento},
            "aviso": any(i.observacoes for i in insts),
        })

    # Contadores (sobre a busca, antes dos outros filtros)
    contadores = {
        "total": len(linhas),
        "a_confirmar": sum(1 for l in linhas if l["c"].validacao == Validacao.A_CONFIRMAR),
        "confirmado": sum(1 for l in linhas if l["c"].validacao == Validacao.CONFIRMADO),
        "sem_mensalidade": sum(1 for l in linhas if l["mensalidade"] is None),
        "aviso": sum(1 for l in linhas if l["aviso"]),
    }
    cidades = {}
    for l in linhas:
        if l["cidade"]:
            cidades.setdefault(l["cidade_chave"], [l["cidade"], 0])[1] += 1
    cidades = sorted(([k, v[0], v[1]] for k, v in cidades.items()), key=lambda x: -x[2])

    # Filtros
    if f_grupo:
        linhas = [l for l in linhas if l["c"].grupo == f_grupo]
    if f_validacao:
        linhas = [l for l in linhas if l["c"].validacao == f_validacao]
    if f_cidade:
        linhas = [l for l in linhas if l["cidade_chave"] == f_cidade]
    if f_forma:
        linhas = [l for l in linhas if f_forma in l["formas"] or (f_forma == "nao_informada" and not l["formas"])]
    if f_sem_mensal:
        linhas = [l for l in linhas if l["mensalidade"] is None]
    if f_aviso:
        linhas = [l for l in linhas if l["aviso"]]

    pagina = Paginator(linhas, 50).get_page(request.GET.get("pagina"))
    # o resto do endereço (sem a página), para os links de página manterem os filtros
    filtros = request.GET.copy()
    filtros.pop("pagina", None)
    filtrando = any([f_grupo, f_validacao, f_cidade, f_forma, f_sem_mensal, f_aviso])

    return render(request, "cadastro/lista_clientes.html", {
        "pagina": pagina,
        "qtd": len(linhas),
        "busca": busca,
        "contadores": contadores,
        "cidades": cidades,
        "grupos": GrupoCliente.choices,
        "validacoes": Validacao.choices,
        "formas": FormaPagamento.choices,
        "f": {"grupo": f_grupo, "validacao": f_validacao, "cidade": f_cidade, "forma": f_forma,
              "sem_mensalidade": f_sem_mensal, "aviso": f_aviso},
        "filtrando": filtrando,
        "query": filtros.urlencode(),
        "ve_financeiro": request.user.has_perm(PERM_FINANCEIRO),
    })


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def mapa_clientes(request):
    """
    Mapa com os clientes. Os pontos vão para a página em JSON (json_script) e o mapa.js desenha.
    De longe, os clientes se juntam em bolinhas com a quantidade; com zoom, se separam.
    O painel ao lado mostra quantos clientes há em cada cidade e bairro.
    """
    ve_fin = request.user.has_perm(PERM_FINANCEIRO)
    insts = Instalacao.objects.select_related("cliente").order_by("conta_sigma")
    pontos, regioes, sem_local = [], {}, 0
    for inst in insts:
        cidade, bairro = geo.cidade_e_bairro(inst.endereco)
        chave = _chave(cidade) or "sem-cidade"
        r = regioes.setdefault(chave, {"chave": chave, "nome": cidade or "Sem cidade no endereço",
                                       "qtd": 0, "mensal": Decimal("0"), "bairros": {}})
        r["qtd"] += 1
        if inst.mensalidade:
            r["mensal"] += inst.mensalidade
        if bairro:
            b = r["bairros"].setdefault(_chave(bairro), [bairro, 0])
            b[1] += 1
        if inst.latitude is None or inst.longitude is None:
            sem_local += 1
            continue
        pontos.append({
            "lat": float(inst.latitude), "lon": float(inst.longitude),
            "nome": inst.cliente.nome, "conta": inst.conta_sigma,
            "cidade": cidade, "cidade_chave": chave, "bairro": bairro,
            "endereco": inst.endereco,
            "grupo": inst.cliente.grupo, "grupo_nome": inst.cliente.get_grupo_display(),
            "validacao": inst.validacao,
            "precisao": inst.get_precisao_local_display() or "",
            "aproximado": inst.precisao_local in ("bairro", "cidade"),
            "url": inst.cliente.get_absolute_url(),
            "mensalidade": moeda(inst.mensalidade) if (ve_fin and inst.mensalidade is not None) else "",
        })

    total = sum(r["qtd"] for r in regioes.values()) or 1
    lista = []
    for r in sorted(regioes.values(), key=lambda r: -r["qtd"]):
        lista.append({
            "chave": r["chave"], "nome": r["nome"], "qtd": r["qtd"],
            "pct": round(r["qtd"] * 100 / total),
            "mensal": moeda(r["mensal"]) if ve_fin and r["mensal"] else "",
            "bairros": sorted(r["bairros"].values(), key=lambda b: -b[1])[:12],
        })
    grupos = sorted({(p["grupo"], p["grupo_nome"]) for p in pontos}, key=lambda g: g[1])

    return render(request, "cadastro/mapa_clientes.html", {
        "dados": {"pontos": pontos, "foco": request.GET.get("conta", "")},
        "regioes": lista,
        "maior": lista[0]["qtd"] if lista else 1,
        "total": len(insts),
        "no_mapa": len(pontos),
        "aproximados": sum(1 for p in pontos if p["aproximado"]),
        "sem_local": sem_local,
        "grupos": grupos,
    })


def _chave(texto):
    """'São Roque' e 'SÃO ROQUE' viram a mesma chave: 'sao-roque'."""
    import unicodedata
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return "-".join(t.split())


def cidade_do_endereco(endereco):
    """Cidade do endereço do Sigma, com a escrita arrumada ("SÃO ROQUE" -> "São Roque"). Ver geo.py."""
    return geo.cidade_e_bairro(endereco)[0]


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def ficha_cliente(request, pk):
    # Procura o cliente pelo id; se não existir, mostra a página "não encontrado".
    cliente = get_object_or_404(Cliente, pk=pk)

    # Busca TUDO que pertence ao cliente de uma vez:
    # instalações > centrais > partições e zonas, equipamentos, DVRs > câmeras, chips.
    instalacoes = list(
        cliente.instalacoes.prefetch_related(
            "centrais__particoes",
            Prefetch("centrais__zonas", queryset=Zona.objects.select_related("particao")),
            "equipamentos",
            "gravadores__cameras",
            Prefetch(
                "historico_chips",
                queryset=ChipInstalacao.objects.select_related("chip"),
            ),
        )
    )

    # Junta tudo numa lista só, para contar e para achar o que falta conferir.
    centrais, particoes, zonas, equipamentos, gravadores, cameras, chips = (
        [], [], [], [], [], [], []
    )
    for inst in instalacoes:
        equipamentos += inst.equipamentos.all()
        chips += inst.historico_chips.all()
        for central in inst.centrais.all():
            centrais.append(central)
            particoes += central.particoes.all()
            zonas += central.zonas.all()
        for dvr in inst.gravadores.all():
            gravadores.append(dvr)
            cameras += dvr.cameras.all()

    chips_atuais = [c for c in chips if c.data_fim is None]

    todos = [cliente, *instalacoes, *centrais, *particoes, *zonas,
             *equipamentos, *gravadores, *cameras, *chips]
    a_confirmar = sum(1 for item in todos if item.validacao == Validacao.A_CONFIRMAR)

    resumo = {
        "instalacoes": len(instalacoes),
        "zonas": len(zonas),
        "equipamentos": len(equipamentos) + len(centrais),
        "cameras": len(cameras),
        "chips": len(chips_atuais),
        "a_confirmar": a_confirmar,
    }

    # Ordens de serviço do cliente (só para quem vê manutenções)
    ordens = None
    if request.user.has_perm("cadastro.ver_manutencoes"):
        hoje = timezone.localdate()
        ordens = list(cliente.ordens_servico.select_related("instalacao", "tecnico_responsavel", "tipo")[:8])
        for o in ordens:
            o.esta_atrasada = o.atrasada(hoje)

    return render(
        request,
        "cadastro/ficha_cliente.html",
        {"cliente": cliente, "instalacoes": instalacoes, "resumo": resumo, "aba": "tecnico", "ordens": ordens},
    )


# ---------------------------------------------------------------------------
# FORMULÁRIOS (cadastrar e editar pela interface da GR)
#
# Todas seguem o mesmo roteiro:
#   1. Se o pedido é GET (abrir a página): mostra o formulário.
#   2. Se é POST (clicou em Salvar): confere os dados com is_valid().
#      - Deu certo: salva e volta para a ficha do cliente.
#      - Deu erro: mostra o formulário de novo, com as mensagens de erro.
#
# "secoes" é uma lista de (título da seção, formulário) que o template
# formulario.html desenha, uma embaixo da outra.
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def novo_cliente(request):
    if request.method == "POST":
        # prefix separa os campos dos dois formulários na mesma página,
        # porque os dois têm um campo chamado "validacao".
        form_cliente = ClienteForm(request.POST, prefix="cliente")
        form_inst = InstalacaoForm(request.POST, prefix="inst", financeiro=pode_financeiro(request))
        if form_cliente.is_valid() and form_inst.is_valid():
            # atomic: ou salva tudo, ou não salva nada (se der erro no meio).
            with transaction.atomic():
                cliente = form_cliente.save()
                dados = form_inst.cleaned_data
                if dados["conta_sigma"] or dados["endereco"]:
                    inst = form_inst.save(commit=False)  # monta, mas ainda não salva
                    inst.cliente = cliente               # liga ao cliente novo
                    inst.save()
            messages.success(request, f"Cliente {cliente.nome} cadastrado. {getattr(form_inst, 'aviso_mapa', '')}".strip())
            return redirect(cliente)  # vai para a ficha (get_absolute_url)
    else:
        form_cliente = ClienteForm(prefix="cliente")
        form_inst = InstalacaoForm(prefix="inst", financeiro=pode_financeiro(request))

    return render(request, "cadastro/formulario.html", {
        "titulo": "Novo cliente",
        "secoes": [
            ("Dados do cliente", form_cliente),
            ("Primeira instalação (pode deixar em branco e cadastrar depois)", form_inst),
        ],
        "voltar": reverse("cadastro:lista_clientes"),
    })


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    # instance = o cliente que já existe; o formulário vem preenchido com ele.
    form = ClienteForm(request.POST or None, instance=cliente)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dados do cliente atualizados.")
        return redirect(cliente)

    return render(request, "cadastro/formulario.html", {
        "titulo": f"Editar cliente · {cliente.nome}",
        "secoes": [("Dados do cliente", form)],
        "voltar": cliente.get_absolute_url(),
    })


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def nova_instalacao(request, cliente_pk):
    cliente = get_object_or_404(Cliente, pk=cliente_pk)
    form = InstalacaoForm(request.POST or None, cliente=cliente, financeiro=pode_financeiro(request))
    if request.method == "POST" and form.is_valid():
        inst = form.save(commit=False)
        inst.cliente = cliente
        inst.save()
        messages.success(request, f"Instalação cadastrada. {form.aviso_mapa}".strip())
        return redirect(cliente)

    return render(request, "cadastro/formulario.html", {
        "titulo": f"Nova instalação · {cliente.nome}",
        "secoes": [("Dados da instalação", form)],
        "voltar": cliente.get_absolute_url(),
    })


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_instalacao(request, pk):
    inst = get_object_or_404(Instalacao.objects.select_related("cliente"), pk=pk)
    form = InstalacaoForm(request.POST or None, instance=inst, cliente=inst.cliente, financeiro=pode_financeiro(request))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Instalação atualizada. {form.aviso_mapa}".strip())
        return redirect(inst.cliente)

    return render(request, "cadastro/formulario.html", {
        "titulo": f"Editar instalação · conta {inst.conta_sigma or 'sem número'}",
        "secoes": [("Dados da instalação", form)],
        "voltar": inst.cliente.get_absolute_url(),
    })


# ---------------------------------------------------------------------------
# ETAPA 3: central e zonas, equipamentos, DVR e câmeras, chips
# ---------------------------------------------------------------------------

def _pagina(request, titulo, voltar, secoes=(), conjuntos=(), botao="Salvar", menu="clientes", remover=None):
    """
    Desenha o formulario.html. Usada por todas as views abaixo, para não repetir.
    menu:    qual item do menu fica aceso ("clientes", "agenda", "manutencoes")
    remover: endereço do botão "Remover" no rodapé do formulário (opcional)
    """
    return render(request, "cadastro/formulario.html", {
        "titulo": titulo,
        "voltar": voltar,
        "secoes": secoes,        # formulários comuns (um campo embaixo do outro)
        "conjuntos": conjuntos,  # formsets (tabela, uma linha por item)
        "botao": botao,
        "menu": menu,
        "remover": remover,
    })


def _instalacao(pk):
    """Busca a instalação já trazendo o cliente junto (usamos o cliente no 'voltar')."""
    return get_object_or_404(Instalacao.objects.select_related("cliente"), pk=pk)


# ----- Central de alarme, com partições e zonas na mesma página -----

def _formulario_central(request, inst, central=None):
    nova = central is None
    if nova:
        central = Central(instalacao=inst)  # central ainda não salva no banco

    dados = request.POST if request.method == "POST" else None
    form = CentralForm(dados, instance=central, financeiro=pode_financeiro(request))
    particoes = ParticaoFormSet(dados, instance=central, prefix="particoes")
    # form_kwargs: entrega a central para cada linha de zona,
    # assim a lista de partições mostra só as desta central.
    zonas = ZonaFormSet(dados, instance=central, prefix="zonas", form_kwargs={"central": central})

    if dados is not None and form.is_valid() and particoes.is_valid() and zonas.is_valid():
        with transaction.atomic():
            central = form.save()
            particoes.instance = central
            particoes.save()
            zonas.instance = central
            zonas.save()
        messages.success(request, f"Central {central.marca_modelo} salva.")
        return redirect(inst.cliente)

    ajuda_zonas = "Deixe as linhas que não usar em branco. Marque “Remover” para apagar uma zona."
    if nova or not central.particoes.exists():
        ajuda_zonas += " Para ligar zonas a partições: cadastre as partições, salve, e depois volte em Editar."

    return _pagina(
        request,
        titulo=("Nova central" if nova else "Editar central") + f" · conta {inst.conta_sigma or 'sem número'}",
        voltar=inst.cliente.get_absolute_url(),
        secoes=[("Central de alarme", form)],
        conjuntos=[
            {"titulo": "Partições (deixe em branco se a central não for particionada)", "formset": particoes},
            {"titulo": "Zonas", "formset": zonas, "ajuda": ajuda_zonas},
        ],
    )


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def nova_central(request, inst_pk):
    return _formulario_central(request, _instalacao(inst_pk))


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_central(request, pk):
    central = get_object_or_404(Central.objects.select_related("instalacao__cliente"), pk=pk)
    return _formulario_central(request, central.instalacao, central)


# ----- Equipamentos -----

def _formulario_equipamento(request, inst, equipamento=None):
    novo = equipamento is None
    if novo:
        equipamento = Equipamento(instalacao=inst)
    form = EquipamentoForm(request.POST or None, instance=equipamento, financeiro=pode_financeiro(request))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Equipamento salvo.")
        return redirect(inst.cliente)
    return _pagina(
        request,
        titulo=("Novo equipamento" if novo else "Editar equipamento") + f" · conta {inst.conta_sigma or 'sem número'}",
        voltar=inst.cliente.get_absolute_url(),
        secoes=[("Equipamento", form)],
    )


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def novo_equipamento(request, inst_pk):
    return _formulario_equipamento(request, _instalacao(inst_pk))


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_equipamento(request, pk):
    eq = get_object_or_404(Equipamento.objects.select_related("instalacao__cliente"), pk=pk)
    return _formulario_equipamento(request, eq.instalacao, eq)


# ----- DVR/NVR, com as câmeras na mesma página -----

def _formulario_dvr(request, inst, dvr=None):
    novo = dvr is None
    if novo:
        dvr = DVR(instalacao=inst)
    dados = request.POST if request.method == "POST" else None
    form = DVRForm(dados, instance=dvr, financeiro=pode_financeiro(request))
    cameras = CameraFormSet(
        dados, instance=dvr, prefix="cameras", form_kwargs={"financeiro": pode_financeiro(request)}
    )

    if dados is not None and form.is_valid() and cameras.is_valid():
        with transaction.atomic():
            dvr = form.save()
            cameras.instance = dvr
            cameras.save()
        messages.success(request, f"DVR/NVR {dvr.modelo} salvo.")
        return redirect(inst.cliente)

    return _pagina(
        request,
        titulo=("Novo DVR/NVR" if novo else "Editar DVR/NVR") + f" · conta {inst.conta_sigma or 'sem número'}",
        voltar=inst.cliente.get_absolute_url(),
        secoes=[("Gravador", form)],
        conjuntos=[{
            "titulo": "Câmeras",
            "formset": cameras,
            "ajuda": "O número de série acima é do gravador, não das câmeras.",
        }],
    )


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def novo_dvr(request, inst_pk):
    return _formulario_dvr(request, _instalacao(inst_pk))


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_dvr(request, pk):
    dvr = get_object_or_404(DVR.objects.select_related("instalacao__cliente"), pk=pk)
    return _formulario_dvr(request, dvr.instalacao, dvr)


# ----- Chips -----

@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def adicionar_chip(request, inst_pk):
    inst = _instalacao(inst_pk)
    form = AdicionarChipForm(request.POST or None, financeiro=pode_financeiro(request))

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            chip = d["chip_existente"]
            if chip is None:
                # Chip novo: cria na tabela de chips
                chip = Chip.objects.create(
                    operadora=d["operadora"],
                    linha=d["linha"].strip(),
                    iccid=d["iccid"],
                    ip=d["ip"].strip(),
                    imei=d["imei"].strip(),
                    custo_mensal=d.get("custo_mensal"),  # .get: o campo some para quem não vê o financeiro
                    situacao=SituacaoChip.INSTALADO,
                    validacao=d["validacao"],
                )
            else:
                # Chip que já existia: só muda a situação para "instalado"
                chip.situacao = SituacaoChip.INSTALADO
                chip.save(update_fields=["situacao", "atualizado_em"])
            # E registra no histórico: este chip está nesta instalação
            ChipInstalacao.objects.create(
                chip=chip,
                instalacao=inst,
                data_inicio=d["data_inicio"],
                validacao=d["validacao"],
            )
        messages.success(request, f"Chip {chip} ligado à conta {inst.conta_sigma}.")
        return redirect(inst.cliente)

    return _pagina(
        request,
        titulo=f"Adicionar chip · conta {inst.conta_sigma or 'sem número'}",
        voltar=inst.cliente.get_absolute_url(),
        secoes=[("Chip", form)],
    )


def _voltar_do_chip(chip):
    """Para onde voltar depois de editar um chip: a ficha do último cliente dele."""
    ultimo = chip.historico.select_related("instalacao__cliente").order_by("-criado_em").first()
    if ultimo:
        return ultimo.instalacao.cliente.get_absolute_url()
    return reverse("cadastro:lista_clientes")


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def editar_chip(request, pk):
    chip = get_object_or_404(Chip, pk=pk)
    voltar = _voltar_do_chip(chip)
    form = ChipForm(request.POST or None, instance=chip, financeiro=pode_financeiro(request))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dados do chip atualizados.")
        return redirect(voltar)
    return _pagina(request, titulo=f"Editar chip · {chip}", voltar=voltar, secoes=[("Chip", form)])


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def retirar_chip(request, pk):
    # pk aqui é da ligação chip <-> instalação (ChipInstalacao)
    ligacao = get_object_or_404(
        ChipInstalacao.objects.select_related("chip", "instalacao__cliente"), pk=pk
    )
    voltar = ligacao.instalacao.cliente.get_absolute_url()
    form = RetirarChipForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            ligacao.data_fim = form.cleaned_data["data_fim"]
            ligacao.save(update_fields=["data_fim", "atualizado_em"])
            ligacao.chip.situacao = form.cleaned_data["situacao"]
            ligacao.chip.save(update_fields=["situacao", "atualizado_em"])
        messages.success(request, f"Chip {ligacao.chip} retirado. Ele continua no histórico.")
        return redirect(voltar)

    return _pagina(
        request,
        titulo=f"Retirar chip · {ligacao.chip}",
        voltar=voltar,
        secoes=[("Retirada", form)],
        botao="Retirar chip",
    )


# ----- Remover (com página de confirmação) -----

# Quais coisas podem ser removidas por aqui, e o nome que aparece na tela.
REMOVIVEIS = {
    "central": (Central, "a central"),
    "equipamento": (Equipamento, "o equipamento"),
    "dvr": (DVR, "o DVR/NVR"),
    "servico": (Servico, "o serviço"),
    "pagamento": (Pagamento, "o pagamento"),
}


@login_required
@permission_required(PERM_CLIENTES, raise_exception=True)
def remover(request, tipo, pk):
    if tipo not in REMOVIVEIS:
        raise Http404("Tipo desconhecido.")
    modelo, nome = REMOVIVEIS[tipo]
    obj = get_object_or_404(modelo.objects.select_related("instalacao__cliente"), pk=pk)
    cliente = obj.instalacao.cliente
    if tipo in ("servico", "pagamento") and not pode_financeiro(request):
        raise PermissionDenied  # mostra a página "403 Proibido"
    # Serviço é coisa do financeiro: volta para a aba Financeiro.
    if tipo == "servico":
        voltar = reverse("cadastro:financeiro_cliente", args=[cliente.pk])
    elif tipo == "pagamento":
        voltar = reverse("cadastro:recebimentos") + f"?mes={obj.competencia:%Y-%m}"
    else:
        voltar = cliente.get_absolute_url()

    # O que vai junto (para avisar antes de apagar)
    junto = []
    if tipo == "central":
        junto = [f"{obj.zonas.count()} zona(s)", f"{obj.particoes.count()} partição(ões)"]
    elif tipo == "dvr":
        junto = [f"{obj.cameras.count()} câmera(s)"]

    if request.method == "POST":
        texto = str(obj)
        obj.delete()
        messages.success(request, f"Removido: {texto}.")
        return redirect(voltar)

    return render(request, "cadastro/confirmar.html", {
        "titulo": f"Remover {nome}?",
        "objeto": obj,
        "junto": junto,
        "voltar": voltar,
    })


# ---------------------------------------------------------------------------
# FINANCEIRO
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def financeiro_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    instalacoes = list(
        cliente.instalacoes.prefetch_related(
            "centrais__zonas",
            "equipamentos",
            "gravadores__cameras",
            "servicos",
            "pagamentos",
            Prefetch("historico_chips", queryset=ChipInstalacao.objects.select_related("chip")),
        )
    )
    # As contas ficam no financeiro.py; aqui só chamamos e entregamos ao template.
    resumos = [financeiro.resumo_instalacao(inst) for inst in instalacoes]
    return render(request, "cadastro/financeiro_cliente.html", {
        "cliente": cliente,
        "resumos": resumos,
        "total": financeiro.resumo_cliente(resumos),
        "aba": "financeiro",
        "mes_atual": timezone.localdate().strftime("%Y-%m"),
    })


def _formulario_servico(request, inst, servico=None):
    novo = servico is None
    if novo:
        servico = Servico(instalacao=inst)
    form = ServicoForm(request.POST or None, instance=servico)
    voltar = reverse("cadastro:financeiro_cliente", args=[inst.cliente.pk])
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Serviço salvo.")
        return redirect(voltar)
    return _pagina(
        request,
        titulo=("Novo serviço" if novo else "Editar serviço") + f" · conta {inst.conta_sigma or 'sem número'}",
        voltar=voltar,
        secoes=[("Serviço cobrado", form)],
    )


@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def novo_servico(request, inst_pk):
    return _formulario_servico(request, _instalacao(inst_pk))


@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def editar_servico(request, pk):
    servico = get_object_or_404(Servico.objects.select_related("instalacao__cliente"), pk=pk)
    return _formulario_servico(request, servico.instalacao, servico)


# ---------------------------------------------------------------------------
# VALORES: custo e preço de todos os itens de uma instalação numa página só
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def valores_instalacao(request, inst_pk):
    inst = _instalacao(inst_pk)
    voltar = reverse("cadastro:financeiro_cliente", args=[inst.cliente.pk])

    grupos = [
        ("Central de alarme", Central, Central.objects.filter(instalacao=inst)),
        ("Sensores (um por zona)", Zona, Zona.objects.filter(central__instalacao=inst).order_by("central", "numero")),
        ("Equipamentos", Equipamento, inst.equipamentos.all()),
        ("DVR/NVR", DVR, inst.gravadores.all()),
        ("Câmeras", Camera, Camera.objects.filter(dvr__instalacao=inst)),
    ]
    dados = request.POST if request.method == "POST" else None

    conjuntos = []
    for numero, (titulo, modelo, itens) in enumerate(grupos):
        if not itens.exists():
            continue  # grupo vazio não aparece na tela
        formset = VALORES_FORMSETS[modelo](dados, queryset=itens, prefix=f"grupo{numero}")
        conjuntos.append({"titulo": titulo, "formset": formset})

    if dados is not None:
        # confere TODOS (para mostrar todos os erros de uma vez) e só salva se todos estão certos
        validos = [c["formset"].is_valid() for c in conjuntos]
        if all(validos):
            with transaction.atomic():
                for c in conjuntos:
                    c["formset"].save()
            messages.success(request, "Valores salvos.")
            return redirect(voltar)

    return render(request, "cadastro/valores_instalacao.html", {
        "inst": inst,
        "conjuntos": conjuntos,
        "voltar": voltar,
    })


# ---------------------------------------------------------------------------
# FINANCEIRO GERAL: todas as contas da empresa
# ---------------------------------------------------------------------------

@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def financeiro_geral(request):
    instalacoes = (
        Instalacao.objects.select_related("cliente")
        .prefetch_related(
            Prefetch("historico_chips", queryset=ChipInstalacao.objects.select_related("chip")),
        )
    )
    # ?forma=pix ou ?dia=15 (vêm do clique no gráfico / na tabela de dias) filtram a lista de contas
    return render(request, "cadastro/financeiro_geral.html", {
        "geral": financeiro.resumo_geral(
            instalacoes, forma=request.GET.get("forma") or None, dia=request.GET.get("dia") or None,
            ver=request.GET.get("ver") or None),
        "aba_fin": "geral",
    })


# ---------------------------------------------------------------------------
# RECEBIMENTOS: o que foi pago em cada mês
# ---------------------------------------------------------------------------

def _ler_mes(texto):
    """Transforma "2026-11" em (2026, 11). Devolve None se o texto não for um mês válido."""
    try:
        ano, mes = (int(parte) for parte in texto.split("-"))
        date(ano, mes, 1)  # dá erro se o mês não existir (ex.: 2026-13)
        return ano, mes
    except (AttributeError, ValueError):
        return None


@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def recebimentos(request):
    hoje = timezone.localdate()
    # ?mes=2026-11 no endereço escolhe o mês; sem isso, é o mês atual
    ano, mes = _ler_mes(request.GET.get("mes")) or (hoje.year, hoje.month)
    competencia = date(ano, mes, 1)

    instalacoes = Instalacao.objects.select_related("cliente").prefetch_related(
        # to_attr: guarda só o pagamento DESTE mês em inst.pagamentos_do_mes
        Prefetch(
            "pagamentos",
            queryset=Pagamento.objects.filter(competencia=competencia),
            to_attr="pagamentos_do_mes",
        )
    )

    anterior = competencia - timedelta(days=1)            # um dia antes do dia 1 = mês anterior
    proximo = date(ano + mes // 12, mes % 12 + 1, 1)       # dezembro vira janeiro do ano seguinte

    return render(request, "cadastro/recebimentos.html", {
        "rec": financeiro.recebimentos_mes(instalacoes, ano, mes, hoje),
        "mes": f"{ano}-{mes:02d}",
        "anterior": anterior.strftime("%Y-%m"),
        "proximo": proximo.strftime("%Y-%m"),
        "e_mes_atual": (ano, mes) == (hoje.year, hoje.month),
        "aba_fin": "recebimentos",
    })


@login_required
@permission_required(PERM_FINANCEIRO, raise_exception=True)
def registrar_pagamento(request, inst_pk, mes):
    inst = _instalacao(inst_pk)
    lido = _ler_mes(mes)
    if lido is None:
        raise Http404("Mês inválido.")
    ano, numero_mes = lido
    competencia = date(ano, numero_mes, 1)

    # Se já existe pagamento neste mês, a tela edita; senão, cria.
    pagamento = Pagamento.objects.filter(instalacao=inst, competencia=competencia).first()
    novo = pagamento is None
    inicial = {}
    if novo:
        pagamento = Pagamento(instalacao=inst, competencia=competencia)
        # Já vem preenchido com o mais comum: valor da mensalidade, hoje, forma de sempre
        inicial = {
            "valor": inst.mensalidade,
            "data_pagamento": timezone.localdate(),
            "forma": inst.forma_pagamento,
        }

    form = PagamentoForm(request.POST or None, instance=pagamento, initial=inicial)
    voltar = reverse("cadastro:recebimentos") + f"?mes={mes}"
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Pagamento de {financeiro.MESES[numero_mes - 1]} registrado: {inst.cliente.nome}.")
        return redirect(voltar)

    return _pagina(
        request,
        titulo=f"Pagamento de {financeiro.MESES[numero_mes - 1]}/{ano} · conta {inst.conta_sigma} · {inst.cliente.nome}",
        voltar=voltar,
        secoes=[("Pagamento", form)],
        botao="Registrar pagamento" if novo else "Salvar",
    )


# ---------------------------------------------------------------------------
# EQUIPE: criar e editar os acessos, só para administradores
# ---------------------------------------------------------------------------

def so_administrador(view):
    """
    Decorator próprio (como o @login_required): só deixa passar administradores.
    Quem não é administrador recebe a página "403 Proibido".
    """
    @wraps(view)
    @login_required
    def protegida(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return protegida


def _registrar_acesso(acao, usuario, mudancas):
    """Mudanças de acesso também vão para o histórico (quem criou, trocou perfil, bloqueou...)."""
    registrar(acao, "acesso", usuario.pk, usuario.username, mudancas)


@so_administrador
def equipe(request):
    usuarios = list(User.objects.order_by("-is_active", "username").prefetch_related("groups"))
    for u in usuarios:
        u.perfil_nome = perfis.NOMES.get(perfis.perfil_de(u), "Sem perfil")
    return render(request, "cadastro/equipe.html", {"usuarios": usuarios})


@so_administrador
def novo_usuario(request):
    form = NovoUsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            usuario = form.save()  # cria o usuário com a senha já protegida (criptografada)
            perfis.aplicar_perfil(usuario, form.cleaned_data["perfil"])
            _registrar_acesso("criou", usuario, [
                {"campo": "Perfil", "antes": "—", "depois": perfis.NOMES[form.cleaned_data["perfil"]]},
            ])
        messages.success(request, f"Acesso de {usuario.username} criado. Ele já pode entrar pela tela da GR.")
        return redirect("cadastro:equipe")
    return _pagina(
        request,
        titulo="Novo acesso",
        voltar=reverse("cadastro:equipe"),
        secoes=[("Dados do acesso", form)],
        botao="Criar acesso",
    )


@so_administrador
def editar_usuario(request, pk):
    usuario = get_object_or_404(User, pk=pk)
    eu_mesmo = usuario == request.user
    perfil_antes = perfis.perfil_de(usuario)
    ativo_antes = usuario.is_active
    nome_antes = usuario.first_name
    form = EditarUsuarioForm(request.POST or None, instance=usuario, editando_a_si_mesmo=eu_mesmo)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            mudancas = []
            if usuario.first_name != nome_antes:
                mudancas.append({"campo": "Nome", "antes": nome_antes or "—", "depois": usuario.first_name or "—"})
            if usuario.is_active != ativo_antes:
                mudancas.append({"campo": "Acesso ativo", "antes": "Sim" if ativo_antes else "Não",
                                 "depois": "Sim" if usuario.is_active else "Não"})
            if not eu_mesmo and form.cleaned_data["perfil"] != perfil_antes:
                perfis.aplicar_perfil(usuario, form.cleaned_data["perfil"])
                mudancas.append({"campo": "Perfil", "antes": perfis.NOMES.get(perfil_antes, "Sem perfil"),
                                 "depois": perfis.NOMES[form.cleaned_data["perfil"]]})
            if mudancas:
                _registrar_acesso("editou", usuario, mudancas)
        messages.success(request, f"Acesso de {usuario.username} atualizado.")
        return redirect("cadastro:equipe")
    return _pagina(
        request,
        titulo=f"Editar acesso · {usuario.username}",
        voltar=reverse("cadastro:equipe"),
        secoes=[("Acesso", form)],
    )


@so_administrador
def trocar_senha_usuario(request, pk):
    usuario = get_object_or_404(User, pk=pk)
    form = TrocarSenhaForm(usuario, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        # Registra QUE a senha foi trocada (nunca a senha em si)
        _registrar_acesso("editou", usuario, [{"campo": "Senha", "antes": "•••", "depois": "trocada"}])
        if usuario == request.user:
            # trocou a própria senha: mantém a pessoa logada
            update_session_auth_hash(request, usuario)
        messages.success(request, f"Senha de {usuario.username} trocada.")
        return redirect("cadastro:equipe")
    return _pagina(
        request,
        titulo=f"Trocar senha · {usuario.username}",
        voltar=reverse("cadastro:equipe"),
        secoes=[("Nova senha", form)],
        botao="Trocar senha",
    )


# ---------------------------------------------------------------------------
# HISTÓRICO: quem mudou o quê (só administradores)
# ---------------------------------------------------------------------------

@so_administrador
def historico(request):
    filtros = {
        "usuario": request.GET.get("usuario", ""),
        "tipo": request.GET.get("tipo", ""),
        "cliente": request.GET.get("cliente", ""),
        "busca": request.GET.get("busca", "").strip(),
        "de": request.GET.get("de", ""),
        "ate": request.GET.get("ate", ""),
    }
    registros = Historico.objects.all()
    if filtros["usuario"]:
        registros = registros.filter(usuario_nome=filtros["usuario"])
    if filtros["tipo"]:
        registros = registros.filter(tipo=filtros["tipo"])
    if filtros["cliente"]:
        registros = registros.filter(cliente_id=filtros["cliente"])
    if filtros["busca"]:
        registros = registros.filter(
            Q(objeto_texto__icontains=filtros["busca"]) | Q(cliente_nome__icontains=filtros["busca"])
        )
    if filtros["de"]:
        registros = registros.filter(data__date__gte=filtros["de"])
    if filtros["ate"]:
        registros = registros.filter(data__date__lte=filtros["ate"])

    # Paginator: mostra 50 por página, para a página não ficar enorme
    pagina = Paginator(registros, 50).get_page(request.GET.get("pagina"))
    # repete os filtros nos links de "próxima página"
    filtros_url = urlencode({chave: valor for chave, valor in filtros.items() if valor})

    return render(request, "cadastro/historico.html", {
        "pagina": pagina,
        "filtros": filtros,
        "filtros_url": filtros_url,
        "usuarios": Historico.objects.order_by("usuario_nome").values_list("usuario_nome", flat=True).distinct(),
        "tipos": Historico.objects.order_by("tipo").values_list("tipo", flat=True).distinct(),
        "cliente_nome": Historico.objects.filter(cliente_id=filtros["cliente"]).values_list("cliente_nome", flat=True).first() if filtros["cliente"] else "",
    })

