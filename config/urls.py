"""
GR Tático - endereços do site inteiro (arquivo config/urls.py).

/admin/  -> painel de cadastro do Django
/        -> páginas do app cadastro (lista de clientes, fichas)
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("cadastro.urls")),
]
