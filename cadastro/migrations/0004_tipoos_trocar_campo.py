# Passo 1 do módulo de OS, parte 3 de 3: LIMPAR.
#
# Agora que toda OS tem o "tipo_novo" preenchido (migração 0003),
# o campo antigo de texto sai e o novo assume o nome "tipo".

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0003_tipoos_copiar_dados"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="ordemservico",
            name="tipo",
        ),
        migrations.RenameField(
            model_name="ordemservico",
            old_name="tipo_novo",
            new_name="tipo",
        ),
        # Agora o tipo é obrigatório (toda OS já tem um)
        migrations.AlterField(
            model_name="ordemservico",
            name="tipo",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="ordens",
                                    to="cadastro.tipoos", verbose_name="Tipo"),
        ),
        # Decisão C: qualquer tipo pode se repetir, não só a preventiva
        migrations.AlterField(
            model_name="ordemservico",
            name="repetir_meses",
            field=models.PositiveSmallIntegerField(
                blank=True, null=True,
                help_text="Ao concluir, o site já abre a próxima. Ex.: preventiva a cada 6 meses.",
                validators=[django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(24)],
                verbose_name="Repetir a cada (meses)",
            ),
        ),
    ]
