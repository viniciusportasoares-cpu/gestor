# Passo 1 do módulo de OS, parte 1 de 3: ACRESCENTAR.
#
# Cria a tabela de tipos de OS e um campo PROVISÓRIO "tipo_novo" na OS,
# vazio por enquanto. O campo antigo "tipo" (texto) continua lá, intacto.
# Nada é apagado aqui.

import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="TipoOS",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("nome", models.CharField(error_messages={"unique": "Já existe um tipo com esse nome."},
                                          max_length=60, unique=True, verbose_name="Nome")),
                ("cor", models.CharField(choices=[("azul", "Azul"), ("verde", "Verde"), ("laranja", "Laranja"),
                                                  ("roxo", "Roxo"), ("cinza", "Cinza")],
                                         default="cinza", help_text="Só para achar o tipo mais rápido na lista de OS.",
                                         max_length=10, verbose_name="Cor na lista")),
                ("ativo", models.BooleanField(default=True, help_text="Desmarque para não aparecer mais nas OS novas. "
                                              "As antigas continuam com ele.", verbose_name="Ativo")),
                ("criado_em", models.DateTimeField(auto_now_add=True, verbose_name="Criado em")),
                ("atualizado_em", models.DateTimeField(auto_now=True, verbose_name="Atualizado em")),
            ],
            options={
                "verbose_name": "tipo de OS",
                "verbose_name_plural": "tipos de OS",
                "ordering": ["nome"],
            },
        ),
        # Provisório: pode ficar vazio (null) até a migração 0003 preencher
        migrations.AddField(
            model_name="ordemservico",
            name="tipo_novo",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="+", to="cadastro.tipoos"),
        ),
    ]
