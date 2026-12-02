"""
GR Tático - comando para criar (ou atualizar) os grupos dos perfis.

Uso no terminal:  python manage.py criar_grupos

Um "comando" é um script que roda pelo manage.py, como o migrate.
Ele cria os grupos Comercial, Financeiro e RH com as chaves de cada um
(a lista fica em perfis.py). Pode rodar quantas vezes quiser.
"""

from django.core.management.base import BaseCommand

from cadastro.perfis import PERFIS, garantir_grupos


class Command(BaseCommand):
    help = "Cria ou atualiza os grupos dos perfis (Comercial, Financeiro, RH)."

    def handle(self, *args, **opcoes):
        garantir_grupos()
        for nome, chaves in PERFIS.values():
            self.stdout.write(self.style.SUCCESS(f"Grupo {nome}: {', '.join(chaves)}"))
