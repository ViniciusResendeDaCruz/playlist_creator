# Playlist Creator (YouTube) — por intervalo de vídeos

Este projeto é um script em Python que **cria automaticamente uma playlist no seu YouTube** a partir de um **intervalo** de vídeos de um mesmo canal.

Você informa **dois links** (um vídeo de início e um vídeo de fim) e o script:

- Busca a lista de uploads do canal
- Seleciona apenas os vídeos publicados **entre as duas datas**
- **Filtra Shorts** (por duração mínima; padrão: **180s / 3min**)
- Cria uma playlist na sua conta
- Insere os vídeos na ordem **do mais antigo para o mais novo**
- Salva o estado em arquivo para **retomar** se a cota da API estourar

---

## Como funciona (visão geral)

1. O script autentica via **OAuth** (YouTube Data API).
2. A partir dos 2 links, ele identifica o `videoId` e consulta:
   - Data de publicação
   - Canal do vídeo (garante que os dois links são do **mesmo canal**)
3. Ele pega a playlist de **uploads** do canal e coleta os vídeos no intervalo.
4. Em lote, consulta `contentDetails` para obter duração e filtrar vídeos curtos.
5. Cria uma playlist privada e começa a inserir os vídeos.
6. A cada vídeo inserido, grava o status em `videos_processamento.txt` para retomar depois.

---

## Pré-requisitos

- **Python 3.9+** (recomendado)
- Conta Google
- Um projeto no **Google Cloud** com:
  - **YouTube Data API v3** habilitada
  - **OAuth consent screen** configurada
  - Credenciais **OAuth Client (Desktop App)** geradas
- O arquivo de credenciais salvo como `client_secret.json` na raiz do projeto

> Observação: este README **não** traz o passo a passo do Google Cloud/OAuth — apenas o que é necessário ter pronto.

---

## Instalação das bibliotecas

No diretório do projeto:

```bash
pip install --upgrade google-api-python-client google-auth-oauthlib google-auth-httplib2 isodate
```

---

## Configurações rápidas (opcionais)

No `main.py`:

- **Filtro de Shorts**: `MIN_DURATION_SECONDS = 180`
- **Arquivo de estado**: `FILE_NAME = "videos_processamento.txt"`

---

## Como executar

```bash
python main.py
```

No primeiro uso, uma janela/aba de autenticação do Google será aberta (OAuth). Depois disso, o script cria um `token.pickle` para reutilizar a sessão.

Ao iniciar um novo processamento, o script pergunta:

- Link 1 (vídeo de início)
- Link 2 (vídeo de fim)
- Nome da playlist

---

## Retomando após parar (cota/erro/interrupção)

O script salva o progresso em `videos_processamento.txt`. Se você rodar de novo e esse arquivo tiver itens pendentes, ele **continua de onde parou**, sem recriar a playlist (o ID da playlist fica na primeira linha do arquivo).

Ele para com segurança principalmente em casos como:

- **Cota excedida** (HTTP 403/429): salva e orienta a rodar novamente mais tarde
- **Vídeo removido** (HTTP 404): marca como `[ERRO-404]` e continua
- **Ctrl+C**: salva o estado antes de sair

---

## Arquivos gerados / usados

- `client_secret.json`: credenciais OAuth do Google (necessário)
- `token.pickle`: token de autenticação gerado após o primeiro login (auto)
- `videos_processamento.txt`: estado do processamento (auto)

> Dica: não publique `client_secret.json` nem `token.pickle` em repositórios públicos.

---

## Minha motivação (história)

Eu criei este script porque o canal que eu acompanho deixou de organizar os vídeos em “temporadas” e playlists.

O canal é o **Vivendo Mundo Afora**, um casal que viaja o mundo — muitas vezes de carro. No começo, era uma kombi que (quase) chegou ao Alasca. Eles já rodaram as Américas e também viajaram por boa parte da Europa e da África.

Por muito tempo, cada aventura era separada em playlists no YouTube, o que tornava tudo bem fácil de acompanhar. Eu assisti toda a saga das Américas, mas depois, por motivos pessoais, acabei não conseguindo acompanhar as temporadas seguintes (Europa e África) no mesmo ritmo.

Hoje eles estão na **temporada 14**, mas a última temporada que ficou organizada em playlists foi a **11** — que eu estou terminando agora. Como eu gosto de assistir pela TV (e o app do YouTube na TV é bem ruim para ir escolhendo vídeo por vídeo), a playlist faz muita diferença.

Então eu fiz este script para eu mesmo poder selecionar o intervalo certo na lista de uploads do canal e **criar automaticamente uma playlist** na minha conta com todos os vídeos daquele período — já em ordem e sem Shorts (quando eu quiser filtrar).


