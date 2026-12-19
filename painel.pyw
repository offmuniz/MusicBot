import ctypes
import os
import re
import socket
import subprocess
import sys
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageFilter, ImageTk

# 1. Trava o diretório na pasta exata onde o painel.pyw e o run.py estão
PASTA_ATUAL = os.path.dirname(os.path.abspath(__file__))
os.chdir(PASTA_ATUAL)

processo_bot = None
job_bot = None  # agrupa o bot e os filhos dele (ffmpeg, reinício pelo Discord)
quedas = []  # horários das quedas recentes, para não religar sem parar
religar_agendado = None

PASTA_LOGS = os.path.join(PASTA_ATUAL, "logs")
ARQUIVO_LOG = os.path.join(PASTA_LOGS, "painel.log")
ATALHO_INICIO = os.path.join(
    os.environ.get("APPDATA", ""),
    r"Microsoft\Windows\Start Menu\Programs\Startup",
    "Charlotte Music.bat",
)
MAX_QUEDAS = 3  # em 10 minutos

# --- PALETA DE CORES (Inspirada no memorial da Charlotte: Lo-Fi Céu & Estrelas) ---
COR_FUNDO = "#1C1530"
COR_CARD = "#2B2147"
COR_BORDA = "#43356B"
COR_TEXTO = "#F6F1FF"
COR_SUBTEXTO = "#A99BC8"
COR_DOURADO = "#F5C85C"
COR_ROSA = "#FF8DB3"
COR_ONLINE = "#3BE38F"
IMAGEM = os.path.join(PASTA_ATUAL, "assets", "charlotte.png")

# estado: (cor, texto principal, dica abaixo do botão)
ESTADOS = {
    "offline": (COR_ROSA, "Dormindo", "Clique para acordar a Charlotte"),
    "ligando": (COR_DOURADO, "Acordando...", "Clique para cancelar"),
    "online": (COR_ONLINE, "Online", "Clique para desconectar"),
}
estado_atual = None


class _Contagem(ctypes.Structure):
    _fields_ = [
        ("tempos", ctypes.c_int64 * 4),
        ("faltas", wintypes.DWORD),
        ("total", wintypes.DWORD),
        ("ativos", wintypes.DWORD),
        ("encerrados", wintypes.DWORD),
    ]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateJobObjectW.restype = wintypes.HANDLE
kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryInformationJobObject.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
]


def bot_rodando():
    if processo_bot is None:
        return False
    if processo_bot.poll() is None:
        return True
    info = _Contagem()
    ok = kernel32.QueryInformationJobObject(
        job_bot, 1, ctypes.byref(info), ctypes.sizeof(info), None
    )
    return bool(ok) and info.ativos > 0


def ler_log():
    try:
        with open(ARQUIVO_LOG, encoding="utf-8", errors="replace") as arquivo:
            return re.sub(r"\x1b\[[0-9;]*m", "", arquivo.read())
    except OSError:
        return ""


def mostrar(estado, status):
    global estado_atual
    cor, titulo, dica = ESTADOS[estado]
    if estado != estado_atual:
        estado_atual = estado
        tela.itemconfig(item_botao, image=botoes[estado])
        tela.itemconfig(item_ponto, fill=cor)
        tela.itemconfig(item_estado, text=titulo, fill=cor)
        tela.itemconfig(item_dica, text=dica)
    tela.itemconfig(item_status, text=status)


def mostrar_offline(status="Desconectada da chamada"):
    mostrar("offline", status)


def ligar():
    global processo_bot, job_bot, religar_agendado
    religar_agendado = None

    caminho_run = os.path.join(PASTA_ATUAL, "run.py")
    if not os.path.exists(caminho_run):
        messagebox.showerror("Erro", f"Arquivo run.py não encontrado em:\n{PASTA_ATUAL}")
        return

    try:
        # O TRUQUE: Evita o crash de cores do terminal sem abrir tela preta
        python_normal = sys.executable.replace("pythonw.exe", "python.exe")
        os.makedirs(PASTA_LOGS, exist_ok=True)
        with open(ARQUIVO_LOG, "w", encoding="utf-8") as saida:
            processo_bot = subprocess.Popen(
                [python_normal, caminho_run],
                cwd=PASTA_ATUAL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.DEVNULL,
                stdout=saida,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
            )
        job_bot = kernel32.CreateJobObjectW(None, None)
        kernel32.AssignProcessToJobObject(job_bot, int(processo_bot._handle))
    except Exception as e:
        messagebox.showerror("Erro ao Iniciar", f"Ocorreu um erro técnico:\n{e}")
        return

    mostrar("ligando", "Conectando ao Discord...")


def encerrar_processos():
    global processo_bot, job_bot
    if processo_bot is not None:
        kernel32.TerminateJobObject(job_bot, 1)
        processo_bot.kill()
        kernel32.CloseHandle(job_bot)
    processo_bot = None
    job_bot = None


def cancelar_religar():
    global religar_agendado
    if religar_agendado is not None:
        janela.after_cancel(religar_agendado)
        religar_agendado = None


def alternar_bot():
    if processo_bot is None and religar_agendado is None:
        quedas.clear()
        ligar()
    else:
        cancelar_religar()
        encerrar_processos()
        mostrar_offline()


def tratar_parada():
    """O bot parou sem o botão ter sido clicado."""
    global religar_agendado
    codigo = processo_bot.poll()
    encerrar_processos()

    if codigo == 0:
        mostrar_offline("O bot encerrou. Veja o log.")
        return

    agora = time.time()
    quedas[:] = [t for t in quedas if agora - t < 600] + [agora]
    if len(quedas) > MAX_QUEDAS:
        mostrar_offline("Caiu várias vezes. Veja o log.")
        return

    religar_agendado = janela.after(10000, ligar)
    mostrar("ligando", "O bot caiu. Religando em 10 segundos...")


def vigiar():
    """A cada 2 segundos confere o que o bot está fazendo de verdade."""
    if processo_bot is not None:
        if not bot_rodando():
            tratar_parada()
        else:
            if "MusicBot:  " in ler_log():
                mostrar("online", "Conectada ao Discord e pronta para tocar")
    janela.after(2000, vigiar)


def abrir_log():
    if os.path.exists(ARQUIVO_LOG):
        subprocess.Popen(["notepad.exe", ARQUIVO_LOG])
    else:
        messagebox.showinfo("Log", "Ainda não há log. Ligue o bot primeiro.")


def mudar_inicio():
    try:
        if abrir_com_windows.get():
            with open(ATALHO_INICIO, "w", encoding="utf-8") as atalho:
                atalho.write(
                    "@echo off\nchcp 65001 >nul\n"
                    f'start "" "{sys.executable}" "{os.path.abspath(__file__)}" --ligar\n'
                )
        elif os.path.exists(ATALHO_INICIO):
            os.remove(ATALHO_INICIO)
    except OSError as e:
        abrir_com_windows.set(os.path.exists(ATALHO_INICIO))
        messagebox.showerror("Erro", f"Não foi possível alterar o início automático:\n{e}")


def ao_fechar():
    cancelar_religar()
    encerrar_processos()
    janela.destroy()


# Impede abrir dois painéis (e dois bots) ao mesmo tempo
trava = socket.socket()
try:
    trava.bind(("127.0.0.1", 47653))
except OSError:
    aviso_janela = tk.Tk()
    aviso_janela.withdraw()
    messagebox.showinfo("Charlotte Music", "O painel já está aberto.")
    sys.exit()


# --- DESENHANDO A INTERFACE ---
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # textos nítidos
except (AttributeError, OSError):
    pass

LARGURA, ALTURA, BANNER = 420, 640, 234
SUAVE = 4  # desenha maior e reduz, para as bordas ficarem lisas

janela = tk.Tk()
janela.title("Charlotte Music")
janela.resizable(False, False)
janela.configure(bg=COR_FUNDO)
escala = min(
    janela.winfo_fpixels("1i") / 96, (janela.winfo_screenheight() - 100) / ALTURA
)


def px(v):
    return round(v * escala)


def fonte(tamanho, peso="normal"):
    return ("Segoe UI", -px(tamanho), peso)


def desenhar(largura, altura, pintar):
    img = Image.new("RGBA", (px(largura) * SUAVE, px(altura) * SUAVE), (0, 0, 0, 0))
    pintar(ImageDraw.Draw(img), escala * SUAVE, img)
    return ImageTk.PhotoImage(img.resize((px(largura), px(altura)), Image.LANCZOS))


def retangulo(largura, altura, raio, cor, borda):
    def pintar(d, k, img):
        d.rounded_rectangle(
            (0, 0, img.width - 1, img.height - 1),
            raio * k,
            fill=cor,
            outline=borda,
            width=round(1.5 * k),
        )

    return desenhar(largura, altura, pintar)


def botao_redondo(cor):
    def pintar(d, k, img):
        c = img.width / 2

        def circulo(draw, r, **opcoes):
            draw.ellipse((c - r * k, c - r * k, c + r * k, c + r * k), **opcoes)

        brilho = Image.new("RGBA", img.size, (0, 0, 0, 0))
        circulo(ImageDraw.Draw(brilho), 58, fill=cor + "80")
        img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(14 * k)))
        d = ImageDraw.Draw(img)
        circulo(d, 56, fill=COR_CARD, outline=cor, width=round(4 * k))
        circulo(d, 44, fill=cor)
        # símbolo de ligar/desligar
        r, traco = 17 * k, round(5 * k)
        d.arc((c - r, c - r, c + r, c + r), -55, 235, fill=COR_FUNDO, width=traco)
        d.rounded_rectangle(
            (c - traco / 2, c - r - 4 * k, c + traco / 2, c - 2 * k),
            traco / 2,
            fill=COR_FUNDO,
        )

    return desenhar(170, 170, pintar)


def banner():
    """Arte da Charlotte no topo; sem o arquivo, um céu com lua e estrelas."""
    w, h = px(LARGURA), px(BANNER)
    if os.path.exists(IMAGEM):
        arte = Image.open(IMAGEM).convert("RGBA")
        fator = max(w / arte.width, h / arte.height)
        arte = arte.resize(
            (round(arte.width * fator), round(arte.height * fator)), Image.LANCZOS
        )
        x = (arte.width - w) // 2
        arte = arte.crop((x, 0, x + w, h))
    else:
        arte = Image.new("RGBA", (w, h), "#3A2C63")
        d = ImageDraw.Draw(arte)
        for i in range(60):
            x, y = (i * 97) % w, (i * 53) % h
            d.ellipse((x, y, x + px(2), y + px(2)), fill=COR_TEXTO)
        d.ellipse((px(180), px(60), px(250), px(130)), fill=COR_DOURADO)
        d.ellipse((px(200), px(50), px(270), px(120)), fill="#3A2C63")
    # esmaece a parte de baixo até a cor do fundo
    inicio = int(h * 0.68)
    mascara = Image.new("L", (1, h), 0)
    for y in range(inicio, h):
        mascara.putpixel((0, y), round(255 * (y - inicio) / (h - 1 - inicio)))
    arte.paste(Image.new("RGBA", (w, h), COR_FUNDO), (0, 0), mascara.resize((w, h)))
    return ImageTk.PhotoImage(arte)


tela = tk.Canvas(
    janela, width=px(LARGURA), height=px(ALTURA), bg=COR_FUNDO, highlightthickness=0
)
tela.pack()


def imagem(x, y, img, **opcoes):
    return tela.create_image(px(x), px(y), image=img, **opcoes)


def texto(x, y, conteudo, tamanho, cor, peso="normal", **opcoes):
    return tela.create_text(
        px(x), px(y), text=conteudo, fill=cor, font=fonte(tamanho, peso), **opcoes
    )


img_banner = banner()
imagem(0, 0, img_banner, anchor="nw")
texto(210, 252, "Charlotte Music", 26, COR_TEXTO, "bold")
texto(210, 278, "sempre presente nas melhores calls", 13, COR_SUBTEXTO, "italic")

# Cartão de status
img_status = retangulo(372, 62, 18, COR_CARD, COR_BORDA)
imagem(210, 328, img_status)
item_ponto = tela.create_oval(px(44), px(311), px(54), px(321), width=0)
item_estado = texto(64, 316, "", 16, COR_TEXTO, "bold", anchor="w")
item_status = texto(44, 341, "", 12, COR_SUBTEXTO, anchor="w")
barras = [
    tela.create_rectangle(0, 0, 0, 0, fill=COR_ONLINE, width=0, state="hidden")
    for _ in range(5)
]

# Botão principal
botoes = {nome: botao_redondo(dados[0]) for nome, dados in ESTADOS.items()}
item_botao = imagem(210, 448, botoes["offline"], tags="botao")
item_dica = texto(210, 530, "", 13, COR_SUBTEXTO)

# Cartão de opções
img_opcoes = retangulo(372, 58, 18, COR_CARD, COR_BORDA)
imagem(210, 586, img_opcoes)
texto(44, 586, "Ligar com o Windows", 13, COR_TEXTO, anchor="w")


def chave(ligada):
    def pintar(d, k, img):
        d.rounded_rectangle(
            (0, 0, img.width - 1, img.height - 1),
            img.height / 2,
            fill=COR_ONLINE if ligada else COR_BORDA,
        )
        x = 24 * k if ligada else 2 * k
        d.ellipse((x, 2 * k, x + 20 * k, 22 * k), fill=COR_TEXTO)

    return desenhar(46, 24, pintar)


chaves = {True: chave(True), False: chave(False)}
abrir_com_windows = tk.BooleanVar(value=os.path.exists(ATALHO_INICIO))
item_chave = imagem(216, 586, chaves[abrir_com_windows.get()], tags="chave")


def alternar_chave(_evento=None):
    abrir_com_windows.set(not abrir_com_windows.get())
    mudar_inicio()
    tela.itemconfig(item_chave, image=chaves[abrir_com_windows.get()])


img_log = retangulo(96, 34, 17, COR_BORDA, COR_BORDA)
imagem(336, 586, img_log, tags="log")
texto(336, 586, "Ver log", 13, COR_TEXTO, "bold", tags="log")

for etiqueta, acao in (
    ("botao", lambda _e: alternar_bot()),
    ("chave", alternar_chave),
    ("log", lambda _e: abrir_log()),
):
    tela.tag_bind(etiqueta, "<Button-1>", acao)
    tela.tag_bind(etiqueta, "<Enter>", lambda _e: tela.config(cursor="hand2"))
    tela.tag_bind(etiqueta, "<Leave>", lambda _e: tela.config(cursor=""))


def animar(passo=0):
    """Barrinhas de equalizador enquanto ela está online."""
    for i, barra in enumerate(barras):
        altura = 8 + abs(((passo + i * 3) % 12) - 6) * 3.5
        x = 340 + i * 9
        tela.coords(barra, px(x), px(328 - altura / 2), px(x + 5), px(328 + altura / 2))
        tela.itemconfig(barra, state="normal" if estado_atual == "online" else "hidden")
    janela.after(110, animar, passo + 1)


mostrar_offline()
animar()

# Configura o fechamento seguro
janela.protocol("WM_DELETE_WINDOW", ao_fechar)
if "--ligar" in sys.argv:
    janela.iconify()
    janela.after(500, alternar_bot)
janela.after(2000, vigiar)
janela.mainloop()
