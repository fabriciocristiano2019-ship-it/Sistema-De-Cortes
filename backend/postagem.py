"""Texto para postar: título, descrição e hashtags de cada vídeo pronto.

Quando o render termina, o sistema escreve o texto pronto para colar no Instagram (Reels) e
no YouTube (Shorts), no formato que chama atenção em corte de live:

    GTA 6 GAMEPLAY: NÃO ACREDITEI NO QUE ACONTECEU 😱

* **O nome do jogo sempre vai no título e nas hashtags.** Vem do campo "Nome do jogo" da
  janela Novo vídeo; vazio, o sistema procura no nome do arquivo e na fala.
* **O gancho é escolhido pelo que acontece no corte** (tiroteio, fuga, derrota, vitória, risada,
  assalto, corrida...) e nunca repete um título que já está na Biblioteca.
* **Se o G.R.I.O.T. achou uma busca em alta que combina com o corte** (``tendencias.py``), ela entra no título, na
  descrição e nas hashtags: "GTA 6 GAMEPLAY: FUGA DE MOTO NO LIMITE 🚓".
* Com um modelo de linguagem no .env, ele escreve o gancho e a descrição; o formato
  (jogo + GAMEPLAY + gancho) e as hashtags do jogo são garantidos do mesmo jeito.

O texto fica num .txt ao lado do vídeo, em output/, e aparece na tela com botão de copiar.
"""
import hashlib
import json
import re

from . import llm, texto
from .censura import tem_palavrao

TITULO_MAX = 95            # o YouTube aceita 100; o Reels mostra o começo, onde fica o jogo
HASHTAGS_MAX = 12

# Jogos conhecidos: (nome no título, hashtag base, formas de escrever no arquivo ou na fala)
JOGOS = [
    ("GTA 6", "gta6", r"gta\s*(6|vi)\b|grand theft auto (6|vi)\b"),
    ("GTA 5", "gta5", r"gta\s*(5|v)\b|gta\s*rp|grand theft auto (5|v)\b"),
    ("Minecraft", "minecraft", r"minecraft"),
    ("Fortnite", "fortnite", r"fortnite"),
    ("Free Fire", "freefire", r"free\s*fire"),
    ("Valorant", "valorant", r"valorant"),
    ("CS2", "cs2", r"\bcs\s*2\b|counter[\s-]*strike|\bcsgo\b"),
    ("League of Legends", "leagueoflegends", r"league of legends|\blol\b"),
    ("Roblox", "roblox", r"roblox"),
    ("Warzone", "warzone", r"warzone|call of duty|\bcod\b"),
    ("EA FC", "eafc", r"\bea\s*fc\b|\bfifa\b"),
    ("Red Dead Redemption 2", "rdr2", r"red dead|\brdr\s*2\b"),
    ("Elden Ring", "eldenring", r"elden ring"),
    ("Rocket League", "rocketleague", r"rocket league"),
    ("Apex Legends", "apexlegends", r"\bapex\b"),
    ("PUBG", "pubg", r"\bpubg\b"),
    ("Clash Royale", "clashroyale", r"clash royale"),
    ("Brawl Stars", "brawlstars", r"brawl stars"),
    ("Among Us", "amongus", r"among us"),
    ("Dota 2", "dota2", r"\bdota\b"),
    ("Rainbow Six", "rainbowsix", r"rainbow six|\br6\b"),
    ("Overwatch", "overwatch", r"overwatch"),
    ("Genshin Impact", "genshinimpact", r"genshin"),
    ("Resident Evil", "residentevil", r"resident evil"),
    ("The Last of Us", "thelastofus", r"the last of us"),
    ("God of War", "godofwar", r"god of war"),
]

# O que pode acontecer num corte. chaves: palavras da fala que indicam a situação; vale: palavras que uma busca em alta
# pode usar só por ser essa situação (as outras precisam ter sido faladas).
SITUACOES = {
    "tiro": {"nome": "tiroteio", "emoji": "💥", "hashtags": ["#tiroteio", "#acao"], "vale": {"tiroteio", "tiro", "tiros"},
             "chaves": {"tiro", "tiros", "atira", "atirou", "atirei", "atirando", "bala", "balas", "arma", "fuzil", "sniper", "headshot", "bomba",
                        "granada", "explodiu", "explosao", "tiroteio", "rajada", "municao"},
             "ganchos": ["TIROTEIO INSANO 💥", "CHUVA DE BALA 💥", "QUE TIROTEIO FOI ESSE? 🤯", "TROCA DE TIRO SEM PARAR 💥",
                         "O TIROTEIO MAIS LOUCO DA LIVE 💥", "NO MEIO DO TIROTEIO 😱", "ESSE TIROTEIO SAIU DO CONTROLE 🔥",
                         "BALA PRA TODO LADO 💥", "TIROTEIO NO LIMITE 🔥", "AÇÃO SEM PARAR NESSE TIROTEIO 🔥",
                         "TENTA NÃO PISCAR NESSE TIROTEIO 👀", "EU NÃO ESPERAVA ESSE TIROTEIO 😳"]},
    "fuga": {"nome": "fuga da polícia", "emoji": "🚓", "hashtags": ["#fuga", "#policia"], "vale": {"fuga", "policia", "perseguicao"},
             "chaves": {"policia", "policial", "policiais", "viatura", "viaturas", "fugir", "fuga", "fugindo", "fugi", "perseguicao", "procurado",
                        "estrela", "estrelas"},
             "ganchos": ["FUGA INSANA DA POLÍCIA 🚓", "A POLÍCIA NÃO ESPERAVA ISSO 🚨", "DEU PRA FUGIR DA POLÍCIA? 🚓",
                         "PERSEGUIÇÃO INSANA DA POLÍCIA 🚨", "A FUGA MAIS LOUCA DA LIVE 🚓", "A POLÍCIA VEIO COM TUDO 🚨",
                         "FUGINDO DA POLÍCIA NO LIMITE 😱", "ESSA FUGA SAIU DO CONTROLE 🔥", "OLHA COMO ACABOU ESSA FUGA 👀",
                         "ESSA FUGA NÃO ACABAVA 🚓", "FUGA OU PRISÃO? 🚨", "TENTA NÃO PISCAR NESSA FUGA 👀"]},
    "derrota": {"nome": "derrota", "emoji": "💀", "hashtags": ["#fail", "#rage"], "vale": {"fail"},
                "chaves": {"morri", "morreu", "morrer", "morto", "perdi", "perdemos", "matou", "mataram", "eliminado", "acabou"},
                "ganchos": ["ESSE FINAL FOI CRUEL 💀", "NÃO ACREDITO QUE ISSO ACONTECEU 💀", "DEU TUDO ERRADO NO FINAL 😭", "ESSA DOEU 💀",
                            "TAVA TUDO BEM ATÉ ISSO ACONTECER 💀", "ERA PRA TER DADO CERTO 😭", "OLHA COMO TERMINOU 💀",
                            "O FINAL MAIS TRISTE DA LIVE 😭", "UM ERRO E ACABOU TUDO 💀", "NINGUÉM ESPERAVA ESSE FINAL 😳",
                            "ESSE FINAL ME PEGOU 😱", "FIM DE JOGO? 💀"]},
    "vitoria": {"nome": "jogada", "emoji": "🔥", "hashtags": ["#clutch", "#jogadainsana"], "vale": {"jogada", "jogadas"},
                "chaves": {"ganhei", "ganhamos", "vitoria", "venci", "vencemos", "consegui", "conseguimos", "matei", "booyah", "clutch"},
                "ganchos": ["JOGADA INSANA 🔥", "ESSA JOGADA FOI DE OUTRO NÍVEL 🔥", "NINGUÉM ACREDITOU NESSA JOGADA 🤯", "EU CONSEGUI MESMO 🔥",
                            "A MELHOR JOGADA DA LIVE 🏆", "OLHA ESSA JOGADA 👀", "DEU CERTO E EU NEM ACREDITEI 🤯", "JOGADA DE CINEMA 🎬",
                            "QUE JOGADA FOI ESSA? 🤯", "ASSIM QUE SE FAZ 🔥", "ESSA VAI PRO TOPO DA LIVE 🏆", "NO SUFOCO, MAS DEU 🔥"]},
    "risada": {"nome": "momento engraçado", "emoji": "😂", "hashtags": ["#humor", "#engracado"],
               "vale": {"engracado", "engracados", "engracada", "engracadas", "risada", "risadas"},
               "chaves": {"kkk", "kkkk", "kkkkk", "haha", "hahaha", "rindo", "rir", "engracado", "engracada", "zoeira"},
               "ganchos": ["NÃO AGUENTEI DE RIR 😂", "O MAIS ENGRAÇADO DA LIVE 😂", "ISSO FOI MUITO ENGRAÇADO 🤣", "TENTA NÃO RIR 😂",
                           "RI MAIS DO QUE JOGUEI 🤣", "EU PASSEI MAL DE RIR 😂", "ESSA FOI BOA DEMAIS 🤣", "NÃO DEU PRA SEGURAR A RISADA 😂",
                           "O MOMENTO MAIS ZOEIRA DA LIVE 🤣", "OLHA A BAGUNÇA QUE DEU 😂", "RINDO ATÉ AGORA 🤣", "NINGUÉM ME LEVOU A SÉRIO 😂"]},
    "assalto": {"nome": "assalto", "emoji": "💰", "hashtags": ["#assalto", "#dinheiro"], "vale": {"assalto"},
                "chaves": {"assalto", "assaltar", "assaltando", "assaltei", "roubar", "roubo", "roubando", "roubei", "cofre", "joalheria"},
                "ganchos": ["O MAIOR ASSALTO DA LIVE 💰", "ESSE ASSALTO DEU CERTO? 💸", "O PLANO DO ASSALTO ERA ESSE 😎", "ASSALTO NO LIMITE 🔥",
                            "O ASSALTO SAIU DO CONTROLE 💥", "ESSE ASSALTO FOI DE CINEMA 🎬", "O ASSALTO MAIS LOUCO DA LIVE 💰",
                            "NO MEIO DO ASSALTO 😱", "ESSE ASSALTO VALEU O RISCO? 💸", "OLHA COMO ACABOU ESSE ASSALTO 👀",
                            "QUE ASSALTO FOI ESSE? 🤯", "TENTA NÃO PISCAR NESSE ASSALTO 👀"]},
    "dinheiro": {"nome": "dinheiro", "emoji": "💰", "hashtags": ["#dinheiro", "#rico"], "vale": {"dinheiro"},
                 "chaves": {"dinheiro", "grana", "milhao", "milhoes", "rico", "milionario"},
                 "ganchos": ["OLHA QUANTO DINHEIRO 🤑", "TUDO PELO DINHEIRO 💰", "DINHEIRO FÁCIL? NEM TANTO 💰", "VALEU O RISCO? 💸",
                             "O QUE EU FIZ POR ESSE DINHEIRO 💸", "TODO MUNDO QUERIA ESSE DINHEIRO 🤑", "ESSE DINHEIRO DEU TRABALHO 💰",
                             "O DINHEIRO FALOU MAIS ALTO 🤑", "QUANTO VALE ISSO? 💸", "SERÁ QUE COMPENSOU? 💰", "NUNCA FOI TÃO CARO 💸",
                             "ESSA GRANA MUDOU TUDO 🤑"]},
    "corrida": {"nome": "corrida", "emoji": "🏎️", "hashtags": ["#corrida", "#carros"], "vale": {"corrida"},
                "chaves": {"carro", "moto", "aviao", "helicoptero", "corrida", "acelera", "batida", "bateu", "capotou", "capotei", "drift"},
                "ganchos": ["ESSA CORRIDA FOI INSANA 🏎️", "OLHA O QUE ACONTECEU COM O CARRO 😱", "MANOBRA IMPOSSÍVEL 🏎️", "PÉ EMBAIXO SEM FREIO 🏎️",
                            "ACELERA E NÃO OLHA PRA TRÁS 🔥", "QUE MANOBRA FOI ESSA? 🤯", "VELOCIDADE MÁXIMA 🏎️", "DIRIGINDO NO LIMITE 🔥",
                            "ESSA PASSOU PERTO 😱", "PILOTANDO FEITO LOUCO 🏎️", "TENTA NÃO PISCAR NESSA CORRIDA 👀", "PERDI O FREIO? 😱"]},
    # palavras comuns de live: só valem quando nenhuma das de cima aparece
    "reacao": {"nome": "reação", "emoji": "😱", "hashtags": ["#insano", "#momentosepicos"], "vale": set(),
               "chaves": {"caramba", "nossa", "meu", "absurdo", "inacreditavel", "acredito", "surreal", "insano", "olha", "mano"},
               "ganchos": ["NÃO ACREDITEI NO QUE ACONTECEU 😱", "ISSO NINGUÉM ESPERAVA 😳", "OLHA O QUE ACONTECEU 👀", "MINHA REAÇÃO DIZ TUDO 😱",
                           "EU FIQUEI SEM REAÇÃO 😳", "ISSO ACONTECEU MESMO? 🤯", "PARECE MENTIRA, MAS ACONTECEU 😱", "DO NADA ISSO ACONTECE 😳",
                           "NEM EU ENTENDI O QUE ROLOU 🤯", "OLHA ISSO COM CALMA 👀", "ESSA LIVE TÁ MALUCA 🔥", "EU TIVE QUE VER DE NOVO 🤯"]},
    "agito": {"nome": "ação", "emoji": "🔥", "hashtags": ["#acao", "#adrenalina"], "vale": set(), "chaves": set(),
              "ganchos": ["AÇÃO DO COMEÇO AO FIM 🔥", "PURA ADRENALINA 🔥", "SEM TEMPO PRA RESPIRAR 😱", "A LIVE PEGOU FOGO 🔥",
                          "TENTA NÃO PISCAR 👀", "O CAOS TOMOU CONTA 💥", "AÇÃO SEM PARAR 💥", "O MOMENTO MAIS TENSO DA LIVE 😱",
                          "SEGURA ESSA AÇÃO 🔥", "FOI TUDO MUITO RÁPIDO 🤯", "NO MEIO DO CAOS 💥", "CORAÇÃO A MIL 🔥"]},
    "geral": {"nome": "melhores momentos", "emoji": "🔥", "hashtags": ["#melhoresmomentos"], "vale": set(), "chaves": set(),
              "ganchos": ["MOMENTO MAIS INSANO DA LIVE 🔥", "ASSISTE ATÉ O FINAL 😱", "ISSO NINGUÉM ESPERAVA 😳", "OLHA O QUE ACONTECEU 👀",
                          "O MELHOR MOMENTO DA LIVE 🔥", "ESSE MOMENTO FICOU NA HISTÓRIA 🏆", "VOCÊ PRECISA VER ISSO 👀", "O CORTE DO DIA 🔥",
                          "FICA ATÉ O FIM 😱", "ESSA PARTE FOI BOA DEMAIS 🔥", "A LIVE PAROU NESSA HORA 😳", "PRA VER E REVER 👀"]},
}
NOMES_SITUACAO = {k: s["nome"] for k, s in SITUACOES.items()}
FRACAS = {"reacao", "agito", "geral"}
GANCHOS_PERGUNTA = ["VOCÊ FARIA ISSO? 🤔", "O QUE VOCÊ FARIA AQUI? 🤔", "E VOCÊ, TERIA CORAGEM? 🤔", "QUEM MAIS FARIA ISSO? 🤔"]
# Falar em "carro" não é corrida e falar em "arma" não é tiroteio: sozinhas, estas só decidem se o som também está agitado
SOLTAS = {"arma", "fuzil", "sniper", "municao", "carro", "moto", "aviao", "helicoptero", "estrela", "acabou"}
# Ganchos com uma busca em alta: {t} é o tema ("FUGA DE MOTO"), {e} o emoji da situação
MODELOS_DO_TEMA = ["{t} NO LIMITE {e}", "{t} E OLHA NO QUE DEU 😱", "{t} ATÉ O FINAL {e}", "{t} DEU CERTO? 🤔", "{t} SEM FREIO 🔥",
                   "{t} QUE NINGUÉM ESPERAVA 😳", "{t} DE OUTRO NÍVEL 🔥", "{t} DO COMEÇO AO FIM {e}", "{t} NA LIVE {e}", "{t} SEM PENSAR DUAS VEZES 🔥"]
MODELOS_PLURAL = ["{t} DA LIVE {e}", "{t} QUE VOCÊ PRECISA VER 👀", "{t} PRA VER E REVER {e}", "{t} DE HOJE {e}"]
COMPLEMENTOS = ["E NINGUÉM ESPERAVA", "DE NOVO", "AO VIVO", "ATÉ O FINAL", "NA LIVE DE HOJE", "E EU NÃO ACREDITEI", "SEM AVISO"]
AGITADO = 0.45             # média do mapa de ação (cortes.mapa_de_acao) que já conta como corte de ação
HASHTAGS_GERAIS = ["#gameplay", "#gamer", "#games", "#cortes", "#shorts", "#reels"]


def _fala(tl):
    """O texto falado que ficou no vídeo final (sem as partes cortadas)."""
    cortes = tl.get("cortes") or []
    ps = [w["p"] for w in tl["transcricao"]["palavras"]
          if not cortes or any(a - 0.05 <= w["i"] <= b + 0.05 for a, b in cortes)]
    return " ".join(ps).strip()


def _curto(t, limite=TITULO_MAX):
    t = re.sub(r"\s+", " ", str(t)).strip().strip('"“”')
    if len(t) <= limite:
        return t
    return t[:limite].rsplit(" ", 1)[0].rstrip(",;:-–") + "…"


def achar_jogo(*textos):
    """(nome, hashtag base) do primeiro jogo conhecido que aparece nos textos, ou (None, None)."""
    for t in textos:
        n = texto.normalizar(str(t or "")).replace("_", " ").replace("-", " ")
        for nome, tag, padrao in JOGOS:
            if re.search(padrao, n):
                return nome, tag
    return None, None


def _tag_do_jogo(jogo):
    conhecido = next((tag for nome, tag, _ in JOGOS if texto.normalizar(nome) == texto.normalizar(jogo)), None)
    if conhecido:
        return conhecido
    _, tag = achar_jogo(jogo)
    if tag:
        return tag
    inteira = ""
    for p in texto.normalizar(jogo).split():                  # nome comprido: hashtag com as primeiras palavras
        if inteira and len(inteira + p) > 22:
            break
        inteira += p
    return inteira[:30]


# --------------------------------------------------------------------------- #
# Que situação é essa, e que busca em alta combina com ela
# --------------------------------------------------------------------------- #
NUMEROS = {"dois": "2", "duas": "2", "tres": "3", "quatro": "4", "cinco": "5", "seis": "6", "sete": "7", "oito": "8", "nove": "9"}


def _palavras(fala):
    ps = {re.sub(r"[^a-z0-9]", "", texto.normalizar(p)) for p in str(fala).split()} - {""}
    if any(p.startswith("kkk") for p in ps):
        ps.add("kkk")
    return ps


def qual_situacao(fala, agitado=False):
    """A situação do corte pelas palavras da fala. As comuns ("mano", "olha") só valem se nenhuma outra aparece."""
    palavras = _palavras(fala)
    palavras = palavras if agitado else palavras - SOLTAS
    pontos = {k: len(palavras & s["chaves"]) for k, s in SITUACOES.items()}
    if pontos["assalto"]:
        pontos["assalto"] += pontos["dinheiro"]          # dinheiro de assalto conta para o assalto
    fortes = {k: n for k, n in pontos.items() if n and k not in FRACAS}
    if fortes:
        return max(fortes, key=fortes.get)
    if agitado:
        return "agito"
    return "reacao" if pontos["reacao"] else "geral"


def situacao_do_tema(tema):
    """A situação de uma busca ("fuga de moto" -> "fuga") ou de um título."""
    ps = _palavras(tema)
    pontos = {k: 2 * len(ps & s["vale"]) + len(ps & s["chaves"]) for k, s in SITUACOES.items() if k not in FRACAS}
    melhor = max(pontos, key=pontos.get)
    return melhor if pontos[melhor] else "geral"


def temas_do_corte(pesquisa, fala, situacao):
    """As buscas em alta que combinam com o corte, a mais específica primeiro.

    Toda palavra da busca precisa ter sido falada no corte, ou ser o próprio nome da situação. "Fuga de moto" só entra se
    falaram em moto: título e hashtag que não batem com o vídeo podem fazer o YouTube remover ele.
    """
    from . import tendencias
    if not pesquisa:
        return []
    ditas = _palavras(fala)
    raizes = {texto.raiz(p) for p in ditas} | {NUMEROS[p] for p in ditas if p in NUMEROS} | {p for p in ditas if p.isdigit()}
    vale = SITUACOES[situacao]["vale"]
    out = []
    for b in pesquisa.get("buscas") or []:
        ps = [p for p in b["chave"].split() if p not in tendencias.SEM_CONTEUDO]
        fortes = [p for p in ps if p not in tendencias.GENERICAS]
        if not tendencias.usavel(b["chave"]) or not all(p in vale or (p if p.isdigit() else texto.raiz(p)) in raizes for p in fortes):
            continue
        if not fortes:
            continue                                    # "melhores momentos" é procurado, mas fraco como gancho
        out.append((len(fortes), b))
    return [b for n, b in sorted(out, key=lambda x: -x[0])]


# --------------------------------------------------------------------------- #
# Gancho sem repetir
# --------------------------------------------------------------------------- #
def chave_do_titulo(titulo):
    """O título sem hashtag, emoji, acento e maiúscula: serve para saber se já foi usado."""
    return texto.normalizar(re.sub(r"#\S+", " ", str(titulo or "")))


def titulos_usados():
    """As chaves dos títulos que já estão na Biblioteca."""
    from . import biblioteca
    try:
        return {chave_do_titulo(v["titulo"]) for v in biblioteca.listar()}
    except OSError:
        return set()


def _separar_emoji(gancho):
    m = re.fullmatch(r"(.*?)\s*([^\w\s!?.,:%$-]*)", gancho, re.S)
    return m.group(1), m.group(2)


def _girar(lista, k):
    k = k % len(lista) if lista else 0
    return lista[k:] + lista[:k]


def escolher(situacao, jogo=None, semente=0, usados=(), temas=(), opcoes=None):
    """Um gancho da situação cujo título ainda não foi usado. Primeiro os que levam a busca em alta."""
    from . import tendencias
    s = SITUACOES[situacao]
    proprios = _girar(list(opcoes or s["ganchos"]), semente)
    com_tema = []
    for k in range(len(MODELOS_DO_TEMA)):
        for b in temas[:4]:
            plural = b["chave"].split()[0] in tendencias.NUCLEOS_PLURAL | {"melhores"}
            modelos = _girar(MODELOS_PLURAL if plural else MODELOS_DO_TEMA, semente)
            if k < len(modelos) and not (" NO " in modelos[k] and re.search(r" n[oa] ", b["tema"])):       # "no hospital no limite"
                com_tema.append(modelos[k].format(t=b["tema"].upper(), e=s["emoji"]))

    def livre(g):
        return chave_do_titulo(montar_titulo(jogo, g)) not in usados

    for g in com_tema + proprios:
        if livre(g):
            return g
    for c in _girar(COMPLEMENTOS, semente):
        for g in proprios:
            frase, emoji = _separar_emoji(g)
            novo = f"{frase} {c} {emoji}".strip()
            if not frase.endswith("?") and len(novo) <= 48 and livre(novo):
                return novo
    parte = 2
    while True:                                          # Biblioteca enorme: numera, mas não repete
        frase, emoji = _separar_emoji(proprios[0])
        if livre(f"{frase} PARTE {parte} {emoji}"):
            return f"{frase} PARTE {parte} {emoji}"
        parte += 1


def escolher_gancho(fala, semente=0, jogo=None, usados=(), pesquisa=None, agitado=False):
    """(gancho, hashtags do momento, buscas em alta que combinam) para o corte; cortes diferentes pegam ganchos diferentes."""
    from . import tendencias
    situacao = qual_situacao(fala, agitado)
    temas = temas_do_corte(pesquisa, fala, situacao)
    base = int(hashlib.md5(fala.encode("utf-8")).hexdigest(), 16) if fala else 0
    opcoes = GANCHOS_PERGUNTA + SITUACOES["geral"]["ganchos"] if situacao == "geral" and "?" in fala else None
    # "momentos engraçados" vai só na hashtag: um corte é um momento, e o gancho da situação chama mais atenção
    no_titulo = [b for b in temas if b["chave"].split()[0] in tendencias.NUCLEOS]
    gancho = escolher(situacao, jogo, base + semente, usados, no_titulo, opcoes)
    do_tema = [_tag_do_tema(b) for b in temas if b["tema"].upper() in gancho][:1] or [_tag_do_tema(b) for b in temas][:1]
    return gancho, list(dict.fromkeys([h for h in do_tema if h] + SITUACOES[situacao]["hashtags"])), temas


def _tag_do_tema(b):
    """'fuga da polícia' -> '#fugadapolicia' (só se couber bem numa descrição)."""
    tag = re.sub(r"[^a-z0-9]", "", texto.normalizar(b["tema"]))
    return f"#{tag}" if 3 < len(tag) <= 22 else None


TITULO_LIMITE = 100        # o YouTube aceita até 100 caracteres no título, hashtags incluídas


def montar_titulo(jogo, gancho, com_hashtags=True):
    """'GTA 6 GAMEPLAY: GANCHO 😱 #gta6 #shorts' (as hashtags entram se couberem em 100 caracteres)."""
    gancho = gancho.strip().rstrip(".")
    if not jogo:
        titulo = _curto(f"GAMEPLAY: {gancho}")
    else:
        prefixo = f"{jogo.upper()} GAMEPLAY"
        titulo = _curto(gancho) if texto.normalizar(gancho).startswith(texto.normalizar(prefixo)) \
            else _curto(f"{prefixo}: {gancho}")
    if com_hashtags:
        tags = ([f"#{_tag_do_jogo(jogo)}"] if jogo else ["#gameplay"]) + ["#shorts"]
        for h in tags:
            if len(titulo) + 1 + len(h) <= TITULO_LIMITE:
                titulo += " " + h
    return titulo


def _hashtags(jogo, extras=()):
    tags = []
    if jogo:
        t = _tag_do_jogo(jogo)
        tags += [f"#{t}", f"#{t}gameplay"]
        raiz = re.sub(r"\d+$", "", t)
        if raiz and raiz != t and len(raiz) >= 3:
            tags.append(f"#{raiz}")                  # #gta6 -> #gta também
    tags += HASHTAGS_GERAIS
    for h in extras:
        h = "#" + re.sub(r"[^a-z0-9]", "", texto.normalizar(str(h).lstrip("#")))
        if len(h) > 3:
            tags.append(h)
    vistos, out = set(), []
    for h in tags:
        if h not in vistos:
            vistos.add(h)
            out.append(h)
    return out[:HASHTAGS_MAX]


DESCRICAO_MAX = 100        # pedido do dono: cada descrição com no máximo 100 caracteres (hashtags incluídas)
MIN_HASHTAGS = 4           # hashtag ajuda a achar visualização: cada descrição leva pelo menos 4
MAX_HASHTAGS = 5           # o Instagram e o TikTok estariam aceitando só 5 por post (relatos de 2025 e 2026)


def _caber(partes, tags, limite=DESCRICAO_MAX):
    """Junta as frases e vai pondo hashtags enquanto couber no limite (de 4 a 5).

    Se a chamada ("Segue pra mais…") não deixar espaço para pelo menos 4 hashtags, ela sai; depois a frase encurta.
    """
    tags = list(dict.fromkeys(h for h in tags if h))
    partes = [x for x in partes if x]
    minimo = min(MIN_HASHTAGS, len(tags))
    while True:
        com = _caber_simples(partes, tags, limite)
        if com.count("#") >= minimo or not partes:
            return com
        if len(partes) > 1:
            partes = partes[:-1]
        elif len(partes[0]) > 20:
            partes = [_curto(partes[0], len(partes[0]) - 6)]
        else:
            return com


def _caber_simples(partes, tags, limite):
    partes = list(partes)
    while partes and len(" ".join(partes)) > limite:
        if len(partes) > 1:
            partes.pop()                         # a chamada sai antes da frase principal
        else:
            partes[0] = _curto(partes[0], limite - 1)
    t = " ".join(partes)
    n = 0
    for h in tags:
        if n < MAX_HASHTAGS and h not in t.split() and len(t) + 1 + len(h) <= limite:
            t = f"{t} {h}".strip()
            n += 1
    return t[:limite]


def _tags_da_rede(rede, jogo, momento=()):
    """As hashtags de cada rede, das mais importantes para as menos: jogo, o que acontece no corte, e as da rede."""
    tag = f"#{_tag_do_jogo(jogo)}" if jogo else None
    m = [h for h in momento if h]
    m1, m2 = (m + [None, None])[:2]
    dele = f"{tag}gameplay" if tag else None
    # no YouTube as 3 primeiras aparecem perto do título: jogo, momento e #shorts
    return {"instagram": [tag, m1, "#reels", dele, "#gameplay", m2, "#gamer"],
            "youtube": [tag, m1, "#shorts", dele, "#gameplay", m2, "#gamer"],
            "tiktok": [tag, m1, "#fyp", "#viral", dele, m2, "#gaming"]}[rede]


def hashtags_por_rede(jogo, situacoes=()):
    """{instagram, youtube, tiktok}: até 5 hashtags do jogo para cada rede, para a janela Tendências."""
    momento = [SITUACOES[s]["hashtags"][0] for s in dict.fromkeys(situacoes) if s != "geral"][:2]
    return {r: " ".join(list(dict.fromkeys(h for h in _tags_da_rede(r, jogo, momento) if h and not tem_palavrao(h)))[:MAX_HASHTAGS])
            for r in ("instagram", "youtube", "tiktok")}


def _descricoes(jogo, gancho, frase=None, momento=()):
    """(instagram, youtube, tiktok): cada uma com até 100 caracteres, já com as hashtags."""
    base = (frase or gancho[:1] + gancho[1:].lower()).strip()
    if jogo and texto.normalizar(jogo) not in texto.normalizar(base):
        base = f"{jogo}: {base[:1].lower() + base[1:]}"          # do jeito que se procura: "gta 6 fuga da polícia"
    return (_caber([base, "Segue pra mais cortes! 👉"], _tags_da_rede("instagram", jogo, momento)),
            _caber([base, "Se inscreve pra mais! 🔔"], _tags_da_rede("youtube", jogo, momento)),
            _caber([base, "Segue pra mais! 🎮"], _tags_da_rede("tiktok", jogo, momento)))


def do_tema(jogo, busca, usados=(), semente=0):
    """Título e descrições prontos para uma busca em alta (janela Tendências)."""
    s = SITUACOES[busca["situacao"]]
    gancho = escolher(busca["situacao"], jogo, semente, usados, [busca])
    momento = [h for h in [_tag_do_tema(busca), *s["hashtags"]] if h]
    instagram, youtube, tiktok = _descricoes(jogo, gancho, None, momento)
    return {"titulo": montar_titulo(jogo, gancho), "instagram": instagram, "youtube": youtube, "tiktok": tiktok}


def _com_llm(jogo, fala, gancho_sugerido, temas=()):
    sistema = ("Você é social media de cortes de live de jogos para Reels e Shorts, em português do Brasil. "
               "Escreve ganchos curtos em MAIÚSCULAS que dão vontade de assistir, fiéis ao que acontece no "
               "vídeo, SEM PALAVRÃO, sem mentira e sem nada que quebre as regras do Instagram e do YouTube. "
               "Responda só com JSON.")
    procuram = ", ".join(b["tema"] for b in temas[:5])
    pedido = (f"Jogo: {jogo or 'não informado'}. "
              + (f"O que as pessoas estão procurando e combina com o corte (use uma, se couber bem): {procuram}. " if procuram else "")
              + "Escreva: gancho (até 45 caracteres, MAIÚSCULAS, 1 emoji no "
              "fim, sem o nome do jogo; exemplo do estilo: " + gancho_sugerido + "); descricao (1 frase curta, até 50 "
              "caracteres, sem hashtag, dizendo o que acontece no corte, com 1 emoji); hashtags (3 ligadas ao que acontece, "
              "minúsculas, sem acento).\n"
              'Formato: {"gancho": "...", "descricao": "...", "hashtags": ["#...", "#...", "#..."]}\n\n'
              "Fala do vídeo:\n" + json.dumps(fala[:4000], ensure_ascii=False))
    r = llm.pedir_json(sistema, pedido)
    gancho = str(r.get("gancho") or "").strip()
    if not gancho:
        raise llm.LLMIndisponivel("o modelo não escreveu o gancho")
    return gancho.upper(), str(r.get("descricao") or "").strip(), list(r.get("hashtags") or [])


def jogo_do_corte(tl, projeto=None):
    """O jogo: o que foi escrito em Novo vídeo, ou o que aparece no nome do arquivo ou na fala."""
    projeto = projeto or {}
    escrito = re.sub(r"\s+", " ", str(projeto.get("jogo") or "")).strip()[:40]
    if escrito and not tem_palavrao(escrito):
        return escrito
    return achar_jogo(projeto.get("nome"), projeto.get("entrada"), tl["projeto"].get("nome"), _fala(tl))[0]


def gerar(tl, projeto=None, pesquisa=None, usados=()):
    """{titulo, instagram, youtube, tiktok, hashtags, descricao, texto, jogo, gancho, tema, origem}. Nunca falha.

    instagram, youtube e tiktok: a descrição de cada rede, com no máximo 100 caracteres (já com hashtags).
    ``pesquisa`` é a do G.R.I.O.T. (tendencias.py) e ``usados`` os títulos que já existem (``titulos_usados``).
    Sem modelo de IA e sem pesquisa, usa as regras locais.
    """
    projeto = projeto or {}
    fala = _fala(tl)
    jogo = jogo_do_corte(tl, projeto)
    semente = int(projeto.get("n_corte") or 0)
    mapa = (projeto.get("acao") or {}).get("mapa") or []
    agitado = bool(mapa) and sum(mapa) / len(mapa) >= AGITADO
    gancho, extras, temas = escolher_gancho(fala, semente, jogo, usados, pesquisa, agitado)
    locais = gancho, extras
    frase, origem = None, "regras locais"
    try:
        if not fala:
            raise llm.LLMIndisponivel("sem fala transcrita")
        g, d, h = _com_llm(jogo, fala, gancho, temas)
        gancho, extras, origem = g, list(extras) + h, llm.descricao()
        frase = d.splitlines()[0].strip() if d else None
    except llm.LLMIndisponivel:
        pass
    if tem_palavrao(gancho) or tem_palavrao(frase) or any(tem_palavrao(h) for h in extras):
        gancho, extras = locais                                     # o do modelo tinha palavrão
        frase, origem = None, "regras locais (o modelo usou palavrão)"
    elif chave_do_titulo(montar_titulo(jogo, gancho)) in usados:
        gancho, extras = locais
        frase, origem = None, "regras locais (o modelo repetiu um título)"
    titulo = montar_titulo(jogo, gancho)
    momento = [h for h in extras if str(h).startswith("#") and not tem_palavrao(h)]
    instagram, youtube, tiktok = _descricoes(jogo, gancho, frase, momento)
    hashtags = [h for h in _hashtags(jogo, extras) if not tem_palavrao(h)]
    tema = next((b["tema"] for b in temas if texto.normalizar(b["tema"]) in texto.normalizar(titulo)), None)
    return {"titulo": titulo, "instagram": instagram, "youtube": youtube, "tiktok": tiktok, "hashtags": hashtags,
            "descricao": instagram, "texto": f"{titulo}\n\n{instagram}", "jogo": jogo, "gancho": gancho, "tema": tema,
            "origem": origem}


def salvar(post, video, creditos=None):
    """Grava o .txt (mesmo nome do vídeo): título e as descrições do Instagram, do YouTube e do TikTok."""
    arq = video if video.suffix == ".txt" else video.with_suffix(".txt")
    extra = ("\n\nCRÉDITOS DA TRILHA E DOS SONS (licenças abertas)\n" + "\n".join(creditos)) if creditos else ""
    arq.write_text(f"TÍTULO\n{post['titulo']}\n\n"
                   f"DESCRIÇÃO INSTAGRAM (até 100 caracteres)\n{post.get('instagram', '')}\n\n"
                   f"DESCRIÇÃO YOUTUBE (até 100 caracteres)\n{post.get('youtube', '')}\n\n"
                   f"DESCRIÇÃO TIKTOK (até 100 caracteres)\n{post.get('tiktok', '')}{extra}\n", encoding="utf-8")
    return arq
