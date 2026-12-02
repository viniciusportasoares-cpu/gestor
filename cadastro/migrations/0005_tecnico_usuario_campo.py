# Passo 2 do módulo de OS, parte 1 de 3: ACRESCENTAR.
#
# Cria o campo "tecnico_responsavel" na OS, apontando para o LOGIN (usuário).
# Ele nasce vazio. O campo antigo "tecnico" (ficha de Funcionário) continua lá.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0004_tipoos_trocar_campo"),
        # A tabela de usuários vem do Django (app "auth"): esta migração depende dela
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="ordemservico",
            name="tecnico_responsavel",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="os_como_tecnico", to=settings.AUTH_USER_MODEL,
                                    verbose_name="Técnico"),
        ),
    ]
