"""
GR Tático - planilha da folha de pagamento (arquivo folha.py).

Duas tarefas:
  1. ler_planilha():   lê a planilha que o RH já usa ("Relação de valores para folha")
                       para importar os funcionários sem digitar de novo.
  2. montar_planilha(): monta a mesma planilha, pronta para mandar ao contador.

Usa a biblioteca openpyxl (instale com: pip install openpyxl).
Ela é importada dentro das funções, para o site continuar funcionando
mesmo antes de ela ser instalada.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# Códigos de evento do contador (linha 10 da planilha), na ordem das colunas D até R
COLUNAS = [
    # (título, código do evento, chave)
    ("Horas Extras 50%", 205, "he_50"),
    ("Horas Extras 100%", 200, "he_100"),
    ("Horas Noturnas", 25, "horas_noturnas"),
    ("Horas Noturnas 20%", 269, "horas_noturnas_20"),
    ("Faltas Parciais", 8069, "faltas_parciais"),
    ("Dias Faltas", 8792, "dias_faltas"),
    ("DSR Faltas", 8794, "dsr_faltas"),
    ("Vale Refeição", 500, "vr"),
    ("Ajuda de custo (Transporte)", 282, "ajuda"),
    ("Cesta Basica", 227, "cesta"),
    ("Vale Alimentação", 487, "va"),
    ("Dias trabalhados", 999, "dias"),
    ("Escala", 999, "escala"),
    ("Salario ", 9999, "salario"),
    ("Beneficio", 9999, "bonificacao"),
]
FORMATO_REAIS = '"R$"\\ #,##0.00;[Red]\\-"R$"\\ #,##0.00'


# ---------------------------------------------------------------------------
# Ajudantes para ler células "bagunçadas"
# ---------------------------------------------------------------------------

def numero(valor):
    """
    Tenta tirar um número da célula.
      2043.89 -> Decimal("2043.89");  "-" ou vazio -> None
      "20 Hrs (dia 15 e 20)" -> Decimal("20")   (o texto vai para a observação)
    """
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor))
    achado = re.search(r"\d+(?:[.,]\d+)?", str(valor))
    if not achado:
        return None
    try:
        return Decimal(achado.group().replace(",", "."))
    except InvalidOperation:
        return None


def inteiro(valor):
    n = numero(valor)
    return int(n) if n is not None else None


def texto(valor):
    return str(valor).strip() if valor is not None else ""


def eh_nao(valor):
    return texto(valor).lower().startswith("n")  # "Não", "não", "nao", "Não optante"


def escala_padrao(valor):
    return "12x36" if "12" in texto(valor) else "5x2"


# ---------------------------------------------------------------------------
# 1. Ler a planilha atual
# ---------------------------------------------------------------------------

def ler_planilha(caminho):
    from openpyxl import load_workbook

    # data_only=True: lê o RESULTADO das fórmulas (ex.: 147), e não a fórmula (=SUM(O13*7))
    livro = load_workbook(caminho, data_only=True)
    folha = livro.worksheets[0]

    competencia = folha["C7"].value
    if isinstance(competencia, datetime):
        competencia = competencia.date()
    empresa = {
        "codigo_empresa": texto(numero(folha["C4"].value) and int(numero(folha["C4"].value))),
        "razao_social": texto(folha["C5"].value),
        "cnpj": texto(folha["C6"].value),
        "competencia": competencia.replace(day=1) if isinstance(competencia, date) else None,
    }

    # Valores de referência (aba própria: rótulo na coluna A, valor na B)
    referencias = {}
    if "ValoresReferencias" in livro.sheetnames:
        nomes = {"piso": "piso_salarial", "vt": "vt_unitario", "vr": "vr_dia", "cesta": "cesta_basica"}
        for rotulo, valor in livro["ValoresReferencias"].iter_rows(min_col=1, max_col=2, values_only=True):
            for pedaco, campo in nomes.items():
                if rotulo and pedaco in texto(rotulo).lower():
                    referencias[campo] = numero(valor)

    # Cargos e opção de VT ficam na aba "FolhaPagamento", na mesma ordem
    extras = []
    if "FolhaPagamento" in livro.sheetnames:
        for linha in livro["FolhaPagamento"].iter_rows(min_row=2, values_only=True):
            if linha[0]:
                extras.append({"nome": texto(linha[0]).upper(), "cargo": texto(linha[1]), "vt": linha[8]})

    funcionarios = []
    for linha in folha.iter_rows(min_row=11, values_only=True):
        nome = texto(linha[2])
        if not nome:
            continue
        celulas = dict(zip([c[2] for c in COLUNAS], linha[3:18]))
        inss = texto(celulas["he_50"]).upper() == "INSS"

        # acha o cargo pela primeira palavra do nome
        extra = next((e for e in extras if e["nome"].split()[0] == nome.upper().split()[0]), {})

        observacoes = [texto(v) for v in linha[3:10] if isinstance(v, str) and re.search(r"[a-zA-Z]", v) and v.upper() != "INSS"]
        funcionarios.append({
            "codigo_folha": texto(numero(linha[1]) and int(numero(linha[1]))),
            "nome": nome,
            "cargo": extra.get("cargo", ""),
            "escala": escala_padrao(celulas["escala"]),
            "situacao": "afastado_inss" if inss else "ativo",
            "turno": "noturno" if numero(celulas["horas_noturnas"]) else "",
            "salario": numero(celulas["salario"]),
            "ajuda_custo_transporte": None if eh_nao(celulas["ajuda"]) or inss else numero(celulas["ajuda"]),
            "recebe_vr": not eh_nao(celulas["vr"]),
            "recebe_cesta": not eh_nao(celulas["cesta"]),
            "optante_vt": bool(extra) and not eh_nao(extra.get("vt")),
            # bonificação que vem na planilha passa a ser a bonificação fixa do mês
            "bonificacao_fixa": numero(celulas["bonificacao"]),
            "lancamento": None if inss else {
                "dias_trabalhados": int(numero(celulas["dias"]) or 0),
                "he_50": numero(celulas["he_50"]),
                "he_100": numero(celulas["he_100"]),
                "horas_noturnas": numero(celulas["horas_noturnas"]),
                "horas_noturnas_20": numero(celulas["horas_noturnas_20"]),
                "faltas_parciais": numero(celulas["faltas_parciais"]),
                "dias_faltas": inteiro(celulas["dias_faltas"]),
                "dsr_faltas": inteiro(celulas["dsr_faltas"]),
                "bonificacao": numero(celulas["bonificacao"]),
                "observacao": "; ".join(observacoes)[:200],
            },
        })
    return {"empresa": empresa, "referencias": referencias, "funcionarios": funcionarios}


# ---------------------------------------------------------------------------
# 2. Montar a planilha para o contador
# ---------------------------------------------------------------------------

def montar_planilha(empresa, competencia, linhas, referencias):
    """
    empresa:     {"codigo_empresa", "razao_social", "cnpj", "tipo_calculo"}
    competencia: date (dia 1 do mês)
    linhas:      uma por funcionário, já com os valores do mês (ver linhas_do_mes)
    referencias: {"piso_salarial", "vt_unitario", "vr_dia", "cesta_basica"}
    Devolve um Workbook do openpyxl (a view salva e manda para o navegador).
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    livro = Workbook()
    aba = livro.active
    aba.title = "Folha"
    negrito = Font(bold=True)

    # Cabeçalho, como na planilha original
    aba["A1"] = "RELAÇÃO DE VALORES PARA FOLHA DE PAGAMENTO"
    aba["A1"].font = Font(bold=True, size=13)
    aba.merge_cells("A1:D1")
    for linha, rotulo, valor in [
        (4, "Codigo Empresa:", empresa.get("codigo_empresa")),
        (5, "Razão Social:", empresa.get("razao_social")),
        (6, "Inscrição Cnpj:", empresa.get("cnpj")),
        (7, "Competencia:", competencia),
    ]:
        aba.cell(linha, 1, rotulo).font = negrito
        aba.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=2)
        celula = aba.cell(linha, 3, int(valor) if linha == 4 and str(valor).isdigit() else valor)
    aba["C7"].number_format = "mm/yyyy"

    # Títulos (linha 9) e códigos dos eventos (linha 10)
    cinza = PatternFill("solid", fgColor="D9D9D9")
    for coluna, (titulo, evento) in enumerate([("Tipo de", "Calculo"), ("Código", "Folha"), ("Nome dos", "Colaboradores")], start=1):
        aba.cell(9, coluna, titulo).font = negrito
        aba.cell(10, coluna, evento).font = negrito
    for coluna, (titulo, evento, _) in enumerate(COLUNAS, start=4):
        aba.cell(9, coluna, titulo).font = negrito
        aba.cell(10, coluna, evento).font = negrito
    for linha in (9, 10):
        for coluna in range(1, 4 + len(COLUNAS)):
            aba.cell(linha, coluna).fill = cinza
            aba.cell(linha, coluna).alignment = Alignment(horizontal="center", wrap_text=True)

    # Uma linha por funcionário
    for numero_linha, dados in enumerate(linhas, start=11):
        aba.cell(numero_linha, 1, int(empresa.get("tipo_calculo") or 11))
        codigo = dados.get("codigo_folha")
        aba.cell(numero_linha, 2, int(codigo) if str(codigo).isdigit() else codigo)
        aba.cell(numero_linha, 3, dados["nome"])
        for coluna, (_, _, chave) in enumerate(COLUNAS, start=4):
            valor = dados.get(chave)
            if isinstance(valor, Decimal):
                valor = float(valor) if valor != valor.to_integral() else int(valor)
            celula = aba.cell(numero_linha, coluna, valor)
            if chave in ("salario", "vr", "ajuda", "cesta", "bonificacao") and isinstance(valor, (int, float)):
                celula.number_format = FORMATO_REAIS

    larguras = {"A": 9, "B": 9, "C": 45, "D": 16, "E": 17, "F": 14, "G": 18, "H": 14, "I": 11, "J": 11,
                "K": 13, "L": 25, "M": 13, "N": 16, "O": 15, "P": 12, "Q": 15, "R": 13}
    for letra, largura in larguras.items():
        aba.column_dimensions[letra].width = largura

    # Aba de valores de referência, como na original
    ref = livro.create_sheet("ValoresReferencias")
    ref["A1"] = "Valores de referência"
    ref["A1"].font = negrito
    for linha, (rotulo, chave) in enumerate([
        ("Piso salarial", "piso_salarial"), ("VT unitário", "vt_unitario"),
        ("VR unitário", "vr_dia"), ("Aux. Cesta Básica", "cesta_basica"),
    ], start=2):
        ref.cell(linha, 1, rotulo)
        valor = referencias.get(chave)
        celula = ref.cell(linha, 2, float(valor) if valor is not None else None)
        celula.number_format = FORMATO_REAIS
    ref.column_dimensions["A"].width = 22
    ref.column_dimensions["B"].width = 14
    return livro


def linhas_do_mes(lancamentos, referencias):
    """
    Transforma os lançamentos do banco em linhas da planilha do contador,
    calculando VR (dias x valor do dia), cesta e ajuda de custo.
    """
    vr_dia = referencias.vr_dia or Decimal("0")
    linhas = []
    for lanc in lancamentos:
        f = lanc.funcionario
        if f.situacao == "afastado_inss":
            # igual à planilha original: "INSS" nas colunas do mês
            inss = {chave: "INSS" for _, _, chave in COLUNAS if chave not in ("ajuda", "escala", "salario", "bonificacao")}
            linhas.append({**inss, "codigo_folha": f.codigo_folha, "nome": f.nome,
                           "ajuda": "Não", "escala": f.get_escala_display().upper(), "salario": f.salario})
            continue
        linhas.append({
            "codigo_folha": f.codigo_folha,
            "nome": f.nome,
            "he_50": lanc.he_50,
            "he_100": lanc.he_100,
            "horas_noturnas": lanc.horas_noturnas,
            "horas_noturnas_20": lanc.horas_noturnas_20,
            "faltas_parciais": lanc.faltas_parciais,
            "dias_faltas": lanc.dias_faltas,
            "dsr_faltas": lanc.dsr_faltas,
            "vr": (vr_dia * lanc.dias_trabalhados) if f.recebe_vr else "Não",
            "ajuda": f.ajuda_custo_transporte if f.ajuda_custo_transporte is not None else "Não",
            "cesta": referencias.cesta_basica if f.recebe_cesta else "Não",
            "va": None,
            "dias": lanc.dias_trabalhados,
            "escala": f.get_escala_display().upper(),
            "salario": f.salario,
            "bonificacao": lanc.bonificacao,
        })
    return linhas
