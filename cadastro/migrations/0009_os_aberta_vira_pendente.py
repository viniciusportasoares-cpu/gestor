# Passo 3 do módulo de OS, parte 2 de 2: DADOS.
#
# A situação "Aguardando data" (valor "aberta") deixou de existir.
# Essas OS ainda não têm dia marcado: viram "Pendente", e assim aparecem na
# lista de pendentes para alguém marcar o dia (decisão B, 02/12/2026).
#
# update() muda direto no banco, sem passar pelo save(): não mexe em
# "atualizado em" nem no número da OS.

from django.db import migrations


def aberta_vira_pendente(apps, schema_editor):
    OrdemServico = apps.get_model("cadastro", "OrdemServico")
    OrdemServico.objects.filter(situacao="aberta").update(situacao="pendente")


def desfazer(apps, schema_editor):
    # Não dá para saber quais Pendentes eram "Aguardando data" antes (já havia
    # Pendentes de verdade). Voltando atrás, elas continuam Pendente: nenhum
    # dado se perde, só a situação fica como está.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0008_os_campos_especificacao"),
    ]

    operations = [
        migrations.RunPython(aberta_vira_pendente, desfazer),
    ]
