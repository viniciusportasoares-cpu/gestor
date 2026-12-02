# Passo 1 do módulo de OS, parte 2 de 3: COPIAR.
#
# Cria os 5 tipos que existiam fixos no código (com os MESMOS nomes de antes)
# e, em cada OS, preenche o "tipo_novo" de acordo com o "tipo" antigo.
#
# A lista fica escrita aqui dentro de propósito: uma migração não deve depender
# do models.py, porque ele vai mudando com o tempo e ela precisa rodar igual sempre.

from django.db import migrations

# texto antigo guardado na OS -> (nome do tipo na tabela nova, cor na lista)
TIPOS_ANTIGOS = {
    "instalacao": ("Instalação", "azul"),
    "manutencao": ("Manutenção (defeito)", "laranja"),
    "preventiva": ("Manutenção preventiva", "verde"),
    "retirada": ("Retirada de equipamento", "roxo"),
    "visita": ("Visita técnica / orçamento", "cinza"),
}


def copiar_tipos(apps, schema_editor):
    # apps.get_model: a tabela "como ela era" neste ponto das migrações
    TipoOS = apps.get_model("cadastro", "TipoOS")
    OrdemServico = apps.get_model("cadastro", "OrdemServico")

    tipos = {}
    for chave, (nome, cor) in TIPOS_ANTIGOS.items():
        tipos[chave], _ = TipoOS.objects.get_or_create(nome=nome, defaults={"cor": cor})

    for os in OrdemServico.objects.all():
        tipo = tipos.get(os.tipo)
        if tipo is None:
            # Não deveria acontecer (a lista antiga só tinha esses 5), mas se
            # aparecer um texto desconhecido, vira um tipo com esse mesmo texto
            # em vez de ser trocado por outro.
            tipo, _ = TipoOS.objects.get_or_create(nome=os.tipo or "Tipo a confirmar")
        os.tipo_novo = tipo
        # update_fields: grava só este campo, sem mexer em "atualizado em"
        os.save(update_fields=["tipo_novo"])


def desfazer(apps, schema_editor):
    """Para voltar atrás: devolve o texto antigo a partir do nome do tipo."""
    OrdemServico = apps.get_model("cadastro", "OrdemServico")
    chave_do_nome = {nome: chave for chave, (nome, _) in TIPOS_ANTIGOS.items()}
    for os in OrdemServico.objects.select_related("tipo_novo"):
        if os.tipo_novo_id and os.tipo_novo.nome in chave_do_nome:
            os.tipo = chave_do_nome[os.tipo_novo.nome]
            os.save(update_fields=["tipo"])


class Migration(migrations.Migration):

    dependencies = [
        ("cadastro", "0002_tipoos_tabela"),
    ]

    operations = [
        migrations.RunPython(copiar_tipos, desfazer),
    ]
