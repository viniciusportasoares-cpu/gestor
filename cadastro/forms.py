"""
GR Tático - formulários do site (arquivo forms.py).

Um ModelForm é um formulário que o Django monta sozinho a partir de uma
tabela do models.py: ele já sabe quais campos mostrar, quais são
obrigatórios e quais opções aparecem nas listas.

"Formset" = vários formulários iguais na mesma página, um por linha.
inlineformset_factory monta um formset ligado a um "pai":
  as zonas e partições pertencem a uma central,
  as câmeras pertencem a um DVR.
extra = quantas linhas em branco aparecem para cadastrar coisas novas.
can_delete = mostra a caixinha "Remover" em cada linha.
"""

from datetime import date

import re

from django import forms
from django.conf import settings
from django.forms import inlineformset_factory, modelformset_factory

from .models import (
    DVR,
    Camera,
    Central,
    Chip,
    ChipInstalacao,
    Cliente,
    ContaFixa,
    ContaPagar,
    Fornecedor,
    Equipamento,
    Instalacao,
    OperadoraChip,
    Pagamento,
    Particao,
    Servico,
    SituacaoChip,
    Validacao,
    Zona,
)

# Campos de dinheiro: "localizados" aceitam vírgula (5,00) como no Brasil.
DINHEIRO = ["custo", "preco_cobrado"]
AJUDA_DINHEIRO = "Use vírgula para os centavos, sem ponto de milhar. Ex.: 1250,00"


# Campos que só aparecem para quem tem a permissão de financeiro
CAMPOS_FINANCEIROS = {
    "custo", "preco_cobrado", "mensalidade", "dia_vencimento", "forma_pagamento", "custo_mensal",
}


class SemFinanceiroMixin:
    """
    "Mixin" = um pedaço de código que se junta a outra classe.
    Este tira os campos de dinheiro do formulário quando financeiro=False,
    assim quem não tem permissão nem vê esses campos.
    """

    def __init__(self, *args, financeiro=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not financeiro:
            for nome in CAMPOS_FINANCEIROS:
                self.fields.pop(nome, None)


class CampoData(forms.DateInput):
    """Caixa de data com calendário do navegador."""

    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


# ---------------------------------------------------------------------------
# Cliente e instalação
# ---------------------------------------------------------------------------

class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nome", "razao_social", "cpf_cnpj", "grupo", "email", "telefone", "telefone_2", "validacao"]


class InstalacaoForm(SemFinanceiroMixin, forms.ModelForm):
    class Meta:
        model = Instalacao
        # O cliente não aparece no formulário: a view já sabe qual é.
        fields = [
            "conta_sigma", "tipo_servico", "endereco", "data_inicio", "mensalidade", "dia_vencimento",
            "forma_pagamento", "observacoes", "validacao",
        ]
        localized_fields = ["mensalidade"]
        widgets = {"data_inicio": CampoData(), "observacoes": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"mensalidade": AJUDA_DINHEIRO}

    def __init__(self, *args, cliente=None, **kwargs):
        # Guardamos o cliente para usar na regra da conta, logo abaixo.
        super().__init__(*args, **kwargs)
        self.cliente = cliente
        # Versão genérica (demonstração): sem os termos de alarme
        if getattr(settings, "SISTEMA_GENERICO", False):
            self.fields["conta_sigma"].label = "Código do cliente"
            self.fields["data_inicio"].label = "Cliente desde"
            self.fields.pop("tipo_servico", None)
        inst = self.instance
        if inst and inst.latitude is not None and inst.longitude is not None:
            self.fields["coordenadas"].initial = f"{inst.latitude}, {inst.longitude}"

    def clean_conta_sigma(self):
        # clean_<campo> = regra extra que o Django roda para aquele campo.
        conta = self.cleaned_data["conta_sigma"].strip()
        if not conta:
            return conta

        if not conta.isdigit():
            raise forms.ValidationError("Use só números, ex.: 7600 ou 0001.")

        # A mesma conta não pode pertencer a dois clientes diferentes.
        # (O mesmo cliente pode repetir a conta, como nas contas 7623 e 7748.)
        outras = Instalacao.objects.filter(conta_sigma=conta).exclude(pk=self.instance.pk)
        if self.cliente is not None:
            outras = outras.exclude(cliente=self.cliente)
        repetida = outras.select_related("cliente").first()
        if repetida:
            raise forms.ValidationError(
                f"A conta {conta} já pertence ao cliente {repetida.cliente.nome}."
            )
        return conta


# ---------------------------------------------------------------------------
# Central, partições e zonas
# ---------------------------------------------------------------------------

    # Um campo só para colar as coordenadas do Google Maps ("-23.6565, -47.2225")
    coordenadas = forms.CharField(
        label="Localização no mapa", required=False,
        help_text="No Google Maps, clique com o botão direito no local e clique nos números para copiar. "
                  "Cole aqui. Deixe vazio para não mexer.",
    )

    def clean_coordenadas(self):
        texto = (self.cleaned_data.get("coordenadas") or "").strip()
        if not texto:
            return None
        numeros = re.findall(r"-?\d+(?:\.\d+)?", texto.replace(",", " , ").replace(" , ", " "))
        if len(numeros) != 2:
            raise forms.ValidationError("Cole as duas coordenadas separadas por vírgula, como: -23.6565, -47.2225")
        lat, lon = float(numeros[0]), float(numeros[1])
        if not (-35 < lat < 6 and -75 < lon < -30):
            raise forms.ValidationError("Essas coordenadas não ficam no Brasil. Confira se copiou certo.")
        return lat, lon

    def save(self, commit=True):
        inst = super().save(commit=False)
        # Frase para a view mostrar depois de salvar ("No mapa: no endereço exato.")
        self.aviso_mapa = ""
        novas = self.cleaned_data.get("coordenadas")
        colou_coordenadas = False
        if novas:
            antes = (float(inst.latitude), float(inst.longitude)) if inst.latitude is not None else None
            if antes is None or abs(antes[0] - novas[0]) > 1e-6 or abs(antes[1] - novas[1]) > 1e-6:
                inst.latitude, inst.longitude = round(novas[0], 6), round(novas[1], 6)
                inst.precisao_local = "manual"
                colou_coordenadas = True
                self.aviso_mapa = "No mapa: no ponto que você colou."
        # Mudou o endereço (ou é conta nova) e não colou coordenadas: procura o lugar novo.
        # Vale até para quem estava marcado à mão: endereço novo = lugar novo.
        if "endereco" in self.changed_data and not colou_coordenadas:
            from .geo import relocalizar
            self.aviso_mapa = relocalizar(inst)
        if commit:
            inst.save()
        return inst

class CentralForm(SemFinanceiroMixin, forms.ModelForm):
    class Meta:
        model = Central
        fields = ["marca_modelo", "validacao", "situacao", "custo", "preco_cobrado"]
        localized_fields = DINHEIRO
        help_texts = {"preco_cobrado": AJUDA_DINHEIRO}


ParticaoFormSet = inlineformset_factory(
    Central, Particao, fields=["nome", "validacao"], extra=2, can_delete=True,
)


class ZonaForm(forms.ModelForm):
    class Meta:
        model = Zona
        fields = ["numero", "nome", "tipo_sensor", "localizacao", "particao", "observacao", "validacao"]
        # TextInput = caixa de texto de uma linha (cabe melhor na tabela)
        widgets = {"observacao": forms.TextInput}

    def __init__(self, *args, central=None, **kwargs):
        super().__init__(*args, **kwargs)
        # A lista de partições mostra só as partições DESTA central.
        if central is not None and central.pk:
            self.fields["particao"].queryset = central.particoes.all()
        else:
            self.fields["particao"].queryset = Particao.objects.none()
        self.fields["particao"].empty_label = "Sem partição"


ZonaFormSet = inlineformset_factory(
    Central, Zona, form=ZonaForm, extra=4, can_delete=True,
)


# ---------------------------------------------------------------------------
# Equipamentos, DVR e câmeras
# ---------------------------------------------------------------------------

class EquipamentoForm(SemFinanceiroMixin, forms.ModelForm):
    class Meta:
        model = Equipamento
        fields = ["tipo", "marca_modelo", "serial", "situacao", "custo", "preco_cobrado", "validacao"]
        localized_fields = DINHEIRO
        help_texts = {"preco_cobrado": AJUDA_DINHEIRO}


class DVRForm(SemFinanceiroMixin, forms.ModelForm):
    class Meta:
        model = DVR
        fields = ["modelo", "serial", "ip", "hd_info", "situacao", "custo", "preco_cobrado", "validacao"]
        localized_fields = DINHEIRO
        help_texts = {"preco_cobrado": AJUDA_DINHEIRO}


class CameraForm(SemFinanceiroMixin, forms.ModelForm):
    class Meta:
        model = Camera
        fields = ["nome", "situacao", "custo", "preco_cobrado", "validacao"]
        localized_fields = DINHEIRO


CameraFormSet = inlineformset_factory(
    DVR, Camera, form=CameraForm, extra=4, can_delete=True,
)


# ---------------------------------------------------------------------------
# Serviços (mão de obra, taxa de visita, manutenção...)
# ---------------------------------------------------------------------------

class ServicoForm(forms.ModelForm):
    class Meta:
        model = Servico
        fields = ["tipo", "descricao", "data", "preco_cobrado", "custo", "validacao"]
        localized_fields = DINHEIRO
        widgets = {"data": CampoData()}
        help_texts = {"preco_cobrado": AJUDA_DINHEIRO}


# ---------------------------------------------------------------------------
# Chips
# ---------------------------------------------------------------------------

class ChipForm(SemFinanceiroMixin, forms.ModelForm):
    """Editar os dados de um chip que já existe."""

    class Meta:
        model = Chip
        fields = ["operadora", "linha", "iccid", "ip", "imei", "situacao", "custo_mensal", "validacao"]
        localized_fields = ["custo_mensal"]


class AdicionarChipForm(SemFinanceiroMixin, forms.Form):
    """
    Ligar um chip a uma instalação.
    Duas formas: escolher um chip que já está no sistema
    OU preencher os dados de um chip novo.
    Este é um forms.Form comum (não ModelForm), porque mexe em duas tabelas:
    Chip e ChipInstalacao. A view é quem salva.
    """

    chip_existente = forms.ModelChoiceField(
        label="Chip já cadastrado",
        queryset=Chip.objects.none(),
        required=False,
        empty_label="Nenhum: vou cadastrar um chip novo",
        help_text="Lista os chips que não estão instalados em nenhum lugar.",
    )
    operadora = forms.ChoiceField(
        label="Operadora / plano",
        choices=[("", "---------")] + list(OperadoraChip.choices),
        required=False,
    )
    linha = forms.CharField(label="Linha", max_length=20, required=False)
    iccid = forms.CharField(label="ICCID", max_length=25, required=False)
    ip = forms.CharField(label="IP", max_length=50, required=False)
    imei = forms.CharField(label="IMEI", max_length=30, required=False)
    custo_mensal = forms.DecimalField(
        label="Custo mensal da linha",
        max_digits=8,
        decimal_places=2,
        min_value=0,
        required=False,
        localize=True,
        help_text="Só para chip novo. Na lista de preços: R$ 5,00 ou R$ 4,90.",
    )
    data_inicio = forms.DateField(label="Data de instalação", required=False, widget=CampoData())
    validacao = forms.ChoiceField(
        label="Validação", choices=Validacao.choices, initial=Validacao.A_CONFIRMAR,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Chips livres = sem nenhuma ligação ativa (data_fim vazia).
        ativos = ChipInstalacao.objects.filter(data_fim__isnull=True).values("chip_id")
        self.fields["chip_existente"].queryset = (
            Chip.objects.exclude(pk__in=ativos).order_by("operadora", "linha")
        )

    def clean(self):
        dados = super().clean()
        existente = dados.get("chip_existente")
        iccid = (dados.get("iccid") or "").strip()

        if existente:
            return dados  # escolheu um chip da lista: os campos de chip novo são ignorados

        if not iccid or not dados.get("operadora"):
            raise forms.ValidationError(
                "Escolha um chip já cadastrado OU preencha pelo menos operadora e ICCID do chip novo."
            )
        if Chip.objects.filter(iccid=iccid).exists():
            self.add_error("iccid", "Esse ICCID já está cadastrado. Escolha o chip na lista acima.")
        dados["iccid"] = iccid
        return dados


class RetirarChipForm(forms.Form):
    data_fim = forms.DateField(label="Data da retirada", initial=date.today, widget=CampoData())
    situacao = forms.ChoiceField(
        label="O chip foi para",
        choices=[
            (SituacaoChip.EM_ESTOQUE, "Voltou para o estoque"),
            (SituacaoChip.REMOVIDO, "Removido (ainda não sei o destino)"),
            (SituacaoChip.NAO_RECUPERADO, "Não recuperado"),
            (SituacaoChip.PERDIDO, "Perdido"),
            (SituacaoChip.BAIXADO, "Inativo / baixado"),
        ],
    )


# ---------------------------------------------------------------------------
# Tela "Editar valores": custo e preço de tudo de uma instalação de uma vez
#
# modelformset_factory = um formset para uma LISTA de itens que já existem
# (aqui não cria nada novo, por isso extra=0). Cada linha mostra só
# situação, custo e valor cobrado.
# ---------------------------------------------------------------------------

def _formset_valores(modelo):
    return modelformset_factory(
        modelo,
        fields=["situacao", "custo", "preco_cobrado"],
        localized_fields=DINHEIRO,
        extra=0,
    )


VALORES_FORMSETS = {
    modelo: _formset_valores(modelo)
    for modelo in (Central, Zona, Equipamento, DVR, Camera)
}


# ---------------------------------------------------------------------------
# Pagamento de uma mensalidade
# ---------------------------------------------------------------------------

class PagamentoForm(forms.ModelForm):
    class Meta:
        model = Pagamento
        fields = ["valor", "data_pagamento", "forma", "observacao"]
        localized_fields = ["valor"]
        widgets = {"data_pagamento": CampoData()}
        help_texts = {"valor": AJUDA_DINHEIRO}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # No banco a data pode ficar vazia (pagamentos antigos da planilha),
        # mas quem registra pela tela precisa informar o dia.
        self.fields["data_pagamento"].required = True


class ContaPagarForm(forms.ModelForm):
    class Meta:
        model = ContaPagar
        fields = ["fornecedor", "descricao", "categoria", "vencimento", "valor", "em_negociacao",
                  "paga", "data_pagamento", "valor_pago", "observacao"]
        localized_fields = ["valor", "valor_pago"]
        widgets = {"vencimento": CampoData(), "data_pagamento": CampoData()}
        help_texts = {
            "valor": AJUDA_DINHEIRO,
            "valor_pago": "Deixe vazio se pagou o valor cheio.",
            "descricao": "Pode deixar vazio: usa o nome do fornecedor.",
            "categoria": "Se escolher um fornecedor e deixar em Outros, usa a categoria dele.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fornecedor"].queryset = Fornecedor.objects.filter(ativo=True)
        self.fields["fornecedor"].empty_label = "— sem fornecedor (conta avulsa) —"
        self.fields["descricao"].required = False

    def clean(self):
        dados = super().clean()
        fornecedor = dados.get("fornecedor")
        if not dados.get("descricao"):
            if fornecedor:
                dados["descricao"] = fornecedor.nome
            else:
                self.add_error("descricao", "Escolha um fornecedor ou escreva o que é a conta.")
        if fornecedor and dados.get("categoria") == "outros":
            dados["categoria"] = fornecedor.categoria
        if dados.get("data_pagamento") and not dados.get("paga"):
            dados["paga"] = True  # informou a data: então foi paga
        return dados


class FornecedorForm(forms.ModelForm):
    class Meta:
        model = Fornecedor
        fields = ["nome", "categoria", "forma_pagamento", "ativo", "observacao"]


ContaFixaFormSet = inlineformset_factory(
    Fornecedor, ContaFixa, fields=["descricao", "dia_vencimento", "valor", "ativa"],
    extra=2, can_delete=True, localized_fields=["valor"],
)


class AcordoForm(forms.Form):
    """Cadastrar um parcelamento: o site gera uma conta para cada parcela, mês a mês."""
    fornecedor = forms.ModelChoiceField(label="Fornecedor", queryset=Fornecedor.objects.filter(ativo=True))
    descricao = forms.CharField(label="Descrição", max_length=150,
                                help_text="Ex.: NF 336205, parcelamento do Simples, empréstimo Unacred.")
    total_parcelas = forms.IntegerField(label="Total de parcelas", min_value=1, max_value=120)
    primeira_parcela = forms.IntegerField(
        label="Começar da parcela", min_value=1, initial=1,
        help_text="Se algumas já foram pagas antes, informe a primeira que falta (ex.: 3).")
    valor_parcela = forms.DecimalField(label="Valor de cada parcela", max_digits=10, decimal_places=2,
                                       min_value=0, localize=True, help_text=AJUDA_DINHEIRO)
    primeiro_vencimento = forms.DateField(label="Vencimento da primeira parcela que falta", widget=CampoData())
    observacao = forms.CharField(label="Observação", max_length=255, required=False)

    def clean(self):
        dados = super().clean()
        if dados.get("primeira_parcela") and dados.get("total_parcelas") \
                and dados["primeira_parcela"] > dados["total_parcelas"]:
            self.add_error("primeira_parcela", "Não pode ser maior que o total de parcelas.")
        return dados


class PagarContaForm(forms.Form):
    """Tela curta para marcar uma conta como paga."""
    data_pagamento = forms.DateField(label="Pago em", widget=CampoData())
    valor_pago = forms.DecimalField(label="Valor pago", max_digits=10, decimal_places=2, min_value=0,
                                    localize=True, help_text="Já vem com o valor da conta. Troque se pagou outro valor.")



# ---------------------------------------------------------------------------
# Equipe: criar e editar os acessos (só administradores usam)
#
# O Django já tem a tabela de usuários (User) e formulários prontos:
#   UserCreationForm: usuário + senha + confirmação, com as regras de senha forte
#   SetPasswordForm: trocar a senha de alguém
# Aqui só acrescentamos o nome e as duas caixinhas de acesso.
# ---------------------------------------------------------------------------

from django.contrib.auth.forms import SetPasswordForm, UserCreationForm  # noqa: E402
from django.contrib.auth.models import User  # noqa: E402

from .perfis import OPCOES as OPCOES_PERFIL  # noqa: E402
from .perfis import perfil_de  # noqa: E402


class NovoUsuarioForm(UserCreationForm):
    first_name = forms.CharField(label="Nome", max_length=150, required=False)
    perfil = forms.ChoiceField(label="Perfil", choices=OPCOES_PERFIL)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name")

    field_order = ["username", "first_name", "perfil", "password1", "password2"]


class EditarUsuarioForm(forms.ModelForm):
    perfil = forms.ChoiceField(label="Perfil", choices=OPCOES_PERFIL)

    class Meta:
        model = User
        fields = ["first_name", "is_active"]
        labels = {"first_name": "Nome", "is_active": "Acesso ativo"}
        help_texts = {"is_active": "Desmarque para bloquear a entrada (ex.: quem saiu da empresa)."}

    def __init__(self, *args, editando_a_si_mesmo=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["perfil"].initial = perfil_de(self.instance)
        if editando_a_si_mesmo:
            # Ninguém tira o próprio perfil de Admin nem se bloqueia por engano.
            del self.fields["perfil"]
            del self.fields["is_active"]


class TrocarSenhaForm(SetPasswordForm):
    pass


# ---------------------------------------------------------------------------
# RH: funcionários e folha
# ---------------------------------------------------------------------------

from .models import Funcionario, LancamentoFolha, ValoresFolha  # noqa: E402

CAMPOS_CADASTRO_FUNCIONARIO = [
    "nome", "codigo_folha", "cargo", "tipo_contrato", "situacao", "data_admissao", "data_desligamento",
    "escala", "folga_1", "folga_2", "plantao_referencia", "turno", "hora_entrada", "hora_saida",
    "cpf", "data_nascimento", "telefone", "email", "endereco", "contato_emergencia",
    "usuario", "observacoes", "validacao",
]
CAMPOS_FINANCEIRO_FUNCIONARIO = [
    "salario", "ajuda_custo_transporte", "bonificacao_fixa", "recebe_vr", "recebe_cesta", "optante_vt",
]


class CampoHora(forms.TimeInput):
    input_type = "time"

    def __init__(self, **kwargs):
        super().__init__(format="%H:%M", **kwargs)


class FuncionarioCadastroForm(forms.ModelForm):
    class Meta:
        model = Funcionario
        fields = CAMPOS_CADASTRO_FUNCIONARIO
        widgets = {
            "data_admissao": CampoData(),
            "data_desligamento": CampoData(),
            "data_nascimento": CampoData(),
            "plantao_referencia": CampoData(),
            "hora_entrada": CampoHora(),
            "hora_saida": CampoHora(),
            "observacoes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        dados = super().clean()
        escala = dados.get("escala")
        if escala == "5x2" and dados.get("folga_1") == dados.get("folga_2"):
            self.add_error("folga_2", "No 5x2 são dois dias de folga diferentes.")
        if escala == "12x36" and not dados.get("plantao_referencia"):
            self.add_error("plantao_referencia", "No 12x36, informe um dia em que a pessoa trabalhou.")
        return dados


class FuncionarioFinanceiroForm(forms.ModelForm):
    class Meta:
        model = Funcionario
        fields = CAMPOS_FINANCEIRO_FUNCIONARIO
        localized_fields = ["salario", "ajuda_custo_transporte", "bonificacao_fixa"]
        help_texts = {
            "salario": AJUDA_DINHEIRO,
            "ajuda_custo_transporte": "Deixe em branco se não recebe.",
        }


class ValoresFolhaForm(forms.ModelForm):
    class Meta:
        model = ValoresFolha
        fields = [
            "piso_salarial", "vr_dia", "vt_unitario", "cesta_basica",
            "codigo_empresa", "razao_social", "cnpj", "tipo_calculo",
        ]
        localized_fields = ["piso_salarial", "vr_dia", "vt_unitario", "cesta_basica"]


CAMPOS_LANCAMENTO = [
    "dias_trabalhados", "he_50", "he_100", "horas_noturnas", "horas_noturnas_20",
    "faltas_parciais", "dias_faltas", "dsr_faltas", "horas_atraso", "feriados_100",
    "bonificacao", "desconto", "observacao",
]

LancamentoFormSet = modelformset_factory(
    LancamentoFolha,
    fields=CAMPOS_LANCAMENTO,
    localized_fields=[c for c in CAMPOS_LANCAMENTO if c not in ("dias_trabalhados", "dias_faltas", "dsr_faltas", "observacao")],
    extra=0,
)


# ---------------------------------------------------------------------------
# AGENDA E ORDENS DE SERVIÇO
# ---------------------------------------------------------------------------

from django.contrib.auth.models import User  # noqa: E402

from django.db.models import Q  # noqa: E402

from . import perfis  # noqa: E402
from .models import Compromisso, OrdemServico, SituacaoOS, TipoOS  # noqa: E402


class EscolhaInstalacao(forms.ModelChoiceField):
    """Mostra cada conta como "7600 · Nome do cliente" na lista."""

    def label_from_instance(self, inst):
        return f"{inst.conta_sigma or 's/ conta'} · {inst.cliente.nome}"


class EscolhaUsuario(forms.ModelChoiceField):
    def label_from_instance(self, u):
        return u.get_full_name() or u.username


class CompromissoForm(forms.ModelForm):
    class Meta:
        model = Compromisso
        fields = ["titulo", "setor", "data", "hora_inicio", "hora_fim", "responsavel",
                  "cliente", "local", "observacao", "concluido"]
        widgets = {
            "data": CampoData(), "hora_inicio": CampoHora(), "hora_fim": CampoHora(),
            "observacao": forms.Textarea(attrs={"rows": 3}),
        }
        field_classes = {"responsavel": EscolhaUsuario}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["responsavel"].queryset = User.objects.filter(is_active=True).order_by("first_name", "username")
        self.fields["responsavel"].empty_label = "— ninguém em especial —"
        self.fields["cliente"].empty_label = "— sem cliente —"


class OrdemServicoForm(forms.ModelForm):
    """
    Abrir ou editar uma OS. Basta escolher a CONTA: o cliente vem junto.
    Cliente sem conta ainda (instalação nova)? Escolha só o cliente.
    """

    class Meta:
        model = OrdemServico
        fields = ["tipo", "prioridade", "situacao", "instalacao", "cliente", "problema_relatado",
                  "data_agendada", "hora_agendada", "tecnico_responsavel", "prevista_cobranca", "repetir_meses"]
        widgets = {
            "data_agendada": CampoData(), "hora_agendada": CampoHora(),
            "problema_relatado": forms.Textarea(attrs={"rows": 4}),
        }
        # EscolhaUsuario: mostra o nome da pessoa na lista, não o login
        field_classes = {"instalacao": EscolhaInstalacao, "tecnico_responsavel": EscolhaUsuario}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["instalacao"].queryset = Instalacao.objects.select_related("cliente")
        self.fields["instalacao"].empty_label = "— cliente ainda sem conta —"
        self.fields["cliente"].required = False
        self.fields["cliente"].empty_label = "— vem da conta escolhida —"
        self.fields["cliente"].help_text = "Só precisa escolher se a conta ficou vazia."
        # Versão genérica (demonstração): exemplo sem termos de alarme
        if getattr(settings, "SISTEMA_GENERICO", False):
            self.fields["problema_relatado"].help_text = "Ex.: Equipamento parando de funcionar; instalar 4 pontos novos."
        # Tipo: só os ativos. Se esta OS já tem um tipo que foi desativado, ele continua na lista
        tipos = TipoOS.objects.filter(ativo=True)
        if self.instance.tipo_id:
            tipos = tipos | TipoOS.objects.filter(pk=self.instance.tipo_id)
        self.fields["tipo"].queryset = tipos.distinct()
        self.fields["tipo"].empty_label = "— escolha o tipo —"
        # Técnico: logins ativos com o perfil Técnico. Se esta OS já tem um técnico
        # que perdeu o perfil ou foi desativado, ele continua na lista dela.
        quem = Q(pk__in=perfis.tecnicos())
        if self.instance.tecnico_responsavel_id:
            quem |= Q(pk=self.instance.tecnico_responsavel_id)
        self.fields["tecnico_responsavel"].queryset = User.objects.filter(quem).order_by("first_name", "username")
        self.fields["tecnico_responsavel"].empty_label = "— ainda não definido —"
        self.fields["tecnico_responsavel"].help_text = "Só aparece quem tem o perfil Técnico (tela Equipe)."
        # Concluir tem botão próprio (pede o que foi feito)
        self.fields["situacao"].choices = [
            c for c in SituacaoOS.choices
            if c[0] != SituacaoOS.CONCLUIDA or self.instance.situacao == SituacaoOS.CONCLUIDA
        ]
        self.fields["situacao"].help_text = ("Sem dia marcado, a OS fica Pendente. "
                                             "Para concluir, use o botão Concluir na ficha da OS.")

    def clean(self):
        dados = super().clean()
        inst, cliente = dados.get("instalacao"), dados.get("cliente")
        if inst and cliente and inst.cliente_id != cliente.pk:
            self.add_error("cliente", f"A conta {inst.conta_sigma} é de {inst.cliente.nome}. Deixe o cliente vazio.")
        if inst:
            dados["cliente"] = inst.cliente
        elif not cliente:
            self.add_error("instalacao", "Escolha a conta (ou o cliente, se ele ainda não tem conta).")
        # Situação conforme o dia marcado (decisão B):
        #   sem dia e "Agendada"          -> Pendente (não dá para estar agendada sem dia)
        #   era Pendente SEM dia e ganhou -> Agendada (alguém acabou de marcar o dia)
        # Pendente que já tinha dia (passou da data) se remarca pelo botão Remarcar (passo 5).
        situacao, dia = dados.get("situacao"), dados.get("data_agendada")
        if not dia and situacao == SituacaoOS.AGENDADA:
            dados["situacao"] = SituacaoOS.PENDENTE
        elif dia and situacao == SituacaoOS.PENDENTE and not self.instance.data_agendada:
            dados["situacao"] = SituacaoOS.AGENDADA
        return dados


class TipoOSForm(forms.ModelForm):
    """Cadastrar ou editar um tipo de OS (nome, cor e se está ativo)."""

    class Meta:
        model = TipoOS
        fields = ["nome", "cor", "ativo"]


class ConcluirOSForm(forms.Form):
    data_conclusao = forms.DateField(label="Concluída em", widget=CampoData())
    # Horários reais (opcionais): se ninguém anotou, ficam "não registrado".
    # Na etapa 6 eles vêm sozinhos dos botões Iniciar/Concluir do celular.
    hora_inicio = forms.TimeField(label="Começou às", required=False, widget=CampoHora(),
                                  help_text="Deixe vazio se ninguém anotou.")
    hora_fim = forms.TimeField(label="Terminou às", required=False, widget=CampoHora())
    servico_realizado = forms.CharField(label="Serviço realizado", widget=forms.Textarea(attrs={"rows": 4}),
                                        help_text="Ex.: troquei o sensor da cozinha e testei com a central.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Versão genérica (demonstração): exemplo sem termos de alarme
        if getattr(settings, "SISTEMA_GENERICO", False):
            self.fields["servico_realizado"].help_text = "Ex.: troquei a peça com defeito e testei com o cliente."

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get("hora_inicio"), dados.get("hora_fim")
        if inicio and fim and fim <= inicio:
            self.add_error("hora_fim", "Precisa ser depois da hora em que começou.")
        return dados
