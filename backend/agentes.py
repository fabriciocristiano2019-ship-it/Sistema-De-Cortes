"""The AI agents of the studio (Marvel AI names, the owner's rule).

Each one owns a pipeline step and a timeline track; on the web page each is
a glowing sphere with its name and current task underneath, flying around
the studio while it works. J.A.R.V.I.S. orchestrates and is the big cyan one.
"""

AGENTES = {
    "jarvis": {"nome": "J.A.R.V.I.S.", "papel": "Orquestrador", "cor": "#22d3ee"},
    "friday": {"nome": "F.R.I.D.A.Y.", "papel": "Áudio e transcrição", "cor": "#ff5fa2"},
    "karen": {"nome": "K.A.R.E.N.", "papel": "Roteiro e cortes", "cor": "#9b7bff"},
    "edith": {"nome": "E.D.I.T.H.", "papel": "Cenas e B-roll", "cor": "#3ddc97"},
    "veronica": {"nome": "VERONICA", "papel": "Trilha e mixagem", "cor": "#ff9f43"},
    "jocasta": {"nome": "JOCASTA", "papel": "Legendas", "cor": "#ffd23f"},
    "vision": {"nome": "VISION", "papel": "Montagem e efeitos", "cor": "#4ea8ff"},
    "herbie": {"nome": "H.E.R.B.I.E.", "papel": "Renderização", "cor": "#ff5d5d"},
    "aida": {"nome": "A.I.D.A.", "papel": "Garimpa os cortes do vídeo longo", "cor": "#b8ff3d"},
}

# Pipeline order. "modulo" is the file whose code the studio shows while it runs.
ETAPAS = [
    {"id": "audio", "titulo": "Análise de áudio e transcrição", "agente": "friday", "modulo": "s1_audio"},
    {"id": "roteiro", "titulo": "Roteiro e segmentos por assunto", "agente": "karen", "modulo": "s2_roteiro"},
    {"id": "cenas", "titulo": "Seleção de cenas e B-roll", "agente": "edith", "modulo": "s3_cenas"},
    {"id": "trilha", "titulo": "Voz, trilha e ajustes", "agente": "veronica", "modulo": "s4_trilha"},
    {"id": "legendas", "titulo": "Legendas sincronizadas", "agente": "jocasta", "modulo": "s5_legendas"},
    {"id": "montagem", "titulo": "Montagem e efeitos", "agente": "vision", "modulo": "s6_montagem"},
    {"id": "render", "titulo": "Renderização final", "agente": "herbie", "modulo": "s7_render"},
]
ETAPA_IDS = [e["id"] for e in ETAPAS]
POR_ID = {e["id"]: e for e in ETAPAS}
