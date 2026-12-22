"""Estilos visuais usados pela prévia na página e pelo render no FFmpeg.

A página lê estes valores por /api/estado e desenha as legendas com as mesmas
fontes e cores que o graficos.py grava no vídeo final, para a prévia mostrar
exatamente o que o render entrega.
"""

LEGENDAS = {
    "bloco": {
        "nome": "Bloco", "fonte": "Montserrat-Black.ttf", "tamanho": 82, "cor": "#ffffff",
        "contorno": "#0b0d18", "contorno_px": 9, "destaque": "#ff3d8b", "destaque_texto": "#ffffff",
        "modo": "caixa",
    },
    "impacto": {
        "nome": "Impacto", "fonte": "Montserrat-Black.ttf", "tamanho": 88, "cor": "#ffffff",
        "contorno": "#000000", "contorno_px": 11, "destaque": "#ffd23f", "destaque_texto": "#ffd23f",
        "modo": "cor",
    },
    "neon": {
        "nome": "Neon", "fonte": "Montserrat-Black.ttf", "tamanho": 80, "cor": "#ffffff",
        "contorno": "#2a0b4d", "contorno_px": 6, "destaque": "#22d3ee", "destaque_texto": "#22d3ee",
        "modo": "brilho", "brilho": "#a855f7",
    },
    "limpo": {
        "nome": "Limpo", "fonte": "Inter-Bold.otf", "tamanho": 74, "cor": "#ffffff",
        "contorno": "#000000", "contorno_px": 0, "destaque": "#3ddc97", "destaque_texto": "#ffffff",
        "modo": "sublinhado", "sombra": True,
    },
}

# Cores: filtro CSS para a prévia, filtro FFmpeg para o render.
CORES = {
    "natural": {"nome": "Natural", "css": "none", "ffmpeg": ""},
    "quente": {"nome": "Quente", "css": "sepia(.18) saturate(1.15) contrast(1.03)",
               "ffmpeg": "colorbalance=rs=.07:gs=.02:bs=-.07,eq=saturation=1.12:contrast=1.03"},
    "frio": {"nome": "Frio", "css": "saturate(1.05) hue-rotate(-8deg) contrast(1.04)",
             "ffmpeg": "colorbalance=rs=-.05:bs=.07,eq=saturation=1.04:contrast=1.04"},
    "vibrante": {"nome": "Vibrante", "css": "saturate(1.4) contrast(1.08)",
                 "ffmpeg": "eq=saturation=1.38:contrast=1.07"},
    "pb": {"nome": "P&B", "css": "grayscale(1) contrast(1.12)", "ffmpeg": "hue=s=0,eq=contrast=1.12"},
}

# Onde cada coisa fica no quadro 1080x1920 (frações da altura/largura).
LAYOUT = {
    "legenda_y": 0.80,           # centro do bloco de legenda: no rodapé, logo acima da área dos botões do Reels/Shorts
    "legenda_largura": 0.84,
    "selo_y": 0.255,
    "titulo_y": 0.085,
    "pip": {"x": 0.585, "y": 0.045, "w": 0.375, "h": 0.25, "raio": 34},
    "barra": {"y": 0.988, "h": 0.012},
}

FX_TIPOS = {
    "titulo": {"nome": "Título de abertura"},
    "gancho": {"nome": "Gancho na tela"},
    "selo": {"nome": "Selo / etiqueta"},
    "carimbo": {"nome": "Carimbo"},
    "zoom": {"nome": "Zoom (punch-in)"},
    "flash": {"nome": "Flash de transição"},
}


def para_web():
    return {"legendas": LEGENDAS, "cores": CORES, "layout": LAYOUT, "fx": FX_TIPOS}
