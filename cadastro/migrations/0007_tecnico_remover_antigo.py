# Passo 2 do módulo de OS, parte 3 de 3: LIMPAR.
#
# Toda OS já tem o técnico no campo novo (ou ficou "a definir" com o nome
# guardado no histórico, migração 0006). O campo antigo pode sair.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0006_tecnico_usuario_copiar"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="ordemservico",
            name="tecnico",
        ),
    ]
