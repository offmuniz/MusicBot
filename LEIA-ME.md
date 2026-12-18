# MusicBot — correção do suporte a Spotify

Esta pasta é a cópia completa do seu bot, com o problema do Spotify corrigido.
Ela está pronta para rodar.

> O arquivo `README.md` desta pasta é a documentação original do projeto (em inglês).
> Este `LEIA-ME.md` explica só o que foi mexido e por quê.

---

## Atualização (18/12/2026): playlists do Spotify voltaram

Quando a API do Spotify recusa (playlist ou credenciais inválidas), o bot lê os
títulos e artistas pela página pública de incorporação (`open.spotify.com/embed/`),
sem Client ID, e busca cada música no YouTube. Limites: só playlists públicas,
no máximo as primeiras 100 faixas, e pode parar de funcionar se o Spotify mudar
essa página. O que está abaixo sobre playlists descreve o comportamento antigo.

---

## Resumo rápido

| Tipo de link do Spotify | Antes | Agora |
|---|---|---|
| Música (`/track/...`) | não funcionava | **funciona** |
| Música em português (`/intl-pt/track/...`) | funcionava | **funciona** |
| Álbum (`/album/...`) | não funcionava | **funciona** |
| Playlist (`/playlist/...`) | não funcionava | **continua sem funcionar** (bloqueio do Spotify, ver abaixo) |

---

## Problema 1 — um caractere faltando derrubou todos os links (CORRIGIDO)

No arquivo `musicbot/spotify.py` havia uma edição manual feita em 27/07/2026 às 23:59.
A linha que reconhece links do Spotify estava assim:

```python
URL_REGEX = re.compile(r"(?:https?://)?open\.spotify\.com/(?:intl-[a-z]{2,3}/)", re.I)
```

O trecho `intl-pt/` aparece apenas quando você copia o link pelo aplicativo em
português. Do jeito que estava escrito, esse trecho virou **obrigatório** — o bot
passou a aceitar somente links que tivessem `intl-pt`, e a recusar todos os links
normais. Daí a mensagem no Discord:

```
Spotify URL is invalid or not currently supported.
```

**Correção aplicada:** foi acrescentado um `?` no final, que torna esse trecho opcional.

```python
URL_REGEX = re.compile(
    r"(?:https?://)?open\.spotify\.com/(?:intl-[a-z]{2,3}/)?", re.I
)
```

Com isso o bot voltou a aceitar as duas formas de link. Vale notar que **músicas e
álbuns também estavam quebrados** por causa disso, não só playlists.

---

## Problema 2 — o Spotify bloqueou a leitura de playlists (SEM SOLUÇÃO)

Depois de corrigir o item acima, as playlists ainda falham. O motivo é externo ao bot.

Em **9 de março de 2026** o Spotify mudou a API. Ler o conteúdo de uma playlist
agora exige o login de um usuário real, e — segundo a
[documentação oficial](https://developer.spotify.com/documentation/web-api/reference/get-playlists-items)
— funciona apenas para playlists que **esse usuário criou ou colabora**. Playlist
de outra pessoa retorna erro sempre.

O MusicBot se identifica como aplicativo, sem usuário associado. Resultado dos testes
feitos com as suas credenciais:

| Chamada à API | Resposta |
|---|---|
| Playlist de usuário comum | `401 Valid user authentication required` |
| Playlist do próprio Spotify (Top 50, Descobertas da Semana) | `404 Resource not found` |
| Modo convidado (plano B do bot) | endpoint desativado pelo Spotify |
| Música e álbum | funcionam normalmente |

Pontos importantes:

- **Não é problema das suas credenciais.** Criar um aplicativo novo no painel do
  Spotify não resolve — a limitação é do tipo de autenticação, não da conta.
- Música e álbum continuam liberados porque são catálogo público, não playlist.

### O que foi feito a respeito

Sem tratamento, o bot quebrava com um erro técnico feio (`KeyError: 'tracks'`).
Foi adicionada uma verificação em `musicbot/spotify.py` que faz o bot responder no
Discord com uma explicação em vez de travar:

> Spotify no longer allows apps to read playlist contents using app-only
> credentials. Track and album links still work, but playlist links cannot be loaded.

### Alternativa para tocar playlists

Playlists do **YouTube** funcionam normalmente. Como o bot converte toda música do
Spotify em busca no YouTube de qualquer forma, o resultado final é o mesmo.

---

## Como rodar

Dê dois cliques em `run.bat`, ou pelo terminal:

```bash
cd C:\Users\PC\MusicBot
python run.py
```

Se for a primeira vez nesta máquina, instale as dependências antes:

```bash
python -m pip install -r requirements.txt
```

---

## Como conferir se o Spotify está funcionando

Incluí um script de teste que fala direto com a API do Spotify usando as credenciais
do seu `config/options.ini`:

```bash
python teste_spotify.py
```

Ele testa cada tipo de link e mostra o que passa e o que falha. Use sempre que
trocar as credenciais ou desconfiar de algo.

---

## Atenção: troque o token do Discord

O arquivo `config/options.ini` contém, em texto puro:

- o **token do bot no Discord**
- o **Client Secret do Spotify**

Como esse arquivo esteve dentro de um `.zip` que circulou, recomendo gerar um token
novo. Com o token atual, qualquer pessoa que tenha o arquivo controla o seu bot.

Para trocar: [Discord Developer Portal](https://discord.com/developers/applications)
→ seu aplicativo → aba **Bot** → **Reset Token** → cole o novo valor na linha `Token =`
do `config/options.ini`.

---

## Outras alterações que já existiam na pasta

Estes dois arquivos também tinham edições manuais, sem relação com o Spotify.
**Foram mantidos como estavam** — não têm defeito:

- `musicbot/permissions.py` — três permissões padrão ligadas: pular música na hora
  (`insta_skip`), remover da fila (`remove`) e chamar o bot sem estar em call
  (`summon_no_voice`).
- `musicbot/utils.py` — a função que cria os níveis de log foi reescrita de um jeito
  mais simples, sem usar `exec()`.

---

## Arquivos alterados nesta correção

| Arquivo | O que mudou |
|---|---|
| `musicbot/spotify.py` | regex dos links corrigido + aviso claro para playlists |
| `LEIA-ME.md` | este documento (novo) |
| `teste_spotify.py` | script de diagnóstico (novo) |

Para ver exatamente o que mudou em relação ao original:

```bash
git diff musicbot/spotify.py
```
