"""
GR Tático (demonstração) - cria dados FICTÍCIOS para mostrar o sistema.

Uso no terminal:
    python manage.py criar_demo            cria tudo (só se o banco estiver vazio)
    python manage.py criar_demo --zerar    apaga tudo e cria de novo (volta ao começo)

Nada aqui é real: nomes, endereços, telefones, CPFs e valores foram inventados.
As datas são montadas a partir de HOJE, então a agenda e as contas sempre
parecem "do mês atual", não importa quando o comando rodar.

Acessos criados (usuário / senha):
    admin       / demo-admin      Admin (vê tudo)
    comercial   / demo-comercial  Comercial
    financeiro  / demo-financeiro Financeiro
    rh          / demo-rh         RH
    tecnico     / demo-tecnico    Técnico (Marcos)
    diego       / demo-diego      Técnico (Diego)
    visitante  / visitante       Visitante (vê tudo menos Equipe e Histórico)
"""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from cadastro import perfis
from cadastro.agenda import somar_meses
from cadastro.fornecedores import abrir_mes
from cadastro.models import (
    DVR,
    Acordo,
    Camera,
    Central,
    Chip,
    ChipInstalacao,
    Cliente,
    Compromisso,
    ContaFixa,
    ContaPagar,
    Equipamento,
    Fornecedor,
    Funcionario,
    Historico,
    Instalacao,
    LancamentoFolha,
    OrdemServico,
    Pagamento,
    Particao,
    Servico,
    TipoOS,
    ValoresFolha,
    Zona,
)

D = Decimal

# Tipos de OS usados nas OS de exemplo: chave curta -> (nome, cor na lista).
# Os mesmos nomes que a migração 0003 cria.
TIPOS_DEMO = {
    "instalacao": ("Instalação", "azul"),
    "manutencao": ("Manutenção (defeito)", "laranja"),
    "preventiva": ("Manutenção preventiva", "verde"),
    "retirada": ("Retirada de equipamento", "roxo"),
    "visita": ("Visita técnica / orçamento", "cinza"),
}

ACESSOS = [
    # usuário, senha, nome, perfil
    ("admin", "demo-admin", "Carla Mendes", perfis.ADMIN),
    ("comercial", "demo-comercial", "Bruno Lacerda", "comercial"),
    ("financeiro", "demo-financeiro", "Tatiane Rocha", "financeiro"),
    ("rh", "demo-rh", "Helena Prado", "rh"),
    ("tecnico", "demo-tecnico", "Marcos Teixeira", "tecnico"),
    ("diego", "demo-diego", "Diego Ramos", "tecnico"),
    ("visitante", "visitante", "Visitante", "visitante"),
]

# Centro das cidades (públicos) + ruas e bairros inventados
CIDADES = {
    "Ibiúna": ((-23.6565, -47.2225), ["Centro", "Jardim Vista Alegre", "Vila Nova", "Recanto das Águas"]),
    "São Roque": ((-23.5288, -47.1357), ["Centro", "Jardim Bandeirantes", "Vila Lageado", "Parque das Flores"]),
    "Mairinque": ((-23.5466, -47.1836), ["Centro", "Jardim Cruzeiro", "Vila Barreto"]),
    "Piedade": ((-23.7124, -47.4256), ["Centro", "Jardim Itapuã"]),
}
RUAS = ["Rua das Acácias", "Rua dos Ipês", "Avenida Brasil", "Rua Sete de Setembro", "Rua das Palmeiras",
        "Rua São José", "Avenida das Nações", "Rua Dom Pedro II", "Rua dos Girassóis", "Rua Bela Vista",
        "Estrada do Sol Nascente", "Rua Tiradentes", "Rua das Orquídeas", "Avenida Santos Dumont"]

# nome, grupo, cidade, mensalidade, forma, serviço
CLIENTES = [
    ("Padaria Pão Dourado", "comercio", "São Roque", "189.90", "boleto", "monitoramento"),
    ("Mercado Bom Preço", "comercio", "Ibiúna", "249.90", "pix", "monitoramento"),
    ("Clínica Sorriso Feliz", "comercio", "São Roque", "219.90", "boleto", "monitoramento"),
    ("Escola Pequenos Passos", "comercio", "Mairinque", "299.90", "boleto", "monitoramento"),
    ("Auto Peças Estrada", "comercio", "Ibiúna", "179.90", "pix", "monitoramento"),
    ("Farmácia Saúde Já", "comercio", "São Roque", "199.90", "cartao_credito", "monitoramento"),
    ("Condomínio Recanto Verde", "condominio", "São Roque", "459.90", "boleto", "controle_acesso"),
    ("Condomínio Vale do Sol", "condominio", "Ibiúna", "389.90", "boleto", "monitoramento"),
    ("Pousada Serra Azul", "comercio", "Ibiúna", "229.90", "pix", "monitoramento"),
    ("Loja Casa & Cia", "comercio", "Mairinque", "169.90", "pix", "monitoramento"),
    ("Pet Shop Amigo Fiel", "comercio", "São Roque", "149.90", "pix", "monitoramento"),
    ("Restaurante Sabor da Roça", "comercio", "Ibiúna", "209.90", "boleto", "monitoramento"),
    ("Academia Corpo Ativo", "comercio", "São Roque", "199.90", "cartao_debito", "monitoramento"),
    ("Posto Avenida", "comercio", "Mairinque", "329.90", "boleto", "monitoramento"),
    ("Residência Oliveira", "residencia", "São Roque", "129.90", "pix", "monitoramento"),
    ("Residência Martins", "residencia", "Ibiúna", "119.90", "pix", "monitoramento"),
    ("Residência Souza", "residencia", "Ibiúna", "129.90", "boleto", "monitoramento"),
    ("Residência Almeida", "residencia", "São Roque", "139.90", "pix", "monitoramento"),
    ("Sítio Recanto Feliz", "residencia", "Ibiúna", "159.90", "pix", "monitoramento"),
    ("Chácara Boa Vista", "residencia", "Piedade", "149.90", "boleto", "monitoramento"),
    ("Residência Ferreira", "residencia", "Mairinque", "119.90", "", "monitoramento"),
    ("Igreja Comunidade Esperança", "outro", "São Roque", "99.90", "pix", "monitoramento"),
    ("Escritório Contábil Exato", "comercio", "São Roque", "", "", "monitoramento"),
    ("Depósito Material Forte", "comercio", "Ibiúna", "239.90", "boleto", "monitoramento"),
]

ZONAS_COMERCIO = [("Porta de entrada", "sm", "interna"), ("Salão", "ivp", "interna"), ("Estoque", "ivp", "interna"),
                  ("Escritório", "ivp", "interna"), ("Porta dos fundos", "sm", "interna"), ("Fachada", "iva", "externa")]
ZONAS_CASA = [("Porta da sala", "sm", "interna"), ("Sala", "ivp", "interna"), ("Cozinha", "ivp", "interna"),
              ("Quintal", "iva", "externa"), ("Garagem", "ivp", "externa")]


class Command(BaseCommand):
    help = "Cria dados fictícios para a demonstração do sistema."

    def add_arguments(self, parser):
        parser.add_argument("--zerar", action="store_true", help="Apaga tudo e cria de novo.")

    def handle(self, *args, zerar=False, **opcoes):
        if Cliente.objects.exists() and not zerar:
            self.stdout.write(self.style.WARNING(
                "O banco já tem dados. Para apagar e criar de novo: python manage.py criar_demo --zerar"))
            return
        self.hoje = timezone.localdate()
        self.sorteio = random.Random(2026)  # sempre o mesmo "sorteio": a demonstração fica igual
        with transaction.atomic():
            if zerar:
                self._zerar()
            usuarios = self._acessos()
            instalacoes = self._clientes()
            self._pagamentos(instalacoes)
            self._funcionarios(usuarios)
            self._contas_a_pagar()
            self._agenda(usuarios, instalacoes)
            self._ordens(usuarios, instalacoes)
            # O histórico das criações acima é só "sistema criou": começa limpo
            Historico.objects.all().delete()

        self.stdout.write(self.style.SUCCESS("Demonstração pronta!"))
        self.stdout.write(f"  Clientes: {Cliente.objects.count()} · contas: {Instalacao.objects.count()}")
        self.stdout.write(f"  Ordens de serviço: {OrdemServico.objects.count()} · compromissos: {Compromisso.objects.count()}")
        self.stdout.write("  Acessos (usuário / senha):")
        for usuario, senha, nome, perfil in ACESSOS:
            self.stdout.write(f"    {usuario:<11} / {senha:<16} {perfis.NOMES.get(perfil, perfil)}")

    # ------------------------------------------------------------------
    def _zerar(self):
        """Apaga na ordem certa (quem depende de quem), para o PROTECT não travar."""
        # TipoOS logo depois das OS: os tipos criados por visitantes também somem
        # (os 5 originais são criados de novo em _ordens)
        for modelo in (OrdemServico, TipoOS, Compromisso, Pagamento, Servico, ChipInstalacao, Chip, Camera, DVR,
                       Equipamento, Zona, Particao, Central, Instalacao, Cliente, ContaPagar, Acordo,
                       ContaFixa, Fornecedor, LancamentoFolha, Funcionario):
            modelo.objects.all().delete()
        User.objects.filter(username__in=[a[0] for a in ACESSOS]).delete()
        Historico.objects.all().delete()

    def _acessos(self):
        perfis.garantir_grupos()
        usuarios = {}
        for usuario, senha, nome, perfil in ACESSOS:
            u = User.objects.create_user(username=usuario, password=senha, first_name=nome)
            perfis.aplicar_perfil(u, perfil)
            usuarios[usuario] = u
        return usuarios

    def _clientes(self):
        s = self.sorteio
        instalacoes = []
        conta = 7001
        for i, (nome, grupo, cidade, mensalidade, forma, servico) in enumerate(CLIENTES):
            (lat, lon), bairros = CIDADES[cidade]
            bairro = s.choice(bairros)
            rua = s.choice(RUAS)
            numero = s.randint(10, 1900)
            empresa = grupo in ("comercio", "condominio")
            cliente = Cliente.objects.create(
                nome=nome,
                grupo=grupo,
                razao_social=f"{nome} Ltda (fictícia)" if empresa else "",
                # Documentos e contatos inventados (alguns ficam "falta informar", como na vida real)
                cpf_cnpj=(f"00.000.{i:03d}/0001-00" if empresa else f"000.000.{i:03d}-00") if i % 5 else "",
                email=f"contato{i}@exemplo.com.br" if i % 3 else "",
                telefone=f"(11) 90000-{i:04d}" if i % 4 else "",
                validacao="confirmado" if i % 3 else "a_confirmar",
            )
            inst = Instalacao.objects.create(
                cliente=cliente,
                conta_sigma=str(conta),
                tipo_servico=servico,
                endereco=f"{rua.upper()} {numero} - {bairro.upper()} - {cidade}/SP - Brasil",
                # Perto do centro da cidade (até uns 2 km), para o mapa ter os pontos espalhados
                latitude=D(f"{lat + s.uniform(-0.018, 0.018):.6f}"),
                longitude=D(f"{lon + s.uniform(-0.018, 0.018):.6f}"),
                precisao_local="endereco" if i % 6 else "bairro",
                mensalidade=D(mensalidade) if mensalidade else None,
                dia_vencimento=s.choice([5, 10, 15, 20]) if mensalidade else None,
                data_inicio=somar_meses(self.hoje, -s.randint(3, 40)),
                forma_pagamento=forma,
                validacao="confirmado" if i % 3 else "a_confirmar",
                observacoes="Conferir o horário de abertura com o cliente." if i % 7 == 3 else "",
            )
            conta += s.randint(1, 9)
            instalacoes.append(inst)
            # Versão genérica: sem central, zonas, chips nem câmeras (são só de alarme)
        return instalacoes

    def _equipamentos(self, inst, grupo, i):
        s = self.sorteio
        central = Central.objects.create(
            instalacao=inst, marca_modelo=s.choice(["AMT 2018 E", "ACTIVE 20 Ultra", "AMT 8000", "ACTIVE 8"]),
            situacao=s.choice(["comodato", "vendido"]), custo=D("420.00"), preco_cobrado=D("690.00"),
        )
        particao = None
        if grupo == "condominio":
            particao = Particao.objects.create(central=central, nome="Área comum")
            Particao.objects.create(central=central, nome="Portaria")
        zonas = ZONAS_CASA if grupo == "residencia" else ZONAS_COMERCIO
        for n, (nome, sensor, local) in enumerate(zonas[: s.randint(3, len(zonas))], start=1):
            Zona.objects.create(central=central, particao=particao, numero=n, nome=nome,
                                tipo_sensor=sensor, localizacao=local, validacao="confirmado")
        Equipamento.objects.create(instalacao=inst, tipo="teclado", marca_modelo="XAT 2000 LCD", situacao="comodato")
        Equipamento.objects.create(instalacao=inst, tipo="sirene", marca_modelo="Sirene 120 dB", situacao="comodato")
        Equipamento.objects.create(instalacao=inst, tipo="bateria", marca_modelo="Bateria 12V 7Ah", situacao="vendido")
        if i % 3 == 0:
            dvr = DVR.objects.create(instalacao=inst, modelo="MHDX 1108", hd_info="HD 1 TB · 15 dias de gravação")
            for nome in ["Entrada", "Caixa", "Estacionamento", "Fundos"][: s.randint(2, 4)]:
                Camera.objects.create(dvr=dvr, nome=nome, situacao="comodato")
        chip = Chip.objects.create(
            operadora=s.choice(["claro", "vivo_kite", "vivo_smart"]),
            linha=f"(11) 9{i:04d}-0000", iccid=f"8955000000000000{i:04d}",
            situacao="instalado", custo_mensal=D("5.00"),
        )
        ChipInstalacao.objects.create(chip=chip, instalacao=inst, data_inicio=inst.data_inicio)

    def _pagamentos(self, instalacoes):
        """Últimos 5 meses pagos (quase todos); no mês atual, só quem já venceu."""
        s = self.sorteio
        mes_atual = self.hoje.replace(day=1)
        for inst in instalacoes:
            if not inst.mensalidade or not inst.forma_pagamento:
                continue
            for atras in range(5, -1, -1):
                competencia = somar_meses(mes_atual, -atras)
                if competencia < inst.data_inicio.replace(day=1):
                    continue
                venc = competencia.replace(day=inst.dia_vencimento)
                if atras == 0 and (venc > self.hoje or s.random() < 0.25):
                    continue  # ainda não venceu, ou está atrasado
                if atras == 1 and s.random() < 0.08:
                    continue  # um ou outro atrasado do mês passado
                Pagamento.objects.create(
                    instalacao=inst, competencia=competencia, valor=inst.mensalidade,
                    data_pagamento=min(venc + timedelta(days=s.randint(-3, 4)), self.hoje),
                    forma=inst.forma_pagamento,
                )

    def _funcionarios(self, usuarios):
        valores = ValoresFolha.atual()
        valores.razao_social = "Empresa de Demonstração Ltda"
        valores.piso_salarial = D("1900.00")
        valores.vr_dia = D("25.00")
        valores.vt_unitario = D("5.20")
        valores.cesta_basica = D("180.00")
        valores.save()
        h = time
        dados = [
            # nome, cargo, escala, turno, entrada, saída, salário, login
            ("Marcos Teixeira", "Técnico de campo", "5x2", "diurno", h(8), h(17), "2600.00", "tecnico"),
            ("Diego Ramos", "Técnico", "5x2", "diurno", h(8), h(17), "2400.00", "diego"),
            ("Juliana Castro", "Atendente", "12x36", "diurno", h(7), h(19), "2100.00", None),
            ("Rafael Nunes", "Atendente", "12x36", "noturno", h(19), h(7), "2100.00", None),
            ("Paula Viana", "Auxiliar administrativa", "5x2", "diurno", h(8), h(17), "2000.00", None),
            ("Tatiane Rocha", "Assistente financeiro", "5x2", "diurno", h(9), h(18), "2300.00", "financeiro"),
            ("Bruno Lacerda", "Vendedor", "5x2", "diurno", h(9), h(18), "2200.00", "comercial"),
        ]
        for n, (nome, cargo, escala, turno, entrada, saida, salario, login) in enumerate(dados):
            Funcionario.objects.create(
                nome=nome, cargo=cargo, escala=escala, turno=turno, hora_entrada=entrada, hora_saida=saida,
                data_admissao=somar_meses(self.hoje, -(6 + n * 5)),
                plantao_referencia=self.hoje - timedelta(days=n % 2) if escala == "12x36" else None,
                salario=D(salario), usuario=usuarios.get(login) if login else None,
                optante_vt=n % 2 == 0, validacao="confirmado",
            )

    def _contas_a_pagar(self):
        fixas = [
            # fornecedor, categoria, forma, [(descrição, dia, valor)]
            ("Sistema de Atendimento (exemplo)", "sistemas", "boleto", [("Licença do sistema", 10, "450.00")]),
            ("Operadora de Telefonia Alfa", "telefonia", "boleto", [("Celulares da equipe", 15, "340.00"),
                                                                    ("Linha fixa", 15, "89.90")]),
            ("Internet Fibra Beta", "telefonia", "pix", [("Internet do escritório", 8, "199.90")]),
            ("Locadora de Veículos Gama", "veiculos", "boleto", [("Carro da equipe de campo", 5, "2350.00")]),
            ("Contabilidade Delta", "servicos", "pix", [("Honorários do contador", 10, "890.00")]),
            ("Energia Elétrica", "consumo", "boleto", [("Conta de luz do escritório", 20, "310.00")]),
            ("Aluguel do Escritório", "outros", "boleto", [("Aluguel", 5, "2800.00")]),
        ]
        for nome, categoria, forma, contas in fixas:
            fornecedor = Fornecedor.objects.create(nome=nome, categoria=categoria, forma_pagamento=forma)
            for descricao, dia, valor in contas:
                ContaFixa.objects.create(fornecedor=fornecedor, descricao=descricao, dia_vencimento=dia, valor=D(valor))

        # Os últimos 3 meses e o atual, como se alguém tivesse clicado em "Abrir o mês"
        mes_atual = self.hoje.replace(day=1)
        for atras in range(3, -1, -1):
            abrir_mes(somar_meses(mes_atual, -atras))

        # Um parcelamento: compra de equipamentos em 6 vezes, começou há 2 meses
        distribuidora = Fornecedor.objects.create(nome="Distribuidora de Peças Ômega",
                                                  categoria="fornecedores", forma_pagamento="boleto")
        acordo = Acordo.objects.create(fornecedor=distribuidora, descricao="NF 1234 · peças e ferramentas",
                                       total_parcelas=6)
        for p in range(1, 7):
            competencia = somar_meses(mes_atual, p - 3)
            ContaPagar.objects.create(
                descricao=f"Distribuidora Ômega · NF 1234 parcela {p}", categoria="fornecedores",
                competencia=competencia, vencimento=competencia.replace(day=12), valor=D("780.00"),
                fornecedor=distribuidora, acordo=acordo, parcela=p,
            )
        ContaPagar.objects.create(descricao="Material de escritório", categoria="outros", competencia=mes_atual,
                                  vencimento=mes_atual.replace(day=18), valor=D("146.50"))

        # Pagas: tudo dos meses anteriores (menos uma, para aparecer "atrasada") e o que já venceu neste mês
        for c in ContaPagar.objects.all():
            if c.competencia < mes_atual or (c.vencimento and c.vencimento < self.hoje - timedelta(days=1)):
                if c.descricao == "Conta de luz do escritório" and c.competencia == somar_meses(mes_atual, -1):
                    continue
                c.paga = True
                c.data_pagamento = c.vencimento or c.competencia
                c.save()

    def _agenda(self, usuarios, instalacoes):
        hoje = self.hoje
        com, fin, tec, adm = usuarios["comercial"], usuarios["financeiro"], usuarios["tecnico"], usuarios["admin"]
        cli = [i.cliente for i in instalacoes]
        itens = [
            # dias a partir de hoje, hora, título, setor, responsável, cliente, local, feito
            (-6, time(10), "Visita para orçamento", "comercial", com, cli[2], "", True),
            (-3, None, "Fechar contas do mês passado", "financeiro", fin, None, "", True),
            (-1, time(14), "Apresentar proposta de contrato", "comercial", com, cli[4], "", False),
            (0, time(9, 30), "Reunião de equipe", "geral", adm, None, "Escritório", False),
            (0, time(10), "Cobrar mensalidades em atraso", "financeiro", fin, None, "", False),
            (0, time(15, 30), "Reunião com o síndico", "comercial", com, cli[6], "Salão de festas", False),
            (1, time(11), "Visita pós-venda", "comercial", com, cli[10], "", False),
            (2, None, "Conferir boletos da semana", "financeiro", fin, None, "", False),
            (3, time(16), "Ligar para os contatos do site", "comercial", com, None, "", False),
            (5, None, "Treinamento da equipe", "geral", adm, None, "Online", False),
            (8, time(10, 30), "Renovação de contrato", "comercial", adm, cli[7], "", False),
            (12, None, "Abrir a folha do mês", "financeiro", fin, None, "", False),
            (15, time(9), "Inventário do estoque", "tecnico", tec, None, "Depósito", False),
        ]
        for dias, hora, titulo, setor, resp, cliente, local, feito in itens:
            inicio = hora
            fim = time(hora.hour + 1, hora.minute) if hora and hora.hour < 23 else None
            Compromisso.objects.create(
                titulo=titulo, setor=setor, data=hoje + timedelta(days=dias), hora_inicio=inicio, hora_fim=fim,
                responsavel=resp, cliente=cliente, local=local, concluido=feito,
            )

    def _ordens(self, usuarios, instalacoes):
        hoje = self.hoje
        # O técnico da OS é o LOGIN da pessoa (perfil Técnico)
        marcos, diego = usuarios["tecnico"], usuarios["diego"]
        com = usuarios["comercial"]
        inst = instalacoes

        # Os tipos de OS já vêm da migração 0003. get_or_create: se alguém
        # renomeou ou apagou um deles na demonstração, ele é criado de novo.
        tipos = {}
        for chave, (nome, cor) in TIPOS_DEMO.items():
            tipos[chave], _ = TipoOS.objects.get_or_create(nome=nome, defaults={"cor": cor})

        def os_(tipo, situacao, i, problema, dias=None, hora=None, tecnico=None, prioridade="normal",
                servico="", repetir=None, conta=True, cobrar=False, horas=None):
            """horas: (início, fim) do atendimento, só nas concluídas. None = não registrado."""
            data = hoje + timedelta(days=dias) if dias is not None else None
            inicio = fim = None
            if horas and data:
                inicio, fim = (timezone.make_aware(datetime.combine(data, h)) for h in horas)
            return OrdemServico.objects.create(
                tipo=tipos[tipo], situacao=situacao, prioridade=prioridade,
                cliente=inst[i].cliente, instalacao=inst[i] if conta else None,
                problema_relatado=problema, data_agendada=data, hora_agendada=hora, tecnico_responsavel=tecnico,
                servico_realizado=servico, data_conclusao=data if situacao == "concluida" else None,
                inicio=inicio, fim=fim, prevista_cobranca=cobrar,
                repetir_meses=repetir, criado_por=com,
            )

        # Já feitas (a primeira fica sem horário registrado, para mostrar o "não registrado")
        anterior = os_("preventiva", "concluida", 3, "Revisão semestral prevista no contrato.",
                       -150, time(13), diego, servico="Revisão feita, uma peça desgastada trocada e tudo testado.",
                       repetir=6)
        os_("instalacao", "concluida", 14, "Instalação inicial do serviço contratado.", -40, time(8, 30), marcos,
            servico="Instalação concluída e explicada ao cliente.", horas=(time(8, 40), time(12, 15)))
        os_("manutencao", "concluida", 0, "Equipamento do salão parando de funcionar à noite.", -12, time(9), marcos,
            prioridade="alta", servico="Mau contato no cabo. Refeita a ligação e testado.",
            cobrar=True, horas=(time(9, 10), time(10, 5)))
        # Atrasada (o dia passou e não foi concluída)
        os_("manutencao", "agendada", 5, "Painel do equipamento não liga.", -2, time(10), diego, prioridade="alta",
            cobrar=True)
        # Hoje
        os_("instalacao", "andamento", 1, "Ampliar o serviço para o depósito.", 0, time(8, 30), marcos)
        os_("visita", "agendada", 8, "Orçamento para atender a área externa.", 0, time(14), diego)
        # Próximos dias
        proxima = os_("preventiva", "agendada", 3, "Preventiva periódica (a cada 6 meses). Anterior: OS 1.",
                      3, time(13), diego, repetir=6)
        proxima.anterior = anterior
        proxima.save(update_fields=["anterior"])
        os_("retirada", "agendada", 21, "Contrato encerrado. Retirar os equipamentos da empresa.", 6, time(9), marcos)
        os_("instalacao", "agendada", 18, "Cliente novo: instalação completa.", 9, time(14), marcos,
            prioridade="urgente")
        os_("manutencao", "agendada", 13, "Equipamento externo com funcionamento fraco.", 11, time(10), diego)
        # Sem dia marcado: Pendente (esperando alguém marcar o dia)
        os_("manutencao", "pendente", 2, "Equipamento da recepção com defeito. Aguardando peça do fornecedor.", tecnico=marcos)
        os_("visita", "pendente", 16, "Cliente pediu visita para conhecer outro serviço.")
        os_("manutencao", "pendente", 6, "Sistema do cliente fora do ar desde ontem.", prioridade="alta")
