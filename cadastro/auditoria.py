"""
GR Tático - histórico de alterações (arquivo auditoria.py).

Como funciona, em três partes:

1. MIDDLEWARE: um "porteiro" que o Django chama em todo pedido do navegador.
   Ele anota quem está logado, para o resto do código saber "quem fez".

2. SINAIS (signals): avisos que o Django dá sozinho quando algo é salvo ou apagado.
   - pre_save:  "vou salvar" -> guardamos como o item ESTAVA no banco
   - post_save: "salvei"     -> comparamos antes x depois e registramos
   - post_delete: "apaguei"  -> registramos a remoção

3. A tabela Historico (models.py), onde tudo fica guardado.

Assim, qualquer alteração (pelas telas da GR ou pelo /admin) vira histórico,
sem precisar lembrar de registrar em cada view.
"""

from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal

from django.db.models.signals import post_delete, post_save, pre_save

# Guarda o usuário do pedido atual. ContextVar = uma "variável por pedido":
# dois pedidos ao mesmo tempo não misturam os usuários.
_usuario_atual = ContextVar("usuario_atual", default=None)

# Campos que não vale a pena registrar (o Django muda sozinho)
IGNORAR = {"id", "criado_em", "atualizado_em"}


class UsuarioAtualMiddleware:
    """Anota quem está logado no começo de cada pedido."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, "user", None)
        marca = _usuario_atual.set(usuario if usuario and usuario.is_authenticated else None)
        try:
            return self.get_response(request)
        finally:
            _usuario_atual.reset(marca)


# ---------------------------------------------------------------------------
# Transformar valores em texto bonito para o histórico
# ---------------------------------------------------------------------------

def _texto(campo, valor):
    if valor is None or valor == "":
        return "—"
    if campo.choices:
        return str(dict(campo.flatchoices).get(valor, valor))
    if campo.is_relation:
        alvo = campo.related_model.objects.filter(pk=valor).first()
        if alvo is None:
            return str(valor)
        # Usuário: o nome da pessoa ("Diego Ramos") em vez do login ("diego")
        if hasattr(alvo, "get_full_name"):
            return alvo.get_full_name() or alvo.get_username()
        return str(alvo)
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, Decimal):
        return f"{valor:.2f}".replace(".", ",")
    if isinstance(valor, datetime):
        return f"{valor:%d/%m/%Y %H:%M}"
    if isinstance(valor, date):
        return f"{valor:%d/%m/%Y}"
    return str(valor)


def _campos(instancia):
    """Os campos "de verdade" do item (sem id e datas automáticas)."""
    return [c for c in instancia._meta.concrete_fields if c.name not in IGNORAR]


def _valores(instancia):
    """{nome_no_banco: valor} de cada campo. Ex.: {"instalacao_id": ..., "mensalidade": ...}"""
    return {c.attname: getattr(instancia, c.attname) for c in _campos(instancia)}


def _cliente(instancia):
    """Descobre de qual cliente é o item, para dar para filtrar o histórico por cliente."""
    caminhos = {
        "Cliente": lambda o: o,
        "Instalacao": lambda o: o.cliente,
        "Particao": lambda o: o.central.instalacao.cliente,
        "Zona": lambda o: o.central.instalacao.cliente,
        "Camera": lambda o: o.dvr.instalacao.cliente,
    }
    try:
        caminho = caminhos.get(type(instancia).__name__)
        if caminho:
            return caminho(instancia)
        if type(instancia).__name__ in ("OrdemServico", "Compromisso"):
            return instancia.cliente  # pode ser None (compromisso sem cliente)
        if hasattr(instancia, "instalacao"):  # central, equipamento, DVR, serviço, pagamento, chip ligado
            return instancia.instalacao.cliente
    except Exception:  # o "pai" pode já ter sido apagado junto
        return None
    return None


# ---------------------------------------------------------------------------
# Registrar no histórico
# ---------------------------------------------------------------------------

def registrar(acao, tipo, objeto_id, objeto_texto, alteracoes=(), cliente=None):
    """Grava uma linha no histórico. Também é usada à mão (ex.: tela Equipe)."""
    from .models import Historico  # importado aqui dentro para não dar import circular

    usuario = _usuario_atual.get()
    Historico.objects.create(
        usuario=usuario,
        usuario_nome=(usuario.get_full_name() or usuario.username) if usuario else "sistema",
        acao=acao,
        tipo=tipo,
        objeto_id=str(objeto_id),
        objeto_texto=str(objeto_texto)[:255],
        cliente_id=str(cliente.pk) if cliente else "",
        cliente_nome=cliente.nome if cliente else "",
        alteracoes=list(alteracoes),
    )


def _antes_de_salvar(sender, instance, **kwargs):
    if kwargs.get("raw"):
        return  # carregamento de dados em massa (loaddata): não registra
    # Item novo ainda não está no banco: não há "antes"
    if instance._state.adding:
        instance._auditoria_antes = None
        return
    antigo = sender.objects.filter(pk=instance.pk).first()
    instance._auditoria_antes = _valores(antigo) if antigo else None


def _depois_de_salvar(sender, instance, created, **kwargs):
    if kwargs.get("raw"):
        return
    antes = getattr(instance, "_auditoria_antes", None)
    depois = _valores(instance)
    mudancas = []
    for campo in _campos(instance):
        valor_novo = depois[campo.attname]
        if created or antes is None:
            if valor_novo not in (None, ""):
                mudancas.append({"campo": str(campo.verbose_name), "antes": "—", "depois": _texto(campo, valor_novo)})
        elif antes[campo.attname] != valor_novo:
            mudancas.append({
                "campo": str(campo.verbose_name),
                "antes": _texto(campo, antes[campo.attname]),
                "depois": _texto(campo, valor_novo),
            })

    if not created and not mudancas:
        return  # salvou sem mudar nada: não precisa registrar

    registrar(
        acao="criou" if created else "editou",
        tipo=str(sender._meta.verbose_name),
        objeto_id=instance.pk,
        objeto_texto=instance,
        alteracoes=mudancas,
        cliente=_cliente(instance),
    )


def _depois_de_apagar(sender, instance, **kwargs):
    registrar(
        acao="removeu",
        tipo=str(sender._meta.verbose_name),
        objeto_id=instance.pk,
        objeto_texto=instance,
        cliente=_cliente(instance),
    )


def ligar_sinais():
    """Chamado uma vez quando o Django liga (apps.py). Liga o histórico em todos os cadastros."""
    from . import models as m

    for modelo in (m.Cliente, m.Instalacao, m.Central, m.Particao, m.Zona, m.Equipamento,
                   m.DVR, m.Camera, m.Chip, m.ChipInstalacao, m.Servico, m.Pagamento,
                   m.Funcionario, m.ValoresFolha, m.LancamentoFolha, m.ContaPagar, m.Fornecedor, m.ContaFixa, m.Acordo,
                   m.Compromisso, m.OrdemServico, m.TipoOS):
        uid = f"auditoria_{modelo.__name__}"
        pre_save.connect(_antes_de_salvar, sender=modelo, dispatch_uid=uid + "_pre")
        post_save.connect(_depois_de_salvar, sender=modelo, dispatch_uid=uid + "_post")
        post_delete.connect(_depois_de_apagar, sender=modelo, dispatch_uid=uid + "_del")
