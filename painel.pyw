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
COR_FUNDO = "#221A32"  # Roxo profundo (Céu noturno)
COR_CARD = "#312647"  # Roxo lavanda escuro (Nuvens)
COR_TEXTO = "#F4EEFF"  # Lavanda claro
COR_SUBTEXTO = "#B8A7D3"  # Roxo acinzentado suave
COR_DOURADO = "#F3C650"  # Dourado da pingente/coleira e estrelas
COR_ROSA = "#FF8DB3"  # Rosa pastel arco-íris
COR_OFFLINE = "#FF5E7E"  # Vermelho/Rosa coral suave
COR_ONLINE = "#26DE81"  # Verde menta brilhante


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


def mostrar(botao, cor, cor_texto, status, cor_status):
    btn_status.config(text=botao, bg=cor, fg=cor_texto, activebackground=cor)
    lbl_status.config(text=status, fg=cor_status)
    frame_status.config(highlightbackground=cor if cor != COR_OFFLINE else COR_DOURADO)


def mostrar_offline(status="☁️ Status: Desconectada da chamada", cor=COR_SUBTEXTO):
    mostrar(
        "💤  BOT OFFLINE  🔴\n\n(Clique para acordar a Charlotte)",
        COR_OFFLINE,
        "white",
        status,
        cor,
    )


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

    mostrar(
        "⏳  ACORDANDO...\n\n(Clique para cancelar)",
        COR_DOURADO,
        COR_FUNDO,
        "☁️ Status: Conectando ao Discord...",
        COR_DOURADO,
    )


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
        mostrar_offline("☁️ O bot encerrou. Veja o log.", COR_DOURADO)
        return

    agora = time.time()
    quedas[:] = [t for t in quedas if agora - t < 600] + [agora]
    if len(quedas) > MAX_QUEDAS:
        mostrar_offline("⚠️ Caiu várias vezes. Veja o log.", COR_OFFLINE)
        return

    religar_agendado = janela.after(10000, ligar)
    mostrar(
        "🔁  RELIGANDO...\n\n(Clique para cancelar)",
        COR_DOURADO,
        COR_FUNDO,
        "⚠️ O bot caiu. Religando em 10 segundos...",
        COR_DOURADO,
    )


def vigiar():
    """A cada 2 segundos confere o que o bot está fazendo de verdade."""
    if processo_bot is not None:
        if not bot_rodando():
            tratar_parada()
        else:
            log = ler_log()
            if "MusicBot:  " in log:
                aviso = "✨ Status: Conectada ao Discord! ✨"
                if "Could not start Spotify client" in log:
                    aviso = "✨ Conectada, mas sem Spotify ✨"
                mostrar(
                    "🎵  CHARLOTTE ESTÁ ONLINE  🟢\n\n(Clique para desconectar)",
                    COR_ONLINE,
                    "#102E1D",
                    aviso,
                    COR_ONLINE,
                )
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
janela = tk.Tk()
janela.title("Charlotte Music Bot • Memorial")
janela.geometry("380x430")
janela.resizable(False, False)
janela.configure(bg=COR_FUNDO)

# Título Principal (Com estrelas e fones)
lbl_titulo = tk.Label(
    janela,
    text="✨ 🎧 CHARLOTTE MUSIC 🐾 ✨",
    font=("Segoe UI", 15, "bold"),
    bg=COR_FUNDO,
    fg=COR_DOURADO,
)
lbl_titulo.pack(pady=(20, 2))

# Subtítulo Memorial
lbl_sub = tk.Label(
    janela,
    text="🌈  Em memória eterna de Charlotte  ☁️",
    font=("Segoe UI", 10, "bold"),
    bg=COR_FUNDO,
    fg=COR_ROSA,
)
lbl_sub.pack(pady=(0, 15))

# Card Central de Status (Efeito de profundidade e borda dourada)
frame_status = tk.Frame(
    janela,
    bg=COR_CARD,
    bd=0,
    highlightthickness=2,
    highlightbackground=COR_DOURADO,
    padx=15,
    pady=15,
)
frame_status.pack(padx=25, fill="both", expand=True)

# Texto de Status dentro do Card
lbl_status = tk.Label(
    frame_status,
    text="☁️ Status: Desconectada da chamada",
    font=("Segoe UI", 10, "italic"),
    bg=COR_CARD,
    fg=COR_SUBTEXTO,
)
lbl_status.pack(pady=(5, 10))

# Botão de Ação dentro do Card
btn_status = tk.Button(
    frame_status,
    text="💤  BOT OFFLINE  🔴\n\n(Clique para acordar a Charlotte)",
    font=("Segoe UI", 11, "bold"),
    bg=COR_OFFLINE,
    fg="white",
    activebackground="#E04060",
    activeforeground="white",
    cursor="hand2",
    relief="flat",
    bd=0,
    command=alternar_bot,
)
btn_status.pack(fill="both", expand=True, pady=5)

# Rodapé delicado
lbl_rodape = tk.Label(
    janela,
    text="⭐ Sempre presente nas melhores calls ⭐",
    font=("Segoe UI", 8),
    bg=COR_FUNDO,
    fg=COR_SUBTEXTO,
)
lbl_rodape.pack(pady=(10, 4))

# Opções
abrir_com_windows = tk.BooleanVar(value=os.path.exists(ATALHO_INICIO))
tk.Checkbutton(
    janela,
    text="Ligar junto com o Windows",
    variable=abrir_com_windows,
    command=mudar_inicio,
    font=("Segoe UI", 9),
    bg=COR_FUNDO,
    fg=COR_TEXTO,
    selectcolor=COR_CARD,
    activebackground=COR_FUNDO,
    activeforeground=COR_TEXTO,
).pack()
tk.Button(
    janela,
    text="Ver log",
    command=abrir_log,
    font=("Segoe UI", 9),
    bg=COR_CARD,
    fg=COR_TEXTO,
    relief="flat",
    cursor="hand2",
).pack(pady=(2, 8))

# Configura o fechamento seguro
janela.protocol("WM_DELETE_WINDOW", ao_fechar)
if "--ligar" in sys.argv:
    janela.iconify()
    janela.after(500, alternar_bot)
janela.after(2000, vigiar)
janela.mainloop()