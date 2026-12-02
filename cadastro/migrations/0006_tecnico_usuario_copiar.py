# Passo 2 do módulo de OS, parte 2 de 3: COPIAR.
#
# Para cada OS com técnico, pega o LOGIN que está na ficha do funcionário
# (campo "Login no sistema") e coloca no "tecnico_responsavel".
#
# Funcionário SEM login: não dá para saber qual é o usuário dele. A OS fica
# "a definir" e o nome do técnico antigo é guardado no HISTÓRICO da OS,
# para não se perder (decisão D, 02/12/2026).

from django.db import migrations


def copiar_tecnicos(apps, schema_editor):
    OrdemServico = apps.get_model("cadastro", "OrdemServico")
    Historico = apps.get_model("cadastro", "Historico")

    for os in OrdemServico.objects.filter(tecnico__isnull=False).select_related("tecnico", "cliente"):
        if os.tecnico.usuario_id:
            os.tecnico_responsavel_id = os.tecnico.usuario_id
            # update_fields: grava só este campo, sem mexer em "atualizado em"
            os.save(update_fields=["tecnico_responsavel"])
        else:
            Historico.objects.create(
                usuario=None,
                usuario_nome="sistema",
                acao="editou",
                tipo="ordem de serviço",
                objeto_id=str(os.pk),
                objeto_texto=f"OS {os.numero}",
                cliente_id=str(os.cliente_id),
                cliente_nome=os.cliente.nome,
                alteracoes=[{
                    "campo": "Técnico",
                    "antes": os.tecnico.nome,
                    "depois": "a definir (o funcionário não tinha login no sistema)",
                }],
            )


def desfazer(apps, schema_editor):
    """Para voltar atrás: do login, acha de novo a ficha do funcionário ligada a ele."""
    OrdemServico = apps.get_model("cadastro", "OrdemServico")
    Funcionario = apps.get_model("cadastro", "Funcionario")
    for os in OrdemServico.objects.filter(tecnico_responsavel__isnull=False):
        funcionario = Funcionario.objects.filter(usuario_id=os.tecnico_responsavel_id).first()
        if funcionario:
            os.tecnico = funcionario
            os.save(update_fields=["tecnico"])


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0005_tecnico_usuario_campo"),
    ]

    operations = [
        migrations.RunPython(copiar_tecnicos, desfazer),
    ]
