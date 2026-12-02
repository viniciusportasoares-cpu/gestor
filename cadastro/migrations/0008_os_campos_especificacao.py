# Passo 3 do módulo de OS, parte 1 de 2: ESTRUTURA.
#
# - Renomeia 3 campos para os nomes da especificação. RenameField só troca o
#   nome da coluna: o texto guardado em cada OS continua o mesmo.
# - Cria 3 campos novos: prevista_cobranca (sim/não), inicio e fim (data e hora
#   reais). As OS antigas ficam com "não" e com início/fim vazios.
# - Atualiza a lista de situações (sai "Aguardando data"). A lista não fica
#   gravada no banco, só no código; quem muda as OS é a migração 0009.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0007_tecnico_remover_antigo"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(model_name="ordemservico", old_name="motivo", new_name="problema_relatado"),
        migrations.RenameField(model_name="ordemservico", old_name="solucao", new_name="servico_realizado"),
        migrations.RenameField(model_name="ordemservico", old_name="aberta_por", new_name="criado_por"),
        migrations.AlterField(
            model_name="ordemservico",
            name="problema_relatado",
            field=models.TextField(help_text="Ex.: Sensor da cozinha disparando à noite; instalar 4 câmeras.",
                                   verbose_name="Problema relatado"),
        ),
        # Só o nome que aparece no histórico ("Criado por"); não muda nada no banco
        migrations.AlterField(
            model_name="ordemservico",
            name="criado_por",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="+", to=settings.AUTH_USER_MODEL, verbose_name="Criado por"),
        ),
        migrations.AlterField(
            model_name="ordemservico",
            name="servico_realizado",
            field=models.TextField(blank=True, verbose_name="Serviço realizado"),
        ),
        migrations.AddField(
            model_name="ordemservico",
            name="prevista_cobranca",
            field=models.BooleanField(
                default=False,
                help_text="Marque se este serviço deve ser cobrado do cliente. O valor quem decide é o Financeiro.",
                verbose_name="Prevista cobrança",
            ),
        ),
        migrations.AddField(
            model_name="ordemservico",
            name="inicio",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Início do atendimento"),
        ),
        migrations.AddField(
            model_name="ordemservico",
            name="fim",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Fim do atendimento"),
        ),
        migrations.AlterField(
            model_name="ordemservico",
            name="situacao",
            field=models.CharField(
                choices=[("agendada", "Agendada"), ("andamento", "Em andamento"), ("concluida", "Concluída"),
                         ("pendente", "Pendente"), ("cancelada", "Cancelada")],
                default="agendada", max_length=12, verbose_name="Situação",
            ),
        ),
    ]
