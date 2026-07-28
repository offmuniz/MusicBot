"""
Diagnostico do suporte a Spotify do MusicBot.

Le as credenciais de config/options.ini e testa cada tipo de link do Spotify,
mostrando o que funciona e o que falha. Rode com:

    python teste_spotify.py
"""

import asyncio
import configparser
import logging
import os
import sys

import aiohttp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# O bot registra os erros de rede no log. Aqui eles ja aparecem no relatorio,
# entao silenciamos para a saida ficar limpa.
logging.getLogger("musicbot").setLevel(logging.CRITICAL)
logging.disable(logging.ERROR)

from musicbot.exceptions import SpotifyError  # noqa: E402
from musicbot.spotify import Spotify  # noqa: E402

CONFIG = os.path.join("config", "options.ini")

# Formatos de link que o bot precisa reconhecer.
LINKS_RECONHECIMENTO = [
    "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
    "https://open.spotify.com/intl-pt/track/4cOdK2wGLETKBW3PvgPWqT",
    "https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3",
    "https://open.spotify.com/intl-br/album/1DFixLWuPkv3KT3TnV35m3",
    "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
    "open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
    "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc123",
]

# Links reais para testar contra a API.
LINKS_API = [
    ("Musica", "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"),
    ("Musica (intl-pt)", "https://open.spotify.com/intl-pt/track/4cOdK2wGLETKBW3PvgPWqT"),
    ("Album", "https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3"),
    ("Playlist de usuario", "https://open.spotify.com/playlist/7IsneNrnjgPkEc1BLkBwwi"),
    ("Playlist do Spotify", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"),
]


def testar_reconhecimento() -> None:
    """Verifica se o bot identifica cada formato de link (nao usa internet)."""
    print("=" * 70)
    print("1. RECONHECIMENTO DOS LINKS (sem internet)")
    print("=" * 70)
    for url in LINKS_RECONHECIMENTO:
        aceito = Spotify.is_url_supported(url)
        marca = "OK     " if aceito else "RECUSA "
        print(f"  {marca} {url}")
    print()


def ler_credenciais() -> "tuple[str, str]":
    """Le Client ID e Secret do config/options.ini."""
    if not os.path.exists(CONFIG):
        print(f"ERRO: nao encontrei {CONFIG}")
        print("Rode este script de dentro da pasta do MusicBot.")
        sys.exit(1)

    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    cid = cfg.get("Credentials", "Spotify_ClientID", fallback="")
    secret = cfg.get("Credentials", "Spotify_ClientSecret", fallback="")
    return cid, secret


async def testar_api() -> None:
    """Faz chamadas reais na API do Spotify."""
    cid, secret = ler_credenciais()

    print("=" * 70)
    print("2. CONEXAO COM A API DO SPOTIFY")
    print("=" * 70)

    if not cid or not secret:
        print("  Sem credenciais no options.ini - o bot tentaria o modo convidado,")
        print("  que o Spotify desativou. Preencha Spotify_ClientID e Secret.")
        return

    print(f"  Client ID: {cid[:6]}...{cid[-4:]}")

    async with aiohttp.ClientSession() as session:
        spot = Spotify(cid, secret, session)

        try:
            if await spot.has_token():
                print("  Autenticacao: OK\n")
            else:
                print("  Autenticacao: FALHOU - confira ID e Secret\n")
                return
        except SpotifyError as e:
            print(f"  Autenticacao: FALHOU - {e}\n")
            return

        print("=" * 70)
        print("3. CARREGANDO CONTEUDO DE VERDADE")
        print("=" * 70)

        for nome, url in LINKS_API:
            try:
                dados = await spot.get_spotify_ytdl_data(url, process=True)
                faixas = dados.get("entries")
                if faixas is not None:
                    print(f"  OK     {nome}: {dados.get('title')} ({len(faixas)} faixas)")
                else:
                    print(f"  OK     {nome}: {dados.get('search_terms')}")
            except SpotifyError as e:
                print(f"  FALHA  {nome}: {e}")
            except Exception as e:  # noqa: BLE001  - diagnostico, queremos ver tudo
                print(f"  ERRO   {nome}: {type(e).__name__}: {e}")

        print()
        print("=" * 70)
        print("Musica e album funcionando = Spotify OK.")
        print("Playlist falhando e esperado: o Spotify bloqueou isso em marco/2026.")
        print("Veja o LEIA-ME.md para detalhes.")
        print("=" * 70)


if __name__ == "__main__":
    testar_reconhecimento()
    asyncio.run(testar_api())
