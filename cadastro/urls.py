"""
GR Tático - endereços das páginas do app cadastro (arquivo urls.py).

Cada path() liga um endereço a uma view:
  ""                   -> lista de clientes (a página inicial do site)
  "clientes/<id>/"     -> ficha completa de um cliente
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views, views_agenda, views_pagar, views_rh

# Nome do "grupo" de endereços. Nos templates usamos, por exemplo,
# {% url 'cadastro:ficha_cliente' cliente.pk %}
app_name = "cadastro"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("clientes/", views.lista_clientes, name="lista_clientes"),
    path("clientes/mapa/", views.mapa_clientes, name="mapa_clientes"),
    path("clientes/novo/", views.novo_cliente, name="novo_cliente"),
    path("clientes/<uuid:pk>/", views.ficha_cliente, name="ficha_cliente"),
    path("clientes/<uuid:pk>/editar/", views.editar_cliente, name="editar_cliente"),
    path("clientes/<uuid:cliente_pk>/instalacoes/nova/", views.nova_instalacao, name="nova_instalacao"),
    path("instalacoes/<uuid:pk>/editar/", views.editar_instalacao, name="editar_instalacao"),

    # Etapa 3: tudo o que fica dentro de uma instalação
    path("instalacoes/<uuid:inst_pk>/centrais/nova/", views.nova_central, name="nova_central"),
    path("centrais/<uuid:pk>/editar/", views.editar_central, name="editar_central"),
    path("instalacoes/<uuid:inst_pk>/equipamentos/novo/", views.novo_equipamento, name="novo_equipamento"),
    path("equipamentos/<uuid:pk>/editar/", views.editar_equipamento, name="editar_equipamento"),
    path("instalacoes/<uuid:inst_pk>/dvrs/novo/", views.novo_dvr, name="novo_dvr"),
    path("dvrs/<uuid:pk>/editar/", views.editar_dvr, name="editar_dvr"),
    path("instalacoes/<uuid:inst_pk>/chips/adicionar/", views.adicionar_chip, name="adicionar_chip"),
    path("chips/<uuid:pk>/editar/", views.editar_chip, name="editar_chip"),
    path("chips/retirar/<uuid:pk>/", views.retirar_chip, name="retirar_chip"),
    path("remover/<str:tipo>/<uuid:pk>/", views.remover, name="remover"),

    # Financeiro
    path("clientes/<uuid:pk>/financeiro/", views.financeiro_cliente, name="financeiro_cliente"),
    path("instalacoes/<uuid:inst_pk>/servicos/novo/", views.novo_servico, name="novo_servico"),
    path("servicos/<uuid:pk>/editar/", views.editar_servico, name="editar_servico"),
    path("instalacoes/<uuid:inst_pk>/valores/", views.valores_instalacao, name="valores_instalacao"),
    path("financeiro/", views.financeiro_geral, name="financeiro_geral"),
    path("financeiro/recebimentos/", views.recebimentos, name="recebimentos"),
    path("financeiro/pagar/", views_pagar.contas_pagar, name="contas_pagar"),
    path("financeiro/pagar/nova/", views_pagar.conta_nova, name="conta_nova"),
    path("financeiro/pagar/<uuid:pk>/editar/", views_pagar.conta_editar, name="conta_editar"),
    path("financeiro/pagar/<uuid:pk>/paga/", views_pagar.conta_paga, name="conta_paga"),
    path("financeiro/pagar/<uuid:pk>/remover/", views_pagar.conta_remover, name="conta_remover"),
    path("financeiro/pagar/<str:mes>/abrir/", views_pagar.abrir, name="abrir_mes_pagar"),
    path("financeiro/pagar/fornecedores/", views_pagar.fornecedores, name="fornecedores"),
    path("financeiro/pagar/fornecedores/novo/", views_pagar.fornecedor_novo, name="fornecedor_novo"),
    path("financeiro/pagar/fornecedores/<uuid:pk>/", views_pagar.fornecedor_ficha, name="fornecedor_ficha"),
    path("financeiro/pagar/fornecedores/<uuid:pk>/editar/", views_pagar.fornecedor_editar, name="fornecedor_editar"),
    path("financeiro/pagar/parcelamentos/", views_pagar.acordos, name="acordos"),
    path("financeiro/pagar/parcelamentos/novo/", views_pagar.acordo_novo, name="acordo_novo"),
    path(
        "instalacoes/<uuid:inst_pk>/pagamentos/<str:mes>/",
        views.registrar_pagamento,
        name="registrar_pagamento",
    ),

    # Agenda (comercial, financeiro e técnica) e ordens de serviço
    path("agenda/", views_agenda.agenda, name="agenda"),
    path("agenda/novo/", views_agenda.compromisso_novo, name="compromisso_novo"),
    path("agenda/<uuid:pk>/editar/", views_agenda.compromisso_editar, name="compromisso_editar"),
    path("agenda/<uuid:pk>/remover/", views_agenda.compromisso_remover, name="compromisso_remover"),
    path("agenda/<uuid:pk>/feito/", views_agenda.compromisso_feito, name="compromisso_feito"),
    path("manutencoes/", views_agenda.manutencoes, name="manutencoes"),
    path("manutencoes/nova/", views_agenda.os_nova, name="os_nova"),
    path("manutencoes/<uuid:pk>/", views_agenda.os_ficha, name="os_ficha"),
    path("manutencoes/<uuid:pk>/editar/", views_agenda.os_editar, name="os_editar"),
    path("manutencoes/<uuid:pk>/concluir/", views_agenda.os_concluir, name="os_concluir"),
    path("manutencoes/<uuid:pk>/remover/", views_agenda.os_remover, name="os_remover"),
    path("manutencoes/tipos/", views_agenda.tipos_os, name="tipos_os"),
    path("manutencoes/tipos/novo/", views_agenda.tipo_os_novo, name="tipo_os_novo"),
    path("manutencoes/tipos/<uuid:pk>/editar/", views_agenda.tipo_os_editar, name="tipo_os_editar"),

    # Equipe (só administradores)
    path("equipe/", views.equipe, name="equipe"),
    path("equipe/novo/", views.novo_usuario, name="novo_usuario"),
    path("equipe/<int:pk>/editar/", views.editar_usuario, name="editar_usuario"),
    path("equipe/<int:pk>/senha/", views.trocar_senha_usuario, name="trocar_senha_usuario"),
    path("historico/", views.historico, name="historico"),

    # RH: funcionários e folha
    path("funcionarios/", views_rh.funcionarios, name="funcionarios"),
    path("funcionarios/novo/", views_rh.funcionario_novo, name="funcionario_novo"),
    path("funcionarios/<uuid:pk>/", views_rh.funcionario_ficha, name="funcionario_ficha"),
    path("funcionarios/<uuid:pk>/editar/", views_rh.funcionario_editar, name="funcionario_editar"),
    path("funcionarios/folha/", views_rh.folha_mes, name="folha_mes"),
    path("funcionarios/folha/<str:mes>/abrir/", views_rh.folha_abrir, name="folha_abrir"),
    path("funcionarios/folha/<str:mes>/recalcular/", views_rh.folha_recalcular, name="folha_recalcular"),
    path("funcionarios/folha/<str:mes>/planilha/", views_rh.folha_planilha, name="folha_planilha"),
    path("funcionarios/valores/", views_rh.valores_folha, name="valores_folha"),

    # Entrar e sair: telas prontas do Django, com o nosso template
    path(
        "entrar/",
        auth_views.LoginView.as_view(
            template_name="cadastro/entrar.html",
            redirect_authenticated_user=True,   # quem já entrou vai direto para o site
            next_page="cadastro:inicio",
        ),
        name="entrar",
    ),
    path("sair/", auth_views.LogoutView.as_view(next_page="cadastro:entrar"), name="sair"),
]
