"""
GR Tático - tabelas do sistema (arquivo models.py do Django).

Cada "class" abaixo é uma TABELA do banco de dados (uma "aba" da planilha).
Cada linha com "models.Algo(...)" dentro da class é uma COLUNA dessa tabela.
O Django lê este arquivo e cria o banco de dados sozinho.
"""

import calendar
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.conf import settings
from django.urls import reverse


# ---------------------------------------------------------------------------
# LISTAS DE OPÇÕES FIXAS
# Servem para o usuário escolher de uma lista em vez de digitar livremente.
# Cada opção tem DOIS textos: o valor guardado no banco e o nome mostrado na tela.
# ---------------------------------------------------------------------------

class Validacao(models.TextChoices):
    A_CONFIRMAR = "a_confirmar", "A confirmar"
    CONFIRMADO = "confirmado", "Confirmado"
    DIVERGENTE = "divergente", "Divergente"


class GrupoCliente(models.TextChoices):
    COMERCIO = "comercio", "Comércio"
    RESIDENCIA = "residencia", "Residência"
    CONDOMINIO = "condominio", "Condomínio"
    OUTRO = "outro", "Outro"
    NAO_INFORMADO = "nao_informado", "Não informado"


class ServicoInstalacao(models.TextChoices):
    MONITORAMENTO = "monitoramento", "Monitoramento de alarme"
    CONTROLE_ACESSO = "controle_acesso", "Controle de acesso"


class PrecisaoLocal(models.TextChoices):
    ENDERECO = "endereco", "Endereço exato"
    RUA = "rua", "Na rua (sem o número)"
    BAIRRO = "bairro", "No bairro (aproximado)"
    CIDADE = "cidade", "Centro da cidade (aproximado)"
    MANUAL = "manual", "Marcado à mão"


class TipoSensor(models.TextChoices):
    IVP = "ivp", "IVP (infravermelho passivo)"
    IVA = "iva", "IVA (infravermelho ativo)"
    SM = "sm", "SM (sensor magnético)"
    FOTOSSENSOR = "fotossensor", "Fotossensor"
    A_CONFIRMAR = "a_confirmar", "A confirmar"


class Localizacao(models.TextChoices):
    INTERNA = "interna", "Interna"
    EXTERNA = "externa", "Externa"
    A_CONFIRMAR = "a_confirmar", "A confirmar"


class TipoEquipamento(models.TextChoices):
    TECLADO = "teclado", "Teclado"
    SIRENE = "sirene", "Sirene"
    MODULO_GPRS = "modulo_gprs", "Módulo GPRS"
    MODULO_ETHERNET = "modulo_ethernet", "Módulo Ethernet"
    BATERIA = "bateria", "Bateria"
    CONTROLE_REMOTO = "controle_remoto", "Controle remoto"
    REPETIDOR = "repetidor", "Repetidor"
    OUTRO = "outro", "Outro"


class SituacaoEquipamento(models.TextChoices):
    VENDIDO = "vendido", "Vendido ao cliente"
    COMODATO = "comodato", "Em comodato"
    DA_GR = "da_gr", "Pertence à GR"


class OperadoraChip(models.TextChoices):
    CLARO = "claro", "Claro"
    VIVO_KITE = "vivo_kite", "Vivo Kite"
    VIVO_SMART = "vivo_smart", "Vivo Smart"


class FormaPagamento(models.TextChoices):
    PIX = "pix", "Pix"
    BOLETO = "boleto", "Boleto"
    CARTAO_CREDITO = "cartao_credito", "Cartão de crédito"
    CARTAO_DEBITO = "cartao_debito", "Cartão de débito"
    TRANSFERENCIA = "transferencia", "Transferência"
    DINHEIRO = "dinheiro", "Dinheiro"
    OUTRO = "outro", "Outro"


class TipoServico(models.TextChoices):
    INSTALACAO = "instalacao", "Mão de obra da instalação"
    VISITA = "visita", "Taxa de visita"
    MANUTENCAO = "manutencao", "Manutenção"
    OUTRO = "outro", "Outro"


class SituacaoChip(models.TextChoices):
    EM_ESTOQUE = "em_estoque", "Em estoque"
    INSTALADO = "instalado", "Instalado"
    REMOVIDO = "removido", "Removido"
    DEVOLVIDO = "devolvido", "Devolvido"
    NAO_RECUPERADO = "nao_recuperado", "Não recuperado"
    PERDIDO = "perdido", "Perdido"
    BAIXADO = "baixado", "Inativo / baixado"


# ---------------------------------------------------------------------------
# TABELA-BASE
# Não vira tabela sozinha (abstract = True). Ela só guarda as colunas que TODAS
# as outras tabelas têm em comum, para não repetir código:
#   - id: código único (o "uuid" do diagrama), gerado automaticamente
#   - validacao: confirmado / a confirmar / divergente
#   - criado_em e atualizado_em: datas preenchidas automaticamente
# ---------------------------------------------------------------------------

class RegistroBase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    validacao = models.CharField(
        "Validação",
        max_length=20,
        choices=Validacao.choices,
        default=Validacao.A_CONFIRMAR,
    )
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        abstract = True


def campo_dinheiro(nome):
    """Cria um campo de valor em reais (até 99.999.999,99), opcional."""
    return models.DecimalField(
        nome,
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )


class ComValores(models.Model):
    """
    Colunas financeiras de tudo que é instalado (central, equipamento, DVR, câmera).
    Assim como RegistroBase, não vira tabela sozinha: só empresta as colunas.
    """

    situacao = models.CharField(
        "Situação",
        max_length=20,
        choices=SituacaoEquipamento.choices,
        blank=True,
    )
    custo = campo_dinheiro("Custo (GR pagou)")
    preco_cobrado = campo_dinheiro("Cobrado do cliente")

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# PARTE 1: CLIENTE -> INSTALAÇÃO -> CENTRAL -> PARTIÇÃO / ZONA
# ---------------------------------------------------------------------------

class Cliente(RegistroBase):
    nome = models.CharField("Nome", max_length=200, help_text="Nome fantasia, como a equipe conhece o cliente.")
    grupo = models.CharField(
        "Grupo",
        max_length=20,
        choices=GrupoCliente.choices,
        default=GrupoCliente.NAO_INFORMADO,
    )
    # Dados de contato e documento. Só o necessário para contrato e cobrança (LGPD):
    # quem vê clientes no site (Admin, Comercial e Financeiro) vê estes campos.
    razao_social = models.CharField("Razão social", max_length=200, blank=True)
    cpf_cnpj = models.CharField("CPF/CNPJ", max_length=20, blank=True)
    email = models.EmailField("E-mail", blank=True)
    telefone = models.CharField("Telefone", max_length=30, blank=True)
    telefone_2 = models.CharField("Telefone 2", max_length=30, blank=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        # Endereço da ficha completa deste cliente no site.
        # O painel de cadastro usa isso para mostrar o botão "Ver no site".
        return reverse("cadastro:ficha_cliente", args=[self.pk])


class Instalacao(RegistroBase):
    # ForeignKey = a "FK" do diagrama: liga esta linha a uma linha de OUTRA tabela.
    # Aqui: cada instalação pertence a UM cliente (e um cliente pode ter várias).
    # PROTECT impede apagar um cliente que ainda tem instalações.
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        related_name="instalacoes",
        verbose_name="Cliente",
    )
    # A conta Sigma é só uma referência externa, guardada como TEXTO
    # (assim não perde zeros à esquerda, como em "0001").
    # Não é a chave principal: quem identifica a instalação é o "id" (uuid).
    conta_sigma = models.CharField("Conta Sigma", max_length=20, blank=True)
    tipo_servico = models.CharField(
        "Serviço", max_length=20,
        choices=ServicoInstalacao.choices, default=ServicoInstalacao.MONITORAMENTO,
    )
    endereco = models.CharField("Endereço", max_length=255, blank=True)
    observacoes = models.TextField(
        "Observações", blank=True,
        help_text="O que precisa ser conferido nesta conta.",
    )
    # Localização no mapa (marcada à mão, colando as coordenadas do Google Maps)
    latitude = models.DecimalField("Latitude", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Longitude", max_digits=9, decimal_places=6, null=True, blank=True)
    precisao_local = models.CharField("Precisão da localização", max_length=10,
                                      choices=PrecisaoLocal.choices, blank=True)

    # Financeiro (a mensalidade é por conta/instalação)
    mensalidade = campo_dinheiro("Mensalidade")
    dia_vencimento = models.PositiveSmallIntegerField(
        "Dia do vencimento",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    data_inicio = models.DateField("Início do monitoramento", null=True, blank=True)
    forma_pagamento = models.CharField(
        "Forma de pagamento", max_length=20, choices=FormaPagamento.choices, blank=True,
    )

    class Meta:
        # Todas as contas têm 4 dígitos, então a ordem do texto
        # coincide com a ordem numérica crescente.
        ordering = ["conta_sigma"]
        # Permissão própria: só quem tem "ver_financeiro" vê valores e pagamentos.
        # Cada perfil (grupo) recebe algumas destas chaves; o Admin tem todas.
        permissions = [
            ("ver_clientes", "Pode ver e editar clientes e instalações"),
            ("ver_financeiro", "Pode ver e editar o financeiro dos clientes"),
            ("ver_funcionarios", "Pode ver e editar os funcionários"),
            ("ver_financeiro_funcionarios", "Pode ver o financeiro dos funcionários"),
            ("ver_contas_pagar", "Pode ver e lançar as contas a pagar da GR"),
            ("ver_agenda", "Pode ver e marcar compromissos na agenda"),
            ("ver_manutencoes", "Pode ver e abrir ordens de serviço (instalações e manutenções)"),
        ]
        # Nomes em minúscula: o Django coloca a maiúscula sozinho quando
        # o nome aparece no começo de um título.
        verbose_name = "instalação"
        verbose_name_plural = "instalações"

    def __str__(self):
        return f"{self.conta_sigma} - {self.cliente.nome}"


class Central(RegistroBase, ComValores):
    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="centrais",
        verbose_name="Instalação",
    )
    marca_modelo = models.CharField(
        "Marca / modelo",
        max_length=100,
        # help_text = texto de ajuda que aparece junto do campo na tela.
        help_text=(
            "Só o painel da central, ex.: ACTIVE 8 JFL, AMT 8000. "
            "Teclado, sirene, bateria e módulos vão em Equipamentos."
        ),
    )

    class Meta:
        verbose_name = "central"
        verbose_name_plural = "centrais"

    def clean(self):
        # Regra de negócio: impede cadastrar um equipamento como se fosse central.
        # clean() roda quando alguém salva pelo formulário do site.
        texto = self.marca_modelo.lower()
        palavras_de_equipamento = [
            "teclado", "sirene", "bateria", "módulo", "modulo",
            "gprs", "ethernet", "controle", "repetidor",
        ]
        for palavra in palavras_de_equipamento:
            if palavra in texto:
                raise ValidationError(
                    {
                        "marca_modelo": (
                            f'"{self.marca_modelo}" parece um equipamento, não uma central. '
                            "Cadastre na seção Equipamentos da instalação."
                        )
                    }
                )

    def __str__(self):
        return f"{self.marca_modelo} ({self.instalacao})"

    @property
    def nome_item(self):
        return f"Central {self.marca_modelo}"


class Particao(RegistroBase):
    """Opcional: só existe para centrais que usam partições."""

    central = models.ForeignKey(
        Central,
        on_delete=models.CASCADE,
        related_name="particoes",
        verbose_name="Central",
    )
    nome = models.CharField("Nome", max_length=100)

    class Meta:
        verbose_name = "partição"
        verbose_name_plural = "partições"
        constraints = [
            # Não pode haver duas partições com o mesmo nome na mesma central.
            models.UniqueConstraint(
                fields=["central", "nome"],
                name="particao_nome_unico_na_central",
                # Mensagem nossa, no lugar da mensagem automática do Django.
                violation_error_message="Já existe uma partição com esse nome nesta central.",
            )
        ]

    def __str__(self):
        return self.nome


class Zona(RegistroBase, ComValores):
    central = models.ForeignKey(
        Central,
        on_delete=models.CASCADE,
        related_name="zonas",
        verbose_name="Central",
    )
    # null=True e blank=True deixam a partição OPCIONAL (centrais sem partição).
    particao = models.ForeignKey(
        Particao,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="zonas",
        verbose_name="Partição",
    )
    numero = models.PositiveIntegerField("Número")
    nome = models.CharField("Nome", max_length=100)
    tipo_sensor = models.CharField(
        "Tipo de sensor",
        max_length=20,
        choices=TipoSensor.choices,
        default=TipoSensor.A_CONFIRMAR,
    )
    # Localização é independente da partição (interna/externa).
    localizacao = models.CharField(
        "Localização",
        max_length=20,
        choices=Localizacao.choices,
        default=Localizacao.A_CONFIRMAR,
    )
    observacao = models.TextField("Observação", blank=True)

    class Meta:
        ordering = ["central", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["central", "numero"],
                name="zona_numero_unico_na_central",
                violation_error_message="Já existe uma zona com esse número nesta central.",
            )
        ]

    def clean(self):
        # Regra de negócio: a partição escolhida tem que ser da MESMA central da zona.
        if self.particao and self.particao.central_id != self.central_id:
            raise ValidationError(
                {"particao": "A partição precisa pertencer à mesma central da zona."}
            )

    def __str__(self):
        return f"Zona {self.numero} - {self.nome}"

    @property
    def nome_item(self):
        # O sensor de cada zona também é um equipamento com custo e preço.
        curto = {"ivp": "IVP", "iva": "IVA", "sm": "SM", "fotossensor": "fotossensor"}
        tipo = curto.get(self.tipo_sensor, "(tipo a confirmar)")
        return f"Sensor {tipo} · zona {self.numero} {self.nome}"


# ---------------------------------------------------------------------------
# PARTE 2: EQUIPAMENTOS, DVR/CÂMERAS E CHIPS
# ---------------------------------------------------------------------------

class Equipamento(RegistroBase, ComValores):
    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="equipamentos",
        verbose_name="Instalação",
    )
    tipo = models.CharField("Tipo", max_length=20, choices=TipoEquipamento.choices)
    marca_modelo = models.CharField("Marca / modelo", max_length=100, blank=True)
    serial = models.CharField("Número de série", max_length=100, blank=True)
    # situacao, custo e preco_cobrado vêm de ComValores

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.instalacao}"

    @property
    def nome_item(self):
        return self.get_tipo_display() + (f" {self.marca_modelo}" if self.marca_modelo else "")


class DVR(RegistroBase, ComValores):
    """Gravador (DVR/NVR). O serial é DO GRAVADOR, não das câmeras."""

    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="gravadores",
        verbose_name="Instalação",
    )
    modelo = models.CharField("Modelo", max_length=100)
    serial = models.CharField("Número de série", max_length=100, blank=True)
    ip = models.CharField("IP", max_length=50, blank=True)
    hd_info = models.CharField("HD / gravação", max_length=100, blank=True)

    class Meta:
        verbose_name = "DVR/NVR"
        verbose_name_plural = "DVRs/NVRs"

    def __str__(self):
        return f"{self.modelo} ({self.instalacao})"

    @property
    def nome_item(self):
        return f"DVR/NVR {self.modelo}"


class Camera(RegistroBase, ComValores):
    dvr = models.ForeignKey(
        DVR,
        on_delete=models.CASCADE,
        related_name="cameras",
        verbose_name="DVR/NVR",
    )
    nome = models.CharField("Nome", max_length=100)

    class Meta:
        verbose_name = "câmera"
        verbose_name_plural = "câmeras"

    def __str__(self):
        return self.nome

    @property
    def nome_item(self):
        return f"Câmera {self.nome}"


class Chip(RegistroBase):
    operadora = models.CharField(
        "Operadora / plano", max_length=20, choices=OperadoraChip.choices
    )
    # Tudo abaixo é TEXTO de propósito, para não perder zeros nem dígitos.
    linha = models.CharField("Linha", max_length=20, blank=True)
    iccid = models.CharField("ICCID", max_length=25, unique=True)
    ip = models.CharField("IP", max_length=50, blank=True)
    imei = models.CharField("IMEI", max_length=30, blank=True)
    situacao = models.CharField(
        "Situação",
        max_length=20,
        choices=SituacaoChip.choices,
        default=SituacaoChip.EM_ESTOQUE,
    )
    custo_mensal = models.DecimalField(
        "Custo mensal da linha",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Quanto a GR paga por mês por este chip.",
    )

    def __str__(self):
        return f"{self.get_operadora_display()} - {self.linha or self.iccid}"


class ChipInstalacao(RegistroBase):
    """
    Histórico: em qual instalação cada chip esteve, e quando.
    Assim o chip pode mudar de cliente sem perdermos o passado.
    Se data_fim estiver vazia, o chip ainda está lá.
    """

    chip = models.ForeignKey(
        Chip,
        on_delete=models.CASCADE,
        related_name="historico",
        verbose_name="Chip",
    )
    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="historico_chips",
        verbose_name="Instalação",
    )
    data_inicio = models.DateField("Data de início", null=True, blank=True)
    data_fim = models.DateField("Data de fim", null=True, blank=True)

    class Meta:
        verbose_name = "chip em instalação"
        verbose_name_plural = "histórico de chips"
        ordering = ["-data_inicio"]

    def __str__(self):
        return f"{self.chip} -> {self.instalacao}"


class Servico(RegistroBase):
    """
    Serviço cobrado numa instalação: mão de obra, taxa de visita, manutenção...
    Cada um tem a sua data, o valor cobrado e o custo para a GR.
    """

    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="servicos",
        verbose_name="Instalação",
    )
    tipo = models.CharField("Tipo", max_length=20, choices=TipoServico.choices)
    descricao = models.CharField("Descrição", max_length=200, blank=True)
    data = models.DateField("Data", null=True, blank=True)
    preco_cobrado = campo_dinheiro("Cobrado do cliente")
    custo = campo_dinheiro("Custo (GR pagou)")

    class Meta:
        verbose_name = "serviço"
        verbose_name_plural = "serviços"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.instalacao}"


class Pagamento(RegistroBase):
    """
    Pagamento de uma mensalidade: UM por conta por mês.
    competencia = o mês a que o pagamento se refere (guardamos sempre o dia 1).
    Ex.: a mensalidade de novembro/2026 tem competencia = 2026-11-01,
    mesmo que tenha sido paga em 03/12/2026 (data_pagamento).
    """

    instalacao = models.ForeignKey(
        Instalacao,
        on_delete=models.PROTECT,
        related_name="pagamentos",
        verbose_name="Instalação",
    )
    competencia = models.DateField("Mês de referência")
    valor = models.DecimalField(
        "Valor pago",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    # Pode ficar vazia só nos pagamentos trazidos da planilha antiga do financeiro,
    # que marcava "PAGO" sem dizer o dia. Na tela, a data continua obrigatória.
    data_pagamento = models.DateField("Data do pagamento", null=True, blank=True)
    forma = models.CharField("Forma de pagamento", max_length=20, choices=FormaPagamento.choices)
    observacao = models.CharField("Observação", max_length=200, blank=True)

    class Meta:
        verbose_name = "pagamento"
        verbose_name_plural = "pagamentos"
        ordering = ["-competencia"]
        constraints = [
            models.UniqueConstraint(
                fields=["instalacao", "competencia"],
                name="um_pagamento_por_mes",
                violation_error_message="Esta conta já tem pagamento registrado neste mês.",
            )
        ]

    def __str__(self):
        return f"{self.instalacao} - {self.competencia:%m/%Y}"


# ---------------------------------------------------------------------------
# CONTAS A PAGAR DA GR (despesas da empresa)
# ---------------------------------------------------------------------------

class CategoriaDespesa(models.TextChoices):
    FOLHA = "folha", "Folha e benefícios"
    IMPOSTOS = "impostos", "Impostos e encargos"
    SISTEMAS = "sistemas", "Sistemas e softwares"
    TELEFONIA = "telefonia", "Telefonia, chips e internet"
    VEICULOS = "veiculos", "Veículos e pedágio"
    CONSUMO = "consumo", "Energia e água"
    SERVICOS = "servicos", "Contador, advogada e serviços"
    FORNECEDORES = "fornecedores", "Fornecedores e equipamentos"
    PARCEIROS = "parceiros", "Parceiros e comissões"
    FREELANCERS = "freelancers", "Freelancers (policiais, limpeza)"
    EMPRESTIMOS = "emprestimos", "Empréstimos, acordos e parcelamentos"
    OUTROS = "outros", "Outros"


class Fornecedor(models.Model):
    """
    Quem a empresa paga: plataforma de monitoramento, operadora, locadora, contador... Cadastrado UMA vez,
    com o nome certo. Todas as contas desse fornecedor ficam ligadas a ele,
    e a ficha mostra quanto foi pago no ano e se o valor mudou.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField("Nome", max_length=100, unique=True)
    categoria = models.CharField("Categoria", max_length=20, choices=CategoriaDespesa.choices,
                                 default=CategoriaDespesa.OUTROS)
    forma_pagamento = models.CharField("Forma de pagamento", max_length=20,
                                       choices=FormaPagamento.choices, blank=True)
    ativo = models.BooleanField("Ativo", default=True, help_text="Desmarque quando a GR deixar de usar.")
    observacao = models.CharField("Observação", max_length=255, blank=True)
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "fornecedor"
        verbose_name_plural = "fornecedores"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class ContaFixa(models.Model):
    """
    Uma conta que se repete todo mês com o mesmo fornecedor (ex.: operadora, linha do monitoramento).
    O botão "Abrir o mês" cria a conta do mês a partir daqui: mesmo dia, mesmo valor.
    Um fornecedor pode ter várias (a operadora tem uma por linha).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.CASCADE, related_name="contas_fixas",
                                   verbose_name="Fornecedor")
    descricao = models.CharField("Descrição", max_length=150)
    dia_vencimento = models.PositiveSmallIntegerField(
        "Dia do vencimento", null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(31)])
    valor = models.DecimalField("Valor de sempre", max_digits=10, decimal_places=2,
                                validators=[MinValueValidator(Decimal("0"))])
    ativa = models.BooleanField("Ativa", default=True)

    class Meta:
        verbose_name = "conta fixa"
        verbose_name_plural = "contas fixas"
        ordering = ["dia_vencimento", "descricao"]

    def __str__(self):
        return self.descricao


class Acordo(models.Model):
    """
    Um parcelamento ou acordo: compra de equipamentos em 6 vezes, parcelamento do Simples, empréstimo...
    Cadastrado uma vez; cada parcela vira uma conta a pagar no mês em que vence.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="acordos",
                                   verbose_name="Fornecedor")
    descricao = models.CharField("Descrição", max_length=150, help_text="Ex.: NF 1234, parcelamento do Simples.")
    total_parcelas = models.PositiveSmallIntegerField("Total de parcelas", validators=[MinValueValidator(1)])
    observacao = models.CharField("Observação", max_length=255, blank=True)
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "parcelamento"
        verbose_name_plural = "parcelamentos"
        ordering = ["fornecedor__nome", "descricao"]

    def __str__(self):
        return f"{self.fornecedor} · {self.descricao}"


class ContaPagar(models.Model):
    """
    Uma conta que a GR precisa pagar (aluguel do carro, imposto, fornecedor...).
    competencia = o mês da conta (sempre dia 1), para listar mês a mês.
    vencimento  = o dia certo de pagar. Pode ficar vazio quando não tem data fixa.
    A situação (paga, atrasada, a vencer) é calculada sozinha: ninguém precisa
    trocar "A VENCER" para "ATRASADO" à mão.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    descricao = models.CharField("Descrição", max_length=150, help_text="Fornecedor ou o que é a conta.")
    categoria = models.CharField("Categoria", max_length=20, choices=CategoriaDespesa.choices,
                                 default=CategoriaDespesa.OUTROS)
    competencia = models.DateField("Mês")
    vencimento = models.DateField("Vencimento", null=True, blank=True)
    valor = models.DecimalField("Valor", max_digits=10, decimal_places=2,
                                validators=[MinValueValidator(Decimal("0"))])
    paga = models.BooleanField("Já foi paga", default=False)
    data_pagamento = models.DateField("Pago em", null=True, blank=True)
    valor_pago = campo_dinheiro("Valor pago")
    em_negociacao = models.BooleanField("Em negociação", default=False)
    # Usado só pela importação da planilha (marca o que aparecia todo mês).
    # Quem repete de verdade agora é a ContaFixa do fornecedor.
    recorrente = models.BooleanField("Repetia na planilha", default=False, editable=False)
    observacao = models.CharField("Observação", max_length=255, blank=True)
    # De onde a conta veio (tudo opcional: conta avulsa não tem nenhum)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="contas", verbose_name="Fornecedor")
    conta_fixa = models.ForeignKey(ContaFixa, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="contas", verbose_name="Conta fixa")
    acordo = models.ForeignKey(Acordo, on_delete=models.CASCADE, null=True, blank=True,
                               related_name="parcelas", verbose_name="Parcelamento")
    parcela = models.PositiveSmallIntegerField("Parcela nº", null=True, blank=True)
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "conta a pagar"
        verbose_name_plural = "contas a pagar"
        ordering = ["competencia", "vencimento", "descricao"]

    def __str__(self):
        quando = f"{self.vencimento:%d/%m/%Y}" if self.vencimento else f"{self.competencia:%m/%Y}"
        return f"{self.descricao} ({quando})"

    def situacao(self, hoje):
        """'paga', 'negociacao', 'atrasada' ou 'a_vencer', olhando a data de hoje."""
        if self.paga:
            return "paga"
        if self.em_negociacao:
            return "negociacao"
        # sem vencimento: vence no último dia do mês dela
        limite = self.vencimento or self.competencia.replace(
            day=calendar.monthrange(self.competencia.year, self.competencia.month)[1])
        return "atrasada" if hoje > limite else "a_vencer"


# ---------------------------------------------------------------------------
# RH: FUNCIONÁRIOS DA GR
# ---------------------------------------------------------------------------

class Escala(models.TextChoices):
    DOZE_36 = "12x36", "12x36"
    CINCO_2 = "5x2", "5x2"


class Turno(models.TextChoices):
    DIURNO = "diurno", "Diurno"
    NOTURNO = "noturno", "Noturno"


class TipoContrato(models.TextChoices):
    CLT = "clt", "CLT"
    PJ = "pj", "PJ"
    ESTAGIO = "estagio", "Estágio"
    TEMPORARIO = "temporario", "Temporário"


class SituacaoFuncionario(models.TextChoices):
    ATIVO = "ativo", "Ativo"
    FERIAS = "ferias", "Férias"
    AFASTADO = "afastado", "Afastado"
    AFASTADO_INSS = "afastado_inss", "Afastado (INSS)"
    DESLIGADO = "desligado", "Desligado"


class DiaSemana(models.IntegerChoices):
    # mesmos números que o Python usa: 0 = segunda ... 6 = domingo
    SEGUNDA = 0, "Segunda"
    TERCA = 1, "Terça"
    QUARTA = 2, "Quarta"
    QUINTA = 3, "Quinta"
    SEXTA = 4, "Sexta"
    SABADO = 5, "Sábado"
    DOMINGO = 6, "Domingo"


def campo_horas(nome):
    """Quantidade de horas (ex.: 20 ou 7,5), opcional."""
    return models.DecimalField(
        nome, max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )


class Funcionario(RegistroBase):
    # --- Cadastro (RH) ---
    nome = models.CharField("Nome completo", max_length=200)
    codigo_folha = models.CharField(
        "Código na folha", max_length=20, blank=True,
        help_text="Número do funcionário no sistema do contador.",
    )
    cargo = models.CharField("Cargo", max_length=100, blank=True)
    tipo_contrato = models.CharField(
        "Tipo de contrato", max_length=20, choices=TipoContrato.choices, default=TipoContrato.CLT,
    )
    situacao = models.CharField(
        "Situação", max_length=20, choices=SituacaoFuncionario.choices, default=SituacaoFuncionario.ATIVO,
    )
    data_admissao = models.DateField("Data de admissão", null=True, blank=True)
    data_desligamento = models.DateField("Data de desligamento", null=True, blank=True)
    escala = models.CharField("Escala", max_length=10, choices=Escala.choices)
    turno = models.CharField("Turno", max_length=10, choices=Turno.choices, blank=True)
    hora_entrada = models.TimeField("Entrada", null=True, blank=True)
    hora_saida = models.TimeField("Saída", null=True, blank=True)
    # Calendário da escala: é com isso que o sistema conta os dias de cada mês
    folga_1 = models.PositiveSmallIntegerField(
        "1ª folga da semana (5x2)", choices=DiaSemana.choices, default=DiaSemana.SABADO,
    )
    folga_2 = models.PositiveSmallIntegerField(
        "2ª folga da semana (5x2)", choices=DiaSemana.choices, default=DiaSemana.DOMINGO,
    )
    plantao_referencia = models.DateField(
        "Um dia de plantão (12x36)", null=True, blank=True,
        help_text="Qualquer dia em que a pessoa trabalhou. O sistema conta dia sim, dia não a partir dele.",
    )

    # --- Dados pessoais (só quem vê o cadastro completo) ---
    cpf = models.CharField("CPF", max_length=14, blank=True)
    data_nascimento = models.DateField("Data de nascimento", null=True, blank=True)
    telefone = models.CharField("Telefone", max_length=30, blank=True)
    email = models.EmailField("E-mail", blank=True)
    endereco = models.CharField("Endereço", max_length=255, blank=True)
    contato_emergencia = models.CharField(
        "Contato de emergência", max_length=200, blank=True, help_text="Nome e telefone.",
    )
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="funcionario", verbose_name="Login no sistema",
        help_text="Se a pessoa usa o site da GR, escolha o login dela.",
    )
    observacoes = models.TextField("Observações", blank=True)

    # --- Financeiro do funcionário ---
    salario = campo_dinheiro("Salário")
    ajuda_custo_transporte = campo_dinheiro("Ajuda de custo (transporte)")  # vazio = não recebe
    recebe_vr = models.BooleanField("Recebe VR", default=True)
    recebe_cesta = models.BooleanField("Recebe cesta básica", default=True)
    optante_vt = models.BooleanField("Optante do VT", default=False)
    bonificacao_fixa = campo_dinheiro("Bonificação fixa por mês")

    class Meta:
        verbose_name = "funcionário"
        verbose_name_plural = "funcionários"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    @property
    def descricao_escala(self):
        from .escalas import descricao  # import aqui dentro para não dar import circular
        texto = descricao(self)
        return f"{texto} · noturno" if self.turno == Turno.NOTURNO else texto

    @property
    def em_folha(self):
        """Entra na folha do mês? (desligado não entra)"""
        return self.situacao != SituacaoFuncionario.DESLIGADO


class ValoresFolha(RegistroBase):
    """
    Valores de referência da folha e dados da empresa no contador.
    Existe UMA linha só: use ValoresFolha.atual() para pegar.
    """

    codigo_empresa = models.CharField("Código da empresa no contador", max_length=20, blank=True)
    razao_social = models.CharField("Razão social", max_length=200, blank=True)
    cnpj = models.CharField("CNPJ", max_length=20, blank=True)
    tipo_calculo = models.CharField("Tipo de cálculo (contador)", max_length=10, default="11")
    piso_salarial = campo_dinheiro("Piso salarial")
    vr_dia = campo_dinheiro("VR por dia trabalhado")
    vt_unitario = campo_dinheiro("VT unitário")
    cesta_basica = campo_dinheiro("Cesta básica (por mês)")
    dias_5x2 = models.PositiveSmallIntegerField("Dias trabalhados padrão no 5x2", default=21)
    dias_12x36 = models.PositiveSmallIntegerField("Dias trabalhados padrão no 12x36", default=15)

    class Meta:
        verbose_name = "valores da folha"
        verbose_name_plural = "valores da folha"

    def __str__(self):
        return "Valores de referência da folha"

    @classmethod
    def atual(cls):
        return cls.objects.first() or cls.objects.create()

    def dias_padrao(self, escala):
        return self.dias_12x36 if escala == Escala.DOZE_36 else self.dias_5x2


class LancamentoFolha(RegistroBase):
    """O que muda todo mês para cada funcionário: dias, horas extras, faltas..."""

    funcionario = models.ForeignKey(
        Funcionario, on_delete=models.PROTECT, related_name="lancamentos", verbose_name="Funcionário",
    )
    competencia = models.DateField("Mês de referência")  # sempre o dia 1
    dias_trabalhados = models.PositiveSmallIntegerField("Dias trabalhados", default=0)
    he_50 = campo_horas("Horas extras 50%")
    he_100 = campo_horas("Horas extras 100%")
    horas_noturnas = campo_horas("Horas noturnas")
    horas_noturnas_20 = campo_horas("Horas noturnas 20%")
    faltas_parciais = campo_horas("Faltas parciais (horas)")
    dias_faltas = models.PositiveSmallIntegerField("Dias de falta", null=True, blank=True)
    dsr_faltas = models.PositiveSmallIntegerField("DSR faltas", null=True, blank=True)
    horas_atraso = campo_horas("Horas de atraso")
    feriados_100 = campo_horas("Feriados 100% (horas)")
    bonificacao = campo_dinheiro("Bonificação")
    desconto = campo_dinheiro("Desconto")
    observacao = models.CharField("Observação", max_length=200, blank=True)

    class Meta:
        verbose_name = "lançamento da folha"
        verbose_name_plural = "lançamentos da folha"
        ordering = ["funcionario__nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["funcionario", "competencia"],
                name="um_lancamento_por_mes",
                violation_error_message="Este funcionário já tem lançamento neste mês.",
            )
        ]

    def __str__(self):
        return f"{self.funcionario} - {self.competencia:%m/%Y}"


# ---------------------------------------------------------------------------
# HISTÓRICO: quem mudou o quê, e quando (auditoria)
# ---------------------------------------------------------------------------

class AcaoHistorico(models.TextChoices):
    CRIOU = "criou", "Criou"
    EDITOU = "editou", "Editou"
    REMOVEU = "removeu", "Removeu"


class Historico(models.Model):
    """
    Uma linha para cada alteração feita no sistema.
    É preenchida sozinha pelo auditoria.py; ninguém edita esta tabela à mão.
    """

    data = models.DateTimeField("Data e hora", auto_now_add=True, db_index=True)
    # SET_NULL: se o usuário um dia for apagado, o histórico continua (com o nome guardado ao lado)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Usuário",
    )
    usuario_nome = models.CharField("Nome do usuário", max_length=150)
    acao = models.CharField("Ação", max_length=10, choices=AcaoHistorico.choices)
    tipo = models.CharField("Tipo", max_length=50, db_index=True)        # ex.: "zona", "pagamento"
    objeto_id = models.CharField("Id do item", max_length=64)
    objeto_texto = models.CharField("Item", max_length=255)               # ex.: "Zona 2 - Cozinha"
    cliente_id = models.CharField("Id do cliente", max_length=64, blank=True, db_index=True)
    cliente_nome = models.CharField("Cliente", max_length=200, blank=True)
    # Lista de mudanças: [{"campo": "Mensalidade", "antes": "120,00", "depois": "150,00"}, ...]
    alteracoes = models.JSONField("Alterações", default=list, blank=True)

    class Meta:
        verbose_name = "histórico"
        verbose_name_plural = "histórico"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.data:%d/%m/%Y %H:%M} {self.usuario_nome} {self.acao} {self.tipo}"



# ---------------------------------------------------------------------------
# AGENDA: compromissos do comercial, do financeiro e da técnica
# ---------------------------------------------------------------------------

class SetorAgenda(models.TextChoices):
    COMERCIAL = "comercial", "Comercial"
    FINANCEIRO = "financeiro", "Financeiro"
    TECNICO = "tecnico", "Técnico"
    GERAL = "geral", "Geral (todos)"


class Compromisso(models.Model):
    """Uma linha na agenda: visita a cliente, reunião, cobrança, entrega..."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    titulo = models.CharField("O que é", max_length=150, help_text="Ex.: Visita para orçamento, Reunião com contador.")
    setor = models.CharField("Setor", max_length=12, choices=SetorAgenda.choices, default=SetorAgenda.GERAL)
    data = models.DateField("Dia")
    hora_inicio = models.TimeField("Começa", null=True, blank=True, help_text="Vazio = o dia todo.")
    hora_fim = models.TimeField("Termina", null=True, blank=True)
    # SET_NULL: se o cliente ou o usuário for apagado, o compromisso continua na agenda
    cliente = models.ForeignKey(
        Cliente, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="compromissos", verbose_name="Cliente",
    )
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="compromissos", verbose_name="Responsável",
    )
    local = models.CharField("Onde", max_length=200, blank=True)
    observacao = models.TextField("Observação", blank=True)
    concluido = models.BooleanField("Feito", default=False)
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "compromisso"
        verbose_name_plural = "compromissos"
        ordering = ["data", "hora_inicio"]

    def __str__(self):
        return f"{self.data:%d/%m} {self.titulo}"

    def clean(self):
        if self.hora_fim and not self.hora_inicio:
            raise ValidationError({"hora_inicio": "Informe a hora de começo (ou deixe as duas vazias)."})
        if self.hora_inicio and self.hora_fim and self.hora_fim <= self.hora_inicio:
            raise ValidationError({"hora_fim": "Precisa ser depois da hora de começo."})


# ---------------------------------------------------------------------------
# ORDENS DE SERVIÇO: instalações, manutenções e visitas técnicas
#
# Cada pedido vira uma "OS" com número. Ela passa por estas situações:
#   Agendada -> Em andamento -> Concluída
#   Pendente: ainda sem dia marcado, ou precisa ser remarcada (passou do dia,
#             faltou peça, cliente ausente...). Cancelada: não vai mais ser feita.
# ---------------------------------------------------------------------------

class CorTipoOS(models.TextChoices):
    # Cada valor é também uma classe do gr.css (.tipo-azul, .tipo-verde...)
    AZUL = "azul", "Azul"
    VERDE = "verde", "Verde"
    LARANJA = "laranja", "Laranja"
    ROXO = "roxo", "Roxo"
    CINZA = "cinza", "Cinza"


class TipoOS(models.Model):
    """
    Os tipos de OS (Instalação, Manutenção, Retirada...). Antes eram uma lista
    fixa no código; agora são uma tabela, para criar tipos novos pela tela.
    Tipo que já foi usado não é apagado: é desativado (some das OS novas,
    mas as OS antigas continuam mostrando o nome dele).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField("Nome", max_length=60, unique=True,
                            error_messages={"unique": "Já existe um tipo com esse nome."})
    cor = models.CharField("Cor na lista", max_length=10, choices=CorTipoOS.choices, default=CorTipoOS.CINZA,
                           help_text="Só para achar o tipo mais rápido na lista de OS.")
    ativo = models.BooleanField("Ativo", default=True,
                                help_text="Desmarque para não aparecer mais nas OS novas. As antigas continuam com ele.")
    criado_em = models.DateTimeField("Criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "tipo de OS"
        verbose_name_plural = "tipos de OS"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class SituacaoOS(models.TextChoices):
    # As 5 situações da especificação. ("Aguardando data" deixou de existir:
    # OS sem dia marcado é Pendente. Migração de dados no passo 3.)
    AGENDADA = "agendada", "Agendada"
    EM_ANDAMENTO = "andamento", "Em andamento"
    CONCLUIDA = "concluida", "Concluída"
    PENDENTE = "pendente", "Pendente"
    CANCELADA = "cancelada", "Cancelada"


# Situações em que a OS ainda precisa de alguém
SITUACOES_ABERTAS = [SituacaoOS.AGENDADA, SituacaoOS.EM_ANDAMENTO, SituacaoOS.PENDENTE]


class PrioridadeOS(models.TextChoices):
    BAIXA = "baixa", "Baixa"
    NORMAL = "normal", "Normal"
    ALTA = "alta", "Alta"
    URGENTE = "urgente", "Urgente"


class OrdemServico(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Número que a equipe fala ("OS 15"). Gerado sozinho no save().
    numero = models.PositiveIntegerField("Número", unique=True, editable=False)
    # PROTECT: não deixa apagar um tipo que alguma OS usa (o certo é desativar)
    tipo = models.ForeignKey(TipoOS, on_delete=models.PROTECT, related_name="ordens", verbose_name="Tipo")
    situacao = models.CharField("Situação", max_length=12, choices=SituacaoOS.choices, default=SituacaoOS.AGENDADA)
    prioridade = models.CharField("Prioridade", max_length=10, choices=PrioridadeOS.choices,
                                  default=PrioridadeOS.NORMAL)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="ordens_servico",
                                verbose_name="Cliente")
    instalacao = models.ForeignKey(Instalacao, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="ordens_servico", verbose_name="Conta")
    problema_relatado = models.TextField(
        "Problema relatado", help_text="Ex.: Sensor da cozinha disparando à noite; instalar 4 câmeras.",
    )
    data_agendada = models.DateField("Dia marcado", null=True, blank=True)
    hora_agendada = models.TimeField("Hora", null=True, blank=True)
    # Quem vai fazer o serviço: o LOGIN da pessoa (perfil Técnico), não a ficha do RH.
    # É com esse login que ela abre as OS dela no celular.
    # SET_NULL: se o login for apagado, a OS continua, só fica "a definir".
    tecnico_responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="os_como_tecnico", verbose_name="Técnico",
    )
    # Aviso para o Financeiro: este serviço deve ser cobrado. SEM valor:
    # quem decide se cobra e quanto é o Financeiro (passo 6).
    prevista_cobranca = models.BooleanField(
        "Prevista cobrança", default=False,
        help_text="Marque se este serviço deve ser cobrado do cliente. O valor quem decide é o Financeiro.",
    )
    servico_realizado = models.TextField("Serviço realizado", blank=True)
    data_conclusao = models.DateField("Concluída em", null=True, blank=True)
    # Horários reais do atendimento. Vazio = não registrado (nunca inventar).
    inicio = models.DateTimeField("Início do atendimento", null=True, blank=True)
    fim = models.DateTimeField("Fim do atendimento", null=True, blank=True)
    repetir_meses = models.PositiveSmallIntegerField(
        "Repetir a cada (meses)", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(24)],
        help_text="Ao concluir, o site já abre a próxima. Ex.: preventiva a cada 6 meses.",
    )
    anterior = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="seguintes", verbose_name="Gerada a partir da OS")
    criado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name="+", verbose_name="Criado por")
    criado_em = models.DateTimeField("Aberta em", auto_now_add=True)
    atualizado_em = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "ordem de serviço"
        verbose_name_plural = "ordens de serviço"
        ordering = ["-numero"]

    def __str__(self):
        return f"OS {self.numero} · {self.tipo} · {self.cliente}"

    def get_absolute_url(self):
        return reverse("cadastro:os_ficha", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.numero:
            ultimo = OrdemServico.objects.aggregate(m=models.Max("numero"))["m"] or 0
            self.numero = ultimo + 1
        if self.instalacao_id and not self.cliente_id:
            self.cliente_id = self.instalacao.cliente_id
        super().save(*args, **kwargs)

    @property
    def nome_tecnico(self):
        """Nome de quem vai: o nome completo do login, ou o próprio login. Vazio = a definir."""
        u = self.tecnico_responsavel
        return (u.get_full_name() or u.username) if u else ""

    @property
    def aberta(self):
        return self.situacao in SITUACOES_ABERTAS

    def atrasada(self, hoje):
        """Tinha dia marcado, o dia passou e ainda não foi concluída."""
        return self.aberta and self.data_agendada is not None and self.data_agendada < hoje
