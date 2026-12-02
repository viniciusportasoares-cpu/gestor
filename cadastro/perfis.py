"""
GR Tático - perfis de acesso (arquivo perfis.py).

Cada pessoa tem UM perfil. O perfil decide o que ela pode ver:

  Admin       tudo (inclusive Equipe e Histórico)
  Comercial   clientes + financeiro dos clientes
  Financeiro  clientes + financeiro dos clientes + financeiro dos funcionários + contas a pagar
  RH          funcionários: cadastro, lançamentos do mês e salários
  Técnico     agenda e ordens de serviço (instalações e manutenções)

Agenda e manutenções aparecem para Comercial, Financeiro e Técnico.
O Técnico NÃO vê CPF, e-mail, telefone nem valores do cliente (LGPD):
na ordem de serviço ele vê só o nome, a conta e o endereço.

Por baixo, cada perfil (menos o Admin) é um GRUPO do Django com algumas
PERMISSÕES ("chaves"). O Admin é o "superusuário", que tem todas as chaves.
Para mudar o que um perfil pode fazer, basta mudar a lista PERFIS abaixo
e rodar:  python manage.py criar_grupos
"""

from django.contrib.auth.models import Group, Permission, User

ADMIN = "admin"

# perfil: (nome do grupo, chaves que o grupo recebe)
PERFIS = {
    "comercial": ("Comercial", ["ver_clientes", "ver_financeiro", "ver_agenda", "ver_manutencoes"]),
    "financeiro": ("Financeiro", ["ver_clientes", "ver_financeiro", "ver_financeiro_funcionarios",
                                  "ver_contas_pagar", "ver_agenda", "ver_manutencoes"]),
    "rh": ("RH", ["ver_funcionarios", "ver_financeiro_funcionarios"]),
    "tecnico": ("Técnico", ["ver_agenda", "ver_manutencoes"]),
    # Só na demonstração: quem vem conhecer o sistema vê tudo, menos Equipe e Histórico
    "visitante": ("Visitante", ["ver_clientes", "ver_financeiro", "ver_funcionarios",
                                "ver_financeiro_funcionarios", "ver_contas_pagar",
                                "ver_agenda", "ver_manutencoes"]),
}

# opções que aparecem na tela Equipe
OPCOES = [
    (ADMIN, "Admin (tudo, inclusive Equipe e Histórico)"),
    ("comercial", "Comercial (clientes e financeiro dos clientes)"),
    ("financeiro", "Financeiro (clientes, financeiro, financeiro dos funcionários e contas a pagar)"),
    ("rh", "RH (funcionários, lançamentos e salários)"),
    ("tecnico", "Técnico (agenda e ordens de serviço)"),
    ("visitante", "Visitante (vê tudo menos Equipe e Histórico, para conhecer o sistema)"),
]
NOMES = {chave: texto.split(" (")[0] for chave, texto in OPCOES}


def garantir_grupos():
    """Cria os grupos que faltam e deixa as chaves de cada um exatamente como em PERFIS."""
    grupos = {}
    for chave, (nome, codigos) in PERFIS.items():
        grupo, _ = Group.objects.get_or_create(name=nome)
        permissoes = Permission.objects.filter(content_type__app_label="cadastro", codename__in=codigos)
        grupo.permissions.set(permissoes)
        grupos[chave] = grupo
    return grupos


def tecnicos():
    """
    Quem pode ser o técnico de uma OS: os logins ATIVOS com o perfil Técnico.
    Usado no formulário da OS e no filtro da lista de manutenções.
    """
    return (User.objects.filter(is_active=True, groups__name=PERFIS["tecnico"][0])
            .order_by("first_name", "username"))


def perfil_de(usuario):
    """Qual é o perfil da pessoa ("admin", "comercial"...), ou None se não tem."""
    if usuario.is_superuser:
        return ADMIN
    nomes = set(usuario.groups.values_list("name", flat=True))
    for chave, (nome, _) in PERFIS.items():
        if nome in nomes:
            return chave
    return None


def so_tecnica(usuario):
    """
    True para quem tem o perfil Técnico. Na agenda e no painel essa pessoa vê
    só o que é da técnica: as OS e os compromissos do setor Técnico. Nada do
    Comercial, do Financeiro nem do Geral. Os outros perfis veem tudo.
    """
    return perfil_de(usuario) == "tecnico"


def aplicar_perfil(usuario, perfil):
    """Troca o perfil da pessoa: tira dos grupos de perfil e coloca no novo."""
    grupos = garantir_grupos()
    usuario.groups.remove(*grupos.values())
    usuario.is_superuser = usuario.is_staff = perfil == ADMIN
    usuario.save(update_fields=["is_superuser", "is_staff"])
    if perfil in grupos:
        usuario.groups.add(grupos[perfil])
