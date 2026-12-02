"""
GR Tático - painel de administração (arquivo admin.py do Django).

O Django cria sozinho um painel para cadastrar e editar dados.
Aqui dizemos QUAIS tabelas aparecem nele e COMO.

"Inline" = uma tabelinha que aparece DENTRO da ficha de outra tabela.
É assim que a ficha da central terá as "abas" de Partições e Zonas.
"""

from django.contrib import admin

from .models import (
    Camera,
    Central,
    Chip,
    ChipInstalacao,
    Cliente,
    DVR,
    Equipamento,
    Instalacao,
    Particao,
    Zona,
)

admin.site.site_header = "GR Tático"
admin.site.site_title = "GR Tático"
admin.site.index_title = "Cadastros"


# --- Tabelinhas que aparecem dentro de outras fichas -----------------------

class InstalacaoInline(admin.TabularInline):
    model = Instalacao
    extra = 0
    fields = ("conta_sigma", "endereco", "validacao")
    show_change_link = True


class CentralInline(admin.TabularInline):
    model = Central
    extra = 0
    fields = ("marca_modelo", "validacao")
    show_change_link = True
    # Títulos que aparecem nesta seção dentro da ficha da instalação.
    # Assim fica claro o que vai aqui e o que vai em Equipamentos.
    verbose_name = "central de alarme"
    verbose_name_plural = "Central de alarme (só o painel: ACTIVE, AMT...)"


class EquipamentoInline(admin.TabularInline):
    model = Equipamento
    extra = 0
    fields = ("tipo", "marca_modelo", "serial", "situacao", "validacao")
    verbose_name = "equipamento"
    verbose_name_plural = "Equipamentos (teclado, sirene, módulos, bateria...)"


class DVRInline(admin.TabularInline):
    model = DVR
    extra = 0
    fields = ("modelo", "serial", "ip", "hd_info", "validacao")
    show_change_link = True


class ChipInstalacaoInline(admin.TabularInline):
    model = ChipInstalacao
    extra = 0
    fields = ("chip", "data_inicio", "data_fim", "validacao")


class ParticaoInline(admin.TabularInline):
    model = Particao
    extra = 0
    fields = ("nome", "validacao")


class ZonaInline(admin.TabularInline):
    model = Zona
    extra = 0
    fields = ("numero", "nome", "tipo_sensor", "localizacao", "particao", "validacao")


class CameraInline(admin.TabularInline):
    model = Camera
    extra = 0
    fields = ("nome", "validacao")


# --- Fichas principais ------------------------------------------------------

@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nome", "grupo", "validacao")
    list_filter = ("grupo", "validacao")
    search_fields = ("nome",)
    inlines = [InstalacaoInline]


@admin.register(Instalacao)
class InstalacaoAdmin(admin.ModelAdmin):
    list_display = ("conta_sigma", "cliente", "endereco", "validacao")
    list_filter = ("validacao",)
    # Permite buscar pelo número da conta ou pelo nome do cliente.
    search_fields = ("conta_sigma", "cliente__nome", "endereco")
    inlines = [CentralInline, EquipamentoInline, DVRInline, ChipInstalacaoInline]


@admin.register(Central)
class CentralAdmin(admin.ModelAdmin):
    list_display = ("marca_modelo", "instalacao", "validacao")
    search_fields = ("marca_modelo", "instalacao__conta_sigma", "instalacao__cliente__nome")
    inlines = [ParticaoInline, ZonaInline]


@admin.register(DVR)
class DVRAdmin(admin.ModelAdmin):
    list_display = ("modelo", "serial", "instalacao", "validacao")
    search_fields = ("modelo", "serial", "instalacao__conta_sigma")
    inlines = [CameraInline]


@admin.register(Chip)
class ChipAdmin(admin.ModelAdmin):
    list_display = ("operadora", "linha", "iccid", "situacao", "validacao")
    list_filter = ("operadora", "situacao", "validacao")
    search_fields = ("linha", "iccid")
