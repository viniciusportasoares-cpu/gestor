"""
Variáveis que TODA página recebe (arquivo contexto.py).

  generico      True = versão genérica (demonstração): esconde as partes que só
                existem para alarme (central, zonas, chips, câmeras, conta do Sigma)
  nome_sistema  nome que aparece nos títulos

Os dois vêm do settings.py (SISTEMA_GENERICO e NOME_SISTEMA).
No sistema da GR, SISTEMA_GENERICO fica False e tudo aparece.
"""

from django.conf import settings


def sistema(request):
    return {
        "generico": getattr(settings, "SISTEMA_GENERICO", False),
        "nome_sistema": getattr(settings, "NOME_SISTEMA", "GR Tático"),
    }
