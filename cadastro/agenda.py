"""
GR Tático - o que aparece na agenda (arquivo agenda.py).

A agenda junta DUAS coisas num calendário só:
  1. Compromissos: visitas, reuniões, cobranças (tabela Compromisso)
  2. Ordens de serviço com dia marcado (tabela OrdemServico)

Este arquivo só monta as listas; quem desenha a tela é o template.
Fica separado das views porque o painel inicial também usa.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Q
from django.urls import reverse

from . import perfis
from .models import Compromisso, OrdemServico, SetorAgenda, SituacaoOS

DIAS_CURTOS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
# Calendário começando no domingo, como os calendários de parede do Brasil
CALENDARIO = calendar.Calendar(firstweekday=6)


def somar_meses(d, meses):
    """10/01 + 1 mês = 10/02. Se o dia não existe (31/02), usa o último dia do mês."""
    total = d.month - 1 + meses
    ano, mes = d.year + total // 12, total % 12 + 1
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def _hora(h):
    return f"{h:%H:%M}" if h else ""


def regra_do_perfil(usuario):
    """
    O que a pessoa pode ver da agenda, para passar ao itens_entre(**...).
    Técnico: só o setor Técnico (OS e compromissos dele), sem o Geral.
    Outros perfis: nada muda ({}), veem tudo.
    """
    if perfis.so_tecnica(usuario):
        return {"setor": SetorAgenda.TECNICO, "com_geral": False}
    return {}


def itens_entre(inicio, fim, hoje, ver_os=True, setor="", usuario=None, com_geral=True):
    """
    Tudo o que está na agenda de `inicio` até `fim` (incluindo os dois dias).
    Devolve {data: [item, item...]}, cada dia já em ordem de hora.

    setor:     "" = todos; "comercial", "financeiro", "tecnico" ou "geral"
    com_geral: escolher um setor também mostra os compromissos "Geral".
               False = só o setor escolhido (é o que o perfil Técnico vê).
    usuario:   se vier, só o que é DESSA pessoa (responsável ou técnico da OS)
    """
    dias = defaultdict(list)

    comps = Compromisso.objects.filter(data__range=(inicio, fim)).select_related("cliente", "responsavel")
    if setor:
        comps = comps.filter(setor__in=[setor, SetorAgenda.GERAL] if com_geral else [setor])
    if usuario is not None:
        comps = comps.filter(responsavel=usuario)
    for c in comps:
        dias[c.data].append({
            "tipo": "compromisso",
            "setor": c.setor,
            "setor_nome": c.get_setor_display(),
            "hora": _hora(c.hora_inicio),
            "hora_fim": _hora(c.hora_fim),
            "texto": c.titulo,
            "detalhe": " · ".join(filter(None, [
                c.cliente.nome if c.cliente_id else "",
                (c.responsavel.get_full_name() or c.responsavel.username) if c.responsavel_id else "",
                c.local,
            ])),
            "feito": c.concluido,
            "atrasado": not c.concluido and c.data < hoje,
            "url": reverse("cadastro:compromisso_editar", args=[c.pk]),
            "id": c.pk,
        })

    # As OS entram como setor "Técnico"
    if ver_os and setor in ("", SetorAgenda.TECNICO):
        ordens = (OrdemServico.objects.filter(data_agendada__range=(inicio, fim))
                  .exclude(situacao=SituacaoOS.CANCELADA)
                  .select_related("cliente", "instalacao", "tecnico_responsavel", "tipo"))
        if usuario is not None:
            ordens = ordens.filter(filtro_meus(usuario))
        for o in ordens:
            conta = o.instalacao.conta_sigma if o.instalacao_id else ""
            dias[o.data_agendada].append({
                "tipo": "os",
                "setor": SetorAgenda.TECNICO,
                "setor_nome": "Técnico",
                "hora": _hora(o.hora_agendada),
                "hora_fim": "",
                "texto": f"OS {o.numero} · {o.cliente.nome}",
                "detalhe": " · ".join(filter(None, [
                    o.tipo.nome, f"conta {conta}" if conta else "",
                    o.nome_tecnico.split()[0] if o.tecnico_responsavel_id else "sem técnico",
                ])),
                "feito": o.situacao == SituacaoOS.CONCLUIDA,
                "atrasado": o.atrasada(hoje),
                "urgente": o.prioridade == "urgente",
                "url": reverse("cadastro:os_ficha", args=[o.pk]),
                "id": o.pk,
            })

    # Dentro do dia: primeiro o que é "dia todo" (sem hora), depois por hora
    for lista in dias.values():
        lista.sort(key=lambda i: (i["hora"] != "", i["hora"], i["texto"]))
    return dias


def rotulo_dia(d, hoje):
    if d == hoje:
        return "Hoje"
    if d == hoje + timedelta(days=1):
        return "Amanhã"
    return f"{DIAS_CURTOS[d.weekday()]} {d:%d/%m}"


def grade_do_mes(ano, mes, hoje, itens, limite=4):
    """
    As semanas do mês para desenhar o calendário (domingo a sábado).
    Dias do mês anterior/seguinte aparecem apagados ("fora").
    """
    semanas = []
    for semana in CALENDARIO.monthdatescalendar(ano, mes):
        linha = []
        for d in semana:
            todos = itens.get(d, [])
            linha.append({
                "data": d,
                "fora": d.month != mes,
                "hoje": d == hoje,
                "fim_de_semana": d.weekday() >= 5,
                "itens": todos[:limite],
                "mais": max(0, len(todos) - limite),
            })
        semanas.append(linha)
    return semanas


def proximos_dias(hoje, itens, quantos=7):
    """Lista "Hoje, Amanhã, Qua 09/12..." só com os dias que têm alguma coisa."""
    dias = []
    for n in range(quantos):
        d = hoje + timedelta(days=n)
        if itens.get(d):
            dias.append({"data": d, "rotulo": rotulo_dia(d, hoje), "itens": itens[d]})
    return dias


def filtro_meus(usuario):
    """Q para achar as OS de quem está logado (o técnico da OS é o próprio login)."""
    return Q(tecnico_responsavel=usuario)
