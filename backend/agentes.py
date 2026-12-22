"""Os agentes de IA do sistema (nomes de IAs da Marvel, regra do dono).

Cada um cuida de uma etapa do pipeline e de uma faixa da linha do tempo; na
página, cada um é uma esfera brilhante com o nome e a tarefa atual embaixo,
voando pelo sistema enquanto trabalha. O J.A.R.V.I.S. orquestra e é a esfera azul grande.
"""

AGENTES = {
    "jarvis": {"nome": "J.A.R.V.I.S.", "papel": "Orquestrador", "cor": "#22d3ee"},
    "friday": {"nome": "F.R.I.D.A.Y.", "papel": "Áudio e transcrição", "cor": "#ff5fa2"},
    "karen": {"nome": "K.A.R.E.N.", "papel": "Roteiro e cortes", "cor": "#9b7bff"},
    "edith": {"nome": "E.D.I.T.H.", "papel": "Cenas de apoio", "cor": "#3ddc97"},
    "veronica": {"nome": "VERONICA", "papel": "Trilha e mixagem", "cor": "#ff9f43"},
    "jocasta": {"nome": "JOCASTA", "papel": "Legendas", "cor": "#ffd23f"},
    "vision": {"nome": "VISION", "papel": "Montagem e efeitos", "cor": "#4ea8ff"},
    "herbie": {"nome": "H.E.R.B.I.E.", "papel": "Renderização", "cor": "#ff5d5d"},
    "griot": {"nome": "G.R.I.O.T.", "papel": "Pesquisa o que está em alta", "cor": "#ff7a45"},
    "aida": {"nome": "A.I.D.A.", "papel": "Garimpa os cortes do vídeo longo", "cor": "#b8ff3d"},
}

# Ordem do pipeline. "modulo" é o arquivo cujo código o sistema mostra enquanto ele roda.
ETAPAS = [
    {"id": "audio", "titulo": "Análise de áudio e transcrição", "agente": "friday", "modulo": "s1_audio"},
    {"id": "roteiro", "titulo": "Roteiro e segmentos por assunto", "agente": "karen", "modulo": "s2_roteiro"},
    {"id": "cenas", "titulo": "Seleção de cenas de apoio", "agente": "edith", "modulo": "s3_cenas"},
    {"id": "trilha", "titulo": "Voz, trilha e ajustes", "agente": "veronica", "modulo": "s4_trilha"},
    {"id": "legendas", "titulo": "Legendas sincronizadas", "agente": "jocasta", "modulo": "s5_legendas"},
    {"id": "montagem", "titulo": "Montagem e efeitos", "agente": "vision", "modulo": "s6_montagem"},
    {"id": "render", "titulo": "Renderização final", "agente": "herbie", "modulo": "s7_render"},
]
ETAPA_IDS = [e["id"] for e in ETAPAS]
POR_ID = {e["id"]: e for e in ETAPAS}
