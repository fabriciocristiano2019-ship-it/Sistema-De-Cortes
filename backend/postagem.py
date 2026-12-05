"""Texto para postar: título, descrição e hashtags de cada vídeo pronto.

Quando o render termina, o sistema escreve o texto pronto para colar no Instagram (Reels) e
no YouTube (Shorts), no formato que chama atenção em corte de live:

    GTA 6 GAMEPLAY: NÃO ACREDITEI NO QUE ACONTECEU 😱

* **O nome do jogo sempre vai no título e nas hashtags.** Vem do campo "Nome do jogo" da
  janela Novo vídeo; vazio, o sistema procura no nome do arquivo e na fala.
* **O gancho é escolhido pelo que acontece no corte** (susto, morte, vitória, fuga, risada,
  dinheiro, pergunta...). Cortes do mesmo vídeo ganham ganchos diferentes.
* Com um modelo de linguagem no .env, ele escreve o gancho e a descrição; o formato
  (jogo + GAMEPLAY + gancho) e as hashtags do jogo são garantidos do mesmo jeito.

O texto fica num .txt ao lado do vídeo, em output/, e aparece na tela com botão de copiar.
"""
import hashlib
import json
import re

from . import llm, texto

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

# Ganchos por situação: (palavras que indicam a situação, ganchos possíveis, hashtags do momento)
GANCHOS = [
    ({"tiro", "tiros", "atira", "atirou", "atirei", "bala", "arma", "fuzil", "sniper", "headshot", "bomba", "granada",
      "explodiu", "explosao", "tiroteio", "rajada"},
     ["TIROTEIO INSANO 💥", "CHUVA DE BALA 💥", "QUE TIROTEIO FOI ESSE? 🤯"], ["#tiroteio", "#acao"]),
    ({"policia", "policial", "viatura", "fugir", "fuga", "perseguicao", "procurado", "estrela", "estrelas"},
     ["FUGA INSANA DA POLÍCIA 🚓", "A POLÍCIA NÃO ESPERAVA ISSO 🚨", "FUGI DE 5 ESTRELAS? 🚓"], ["#fuga", "#policia"]),
    ({"morri", "morreu", "morrer", "morto", "perdi", "perdemos", "matou", "mataram", "eliminado", "acabou"},
     ["ESSE FINAL FOI CRUEL 💀", "NÃO ACREDITO QUE ISSO ACONTECEU 💀", "DEU TUDO ERRADO NO FINAL 😭"], ["#fail", "#rage"]),
    ({"ganhei", "ganhamos", "vitoria", "venci", "vencemos", "consegui", "conseguimos", "matei", "booyah", "clutch"},
     ["JOGADA INSANA 🔥", "ESSA JOGADA FOI DE OUTRO NÍVEL 🔥", "NINGUÉM ACREDITOU NESSA JOGADA 🤯"], ["#clutch", "#jogadainsana"]),
    ({"kkk", "kkkk", "kkkkk", "haha", "hahaha", "rindo", "rir", "engracado", "zoeira"},
     ["NÃO AGUENTEI DE RIR 😂", "O MAIS ENGRAÇADO DA LIVE 😂", "ISSO FOI MUITO ENGRAÇADO 🤣"], ["#humor", "#engracado"]),
    ({"dinheiro", "grana", "milhao", "milhoes", "rico", "mil", "assalto", "banco", "roubar", "roubo"},
     ["O MAIOR ASSALTO DA LIVE 💰", "FIQUEI RICO NO JOGO? 💰", "ESSE ASSALTO DEU CERTO? 💸"], ["#assalto", "#dinheiro"]),
    ({"carro", "moto", "aviao", "helicoptero", "corrida", "acelera", "batida", "bateu"},
     ["ESSA CORRIDA FOI INSANA 🏎️", "OLHA O QUE ACONTECEU COM O CARRO 😱", "MANOBRA IMPOSSÍVEL 🏎️"], ["#corrida", "#carros"]),
    ({"caramba", "nossa", "meu", "absurdo", "inacreditavel", "acredito", "surreal", "insano", "olha", "mano"},
     ["NÃO ACREDITEI NO QUE ACONTECEU 😱", "ISSO NINGUÉM ESPERAVA 😳", "OLHA O QUE ACONTECEU 👀"], ["#insano", "#momentosepicos"]),
]
GANCHOS_PERGUNTA = ["VOCÊ FARIA ISSO? 🤔", "O QUE VOCÊ FARIA AQUI? 🤔"]
GANCHOS_PADRAO = ["MOMENTO MAIS INSANO DA LIVE 🔥", "ASSISTE ATÉ O FINAL 😱", "ISSO NINGUÉM ESPERAVA 😳",
                  "OLHA O QUE ACONTECEU 👀", "O MELHOR MOMENTO DA LIVE 🔥"]
HASHTAGS_GERAIS = ["#gameplay", "#gamer", "#games", "#cortes", "#shorts", "#reels"]

# Regra do dono: nada de palavrão no título, na descrição nem nas hashtags (regras do Instagram
# e do YouTube). Comparado sem acento e em minúsculas; pega também palavras que começam assim.
PALAVROES = ("porra", "caralh", "carai", "krl", "merda", "bosta", "foda", "fode", "fodi", "fudeu", "fuder", "foder",
             "puta", "puto", "putaria", "cu", "cuzao", "buceta", "boceta", "pica", "piroca", "rola", "cacete",
             "viado", "arrombad", "desgraca", "otario", "babaca", "vagabund", "piranha", "corno", "fdp", "pqp",
             "vsf", "tnc", "vtnc", "cacet", "bct", "prr", "mlk do caralho", "fuck", "shit", "bitch")
_CURTOS = {"cu", "krl", "fdp", "pqp", "vsf", "tnc", "vtnc", "bct", "prr", "rola", "pica", "puto", "puta"}


def tem_palavrao(t):
    """True se o texto tem palavrão (palavra inteira para os curtos, começo de palavra para os outros)."""
    for w in re.findall(r"[a-z0-9]+", texto.normalizar(str(t or ""))):
        for ruim in PALAVROES:
            if (w == ruim) if ruim in _CURTOS else w.startswith(ruim):
                return True
    return False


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
    return tag or re.sub(r"[^a-z0-9]", "", texto.normalizar(jogo))


def escolher_gancho(fala, semente=0):
    """(gancho, hashtags do momento) que combinam com o corte; cortes diferentes pegam ganchos diferentes."""
    palavras = {re.sub(r"[^a-z0-9]", "", texto.normalizar(p)) for p in fala.split()}
    if any(p.startswith("kkk") for p in palavras):
        palavras.add("kkk")
    melhor, tags, pontos = None, ["#melhoresmomentos"], 0
    for chaves, opcoes, hashtags in GANCHOS:
        n = len(palavras & chaves)
        if n > pontos:
            melhor, tags, pontos = opcoes, hashtags, n
    if melhor is None:
        melhor = GANCHOS_PERGUNTA if "?" in fala else GANCHOS_PADRAO
    base = int(hashlib.md5(fala.encode("utf-8")).hexdigest(), 16) if fala else 0
    return melhor[(base + semente) % len(melhor)], tags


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


def _caber(partes, tags, limite=DESCRICAO_MAX):
    """Junta as frases e vai pondo hashtags enquanto couber no limite.

    Se a chamada ("Segue pra mais…") não deixar espaço para pelo menos 4 hashtags, ela sai.
    """
    tags = [h for h in tags if h]
    com = _caber_simples(list(partes), tags, limite)
    if len(partes) > 1 and com.count("#") < min(MIN_HASHTAGS, len(tags)):
        return _caber_simples([partes[0]], tags, limite)
    return com


def _caber_simples(partes, tags, limite):
    partes = [x for x in partes if x]
    while partes and len(" ".join(partes)) > limite:
        if len(partes) > 1:
            partes.pop()                         # a chamada sai antes da frase principal
        else:
            partes[0] = _curto(partes[0], limite - 1)
    texto = " ".join(partes)
    for h in tags:
        if h and h not in texto and len(texto) + 1 + len(h) <= limite:
            texto += " " + h
    return texto[:limite]


def _descricoes(jogo, gancho, frase=None, momento=()):
    """(instagram, youtube, tiktok): cada uma com até 100 caracteres, já com as hashtags."""
    base = (frase or gancho[:1] + gancho[1:].lower()).strip()
    tag = f"#{_tag_do_jogo(jogo)}" if jogo else None
    do_jogo = [tag, f"{tag}gameplay" if tag else None]
    m = [h for h in momento if h][:1]                       # uma hashtag do momento (#fuga, #clutch…)
    instagram = _caber([base, "Segue pra mais cortes! 👉"], do_jogo + ["#reels", "#gameplay"] + m + ["#gamer"])
    youtube = _caber([base, "Se inscreve pra mais! 🔔"], ["#shorts"] + do_jogo + ["#gameplay"] + m + ["#gamer"])
    tiktok = _caber([base, "Segue pra mais! 🎮"], do_jogo + ["#fyp", "#foryou", "#viral", "#gaming"] + m)
    return instagram, youtube, tiktok


def _com_llm(jogo, fala, gancho_sugerido):
    sistema = ("Você é social media de cortes de live de jogos para Reels e Shorts, em português do Brasil. "
               "Escreve ganchos curtos em MAIÚSCULAS que dão vontade de assistir, fiéis ao que acontece no "
               "vídeo, SEM PALAVRÃO, sem mentira e sem nada que quebre as regras do Instagram e do YouTube. "
               "Responda só com JSON.")
    pedido = (f"Jogo: {jogo or 'não informado'}. Escreva: gancho (até 45 caracteres, MAIÚSCULAS, 1 emoji no "
              f"fim, sem o nome do jogo; exemplo do estilo: {gancho_sugerido}); descricao (1 frase curta, até 50 "
              "caracteres, sem hashtag, dizendo o que acontece no corte, com 1 emoji); hashtags (3 ligadas ao que acontece, "
              "minúsculas, sem acento).\n"
              'Formato: {"gancho": "...", "descricao": "...", "hashtags": ["#...", "#...", "#..."]}\n\n'
              "Fala do vídeo:\n" + json.dumps(fala[:4000], ensure_ascii=False))
    r = llm.pedir_json(sistema, pedido)
    gancho = str(r.get("gancho") or "").strip()
    if not gancho:
        raise llm.LLMIndisponivel("o modelo não escreveu o gancho")
    return gancho.upper(), str(r.get("descricao") or "").strip(), list(r.get("hashtags") or [])


def gerar(tl, projeto=None):
    """{titulo, instagram, youtube, hashtags, descricao, texto, jogo, origem}. Nunca falha.

    instagram e youtube: as descrições de cada rede, com no máximo 100 caracteres cada (já com
    hashtags). Sem modelo de IA, usa as regras locais.
    """
    projeto = projeto or {}
    fala = _fala(tl)
    jogo = str(projeto.get("jogo") or "").strip()[:40] or None
    if not jogo:
        jogo, _ = achar_jogo(projeto.get("nome"), projeto.get("entrada"), tl["projeto"].get("nome"), fala)
    semente = int(projeto.get("n_corte") or 0)
    gancho, extras = escolher_gancho(fala, semente)
    frase, origem = None, "regras locais"
    try:
        if not fala:
            raise llm.LLMIndisponivel("sem fala transcrita")
        g, d, h = _com_llm(jogo, fala, gancho)
        gancho, extras, origem = g, list(extras) + h, llm.descricao()
        frase = d.splitlines()[0].strip() if d else None
    except llm.LLMIndisponivel:
        pass
    if tem_palavrao(gancho) or tem_palavrao(frase) or any(tem_palavrao(h) for h in extras):
        gancho, extras = escolher_gancho("", semente)               # o do modelo tinha palavrão
        frase, origem = None, "regras locais (o modelo usou palavrão)"
    titulo = montar_titulo(jogo, gancho)
    momento = [h for h in extras if str(h).startswith("#") and not tem_palavrao(h)]
    instagram, youtube, tiktok = _descricoes(jogo, gancho, frase, momento)
    hashtags = [h for h in _hashtags(jogo, extras) if not tem_palavrao(h)]
    return {"titulo": titulo, "instagram": instagram, "youtube": youtube, "tiktok": tiktok, "hashtags": hashtags,
            "descricao": instagram, "texto": f"{titulo}\n\n{instagram}", "jogo": jogo, "origem": origem}


def salvar(post, video, creditos=None):
    """Grava o .txt (mesmo nome do vídeo): título e as descrições do Instagram, do YouTube e do TikTok."""
    arq = video if video.suffix == ".txt" else video.with_suffix(".txt")
    extra = ("\n\nCRÉDITOS DA TRILHA E DOS SONS (licenças abertas)\n" + "\n".join(creditos)) if creditos else ""
    arq.write_text(f"TÍTULO\n{post['titulo']}\n\n"
                   f"DESCRIÇÃO INSTAGRAM (até 100 caracteres)\n{post.get('instagram', '')}\n\n"
                   f"DESCRIÇÃO YOUTUBE (até 100 caracteres)\n{post.get('youtube', '')}\n\n"
                   f"DESCRIÇÃO TIKTOK (até 100 caracteres)\n{post.get('tiktok', '')}{extra}\n", encoding="utf-8")
    return arq
