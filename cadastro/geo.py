"""
GR Tático - localização dos clientes no mapa (arquivo geo.py).

Os endereços vêm do Sigma assim:
    "RUA PINDUCA SOARES 350 - CENTRO - Ibiúna/SP - Brasil - CEP: 18150000"
     rua e número          bairro   cidade/UF

ler_endereco()  separa rua, número, bairro, cidade, UF e CEP.
localizar()     descobre a latitude e longitude, tentando do mais preciso ao menos preciso:
                  1. rua com número          -> precisão "endereco"
                  2. só a rua                -> precisão "rua"
                  3. bairro                  -> precisão "bairro"
                  4. centro da cidade        -> precisão "cidade" (aproximado)
                Para 1 a 3 usa o Nominatim (o "buscador de endereços" gratuito do OpenStreetMap).
                Só o ENDEREÇO vai para lá: nada de nome, CPF ou telefone do cliente.
                Resultado longe da cidade (mais de 35 km) é descartado: evita pegar
                uma rua com o mesmo nome em outro lugar do Brasil.
"""

import json
import math
import re
import time
import unicodedata
import urllib.parse
import urllib.request

# Centro das cidades onde a GR tem clientes (latitude, longitude). Usado quando o
# endereço não é encontrado, e para conferir se o resultado está na cidade certa.
CIDADES = {
    "ibiuna": (-23.6565, -47.2225),
    "sao roque": (-23.5288, -47.1357),
    "mairinque": (-23.5466, -47.1836),
    "piedade": (-23.7124, -47.4256),
    "cotia": (-23.6038, -46.9190),
    "aracariguama": (-23.4386, -47.0608),
    "aluminio": (-23.5306, -47.2546),
    "vargem grande paulista": (-23.6031, -47.0262),
    "sao paulo": (-23.5505, -46.6333),
    "osasco": (-23.5329, -46.7917),
    "sorocaba": (-23.5015, -47.4526),
    "votorantim": (-23.5446, -47.4388),
    "barueri": (-23.5057, -46.8790),
    "santana de parnaiba": (-23.4439, -46.9178),
    "itapevi": (-23.5488, -46.9327),
    "embu das artes": (-23.6489, -46.8522),
    "jundiai": (-23.1857, -46.8978),
    "tapirai": (-23.9644, -47.5062),
    "itatiba": (-23.0058, -46.8389),
}

AGENTE = "GRTatico-Demonstracao/1.0"
NOMINATIM = "https://nominatim.openstreetmap.org/search"


def sem_acento(texto):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def ler_endereco(endereco):
    """Separa as partes do endereço do Sigma. Devolve um dicionário (partes que faltam ficam vazias)."""
    texto = (endereco or "").strip().lstrip("- ").strip()
    partes = {"rua": "", "numero": "", "bairro": "", "cidade": "", "uf": "", "cep": ""}
    m = re.search(r"CEP:\s*([\d.\-]+)", texto)
    if m:
        cep = re.sub(r"\D", "", m.group(1))
        partes["cep"] = f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else ""
    pedacos = [p.strip() for p in re.split(r"\s+-\s+", texto.split("CEP:")[0]) if p.strip()]
    for i, p in enumerate(pedacos):
        mc = re.match(r"^(.+?)/([A-Z]{1,2})$", p)  # o Sigma às vezes corta o estado: "São Roque/S"
        # a cidade nunca é o primeiro pedaço (ali é a rua) e "S/N" é "sem número", não cidade
        if mc and i > 0 and not re.search(r"\bS$", mc.group(1)):
            uf = mc.group(2)
            partes["cidade"], partes["uf"] = mc.group(1).strip(), uf if len(uf) == 2 else "SP"
            meio = pedacos[1:i]
            partes["bairro"] = meio[-1] if meio else ""
            break
    if pedacos:
        rua = pedacos[0]
        mn = re.match(r"^(.*?\D)\s*,?\s*(\d+[A-Za-z]?)(\s*/\s*\d+)?$", rua)
        if mn and not re.search(r"\bS/?N\b", rua, re.I):
            partes["rua"], partes["numero"] = mn.group(1).strip(" ,"), mn.group(2)
        else:
            partes["rua"] = re.sub(r"\s*\bS/?N\b", "", rua, flags=re.I).strip(" ,")
    # "Bairro" igual à cidade (ex.: "IBIUNA - Ibiúna/SP") não ajuda
    if sem_acento(partes["bairro"]) == sem_acento(partes["cidade"]):
        partes["bairro"] = ""
    return partes


def centro_da_cidade(cidade):
    return CIDADES.get(sem_acento(cidade))


def distancia_km(a, b):
    """Distância entre dois pontos (latitude, longitude) em km, pela curva da Terra."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _buscar(consulta, tempo_limite=20):
    """Uma consulta ao Nominatim. Devolve (lat, lon) ou None."""
    url = NOMINATIM + "?" + urllib.parse.urlencode({
        "q": consulta, "format": "json", "limit": 1, "countrycodes": "br",
    })
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(pedido, timeout=tempo_limite) as resposta:
        dados = json.loads(resposta.read().decode("utf-8"))
    if not dados:
        return None
    return float(dados[0]["lat"]), float(dados[0]["lon"])


def localizar(endereco, buscar=_buscar, so_cidade=False, pausa=1.1):
    """
    Devolve (lat, lon, precisao) ou None se nem a cidade for conhecida.
    "buscar" pode ser trocado nos testes. "pausa" respeita o limite do Nominatim (1 consulta por segundo).
    """
    p = ler_endereco(endereco)
    centro = centro_da_cidade(p["cidade"])
    if not so_cidade and p["cidade"]:
        local = f"{p['cidade']}, {p['uf'] or 'SP'}, Brasil"
        tentativas = []
        if p["rua"] and p["numero"]:
            tentativas.append((f"{p['rua']} {p['numero']}, {local}", "endereco"))
        if p["rua"]:
            tentativas.append((f"{p['rua']}, {local}", "rua"))
        if p["bairro"]:
            tentativas.append((f"{p['bairro']}, {local}", "bairro"))
        for consulta, precisao in tentativas:
            try:
                achou = buscar(consulta)
            except Exception:
                achou = None  # sem internet ou serviço fora do ar: tenta o próximo jeito
            if pausa:
                time.sleep(pausa)
            if achou and (centro is None or distancia_km(achou, centro) <= 35):
                return achou[0], achou[1], precisao
    if centro:
        return centro[0], centro[1], "cidade"
    return None


def _buscar_rapido(consulta):
    """Para quando a pessoa está esperando a página salvar: desiste em 5 segundos."""
    return _buscar(consulta, tempo_limite=5)


PRECISAO_TEXTO = {
    "endereco": "no endereço exato",
    "rua": "na rua (sem o número)",
    "bairro": "no bairro (aproximado)",
    "cidade": "no centro da cidade (aproximado)",
}


def relocalizar(inst):
    """
    Endereço mudou: procura o lugar novo e já grava na instalação (sem salvar).
    Devolve uma frase para mostrar na tela, dizendo onde o cliente ficou no mapa.
    Só o ENDEREÇO vai para o OpenStreetMap (LGPD).
    """
    if not (inst.endereco or "").strip():
        inst.latitude = inst.longitude = None
        inst.precisao_local = ""
        return "Sem endereço: a conta saiu do mapa."
    achou = localizar(inst.endereco, buscar=_buscar_rapido, pausa=0.3)
    if achou is None:
        inst.latitude = inst.longitude = None
        inst.precisao_local = ""
        return ("Não reconheci a cidade do endereço, então a conta saiu do mapa. "
                "Confira a cidade ou cole as coordenadas do Google Maps.")
    lat, lon, precisao = achou
    inst.latitude, inst.longitude = round(lat, 6), round(lon, 6)
    inst.precisao_local = precisao
    texto = f"No mapa: {PRECISAO_TEXTO.get(precisao, precisao)}."
    if precisao in ("bairro", "cidade"):
        texto += " Se quiser o ponto certo, cole as coordenadas do Google Maps em Editar instalação."
    return texto


def nome_bonito(texto):
    """'SÃO ROQUE' -> 'São Roque'; 'JARDIM NOVA IBIÚNA' -> 'Jardim Nova Ibiúna'. Texto já com minúsculas fica igual."""
    texto = (texto or "").strip()
    if not texto or not texto.isupper():
        return texto
    pequenas = {"DE", "DA", "DO", "DAS", "DOS", "E"}
    nome = " ".join(p.lower() if p in pequenas else p.capitalize() for p in texto.split())
    return nome[:1].upper() + nome[1:]


def cidade_e_bairro(endereco):
    """(cidade, bairro) já com a escrita arrumada."""
    p = ler_endereco(endereco)
    return nome_bonito(p["cidade"]), nome_bonito(p["bairro"])
