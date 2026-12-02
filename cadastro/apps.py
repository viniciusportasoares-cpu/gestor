from django.apps import AppConfig


class CadastroConfig(AppConfig):
    name = "cadastro"

    def ready(self):
        # ready() roda uma vez, quando o Django liga.
        # Aqui ligamos o histórico de alterações (auditoria.py).
        from .auditoria import ligar_sinais

        ligar_sinais()
