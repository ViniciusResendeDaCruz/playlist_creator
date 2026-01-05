import os
import re
import pickle
import isodate
import time
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# --- CONFIGURAÇÕES ---
CLIENT_SECRETS_FILE = "client_secret.json"
SCOPES = ["https://www.googleapis.com/auth/youtube"]
FILE_NAME = "videos_processamento.txt" # Arquivo que guarda o estado
MIN_DURATION_SECONDS = 180 # Filtro de Shorts (3 min)

def get_authenticated_service():
    creds = None
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.pickle", "wb") as token:
            pickle.dump(creds, token)
    return build("youtube", "v3", credentials=creds)

def extract_video_id(url):
    regex = r"(?:v=|\/)([0-9A-Za-z_-]{11}).*"
    match = re.search(regex, url)
    return match.group(1) if match else None

# --- FUNÇÕES DE BUSCA E FILTRO (Baratas em Cota) ---

def get_video_timestamp(youtube, video_id):
    resp = youtube.videos().list(part="snippet,contentDetails", id=video_id).execute()
    if not resp["items"]: raise ValueError("Vídeo não encontrado")
    item = resp["items"][0]
    return {
        "id": video_id,
        "date": isodate.parse_datetime(item["snippet"]["publishedAt"]),
        "channelId": item["snippet"]["channelId"]
    }

def fetch_and_filter_videos(youtube, start_link, end_link):
    """Busca vídeos, filtra shorts e retorna lista limpa."""
    id1 = extract_video_id(start_link)
    id2 = extract_video_id(end_link)
    
    info1 = get_video_timestamp(youtube, id1)
    info2 = get_video_timestamp(youtube, id2)
    
    if info1["channelId"] != info2["channelId"]:
        print("Erro: Canais diferentes.")
        return []

    start_date = min(info1["date"], info2["date"])
    end_date = max(info1["date"], info2["date"])
    
    # Pegar playlist de uploads
    ch_resp = youtube.channels().list(part="contentDetails", id=info1["channelId"]).execute()
    uploads_id = ch_resp["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    
    raw_videos = []
    next_token = None
    print(f"Buscando vídeos entre {start_date} e {end_date}...")
    
    while True:
        pl_resp = youtube.playlistItems().list(
            part="snippet", playlistId=uploads_id, maxResults=50, pageToken=next_token
        ).execute()
        
        for item in pl_resp["items"]:
            vid_date = isodate.parse_datetime(item["snippet"]["publishedAt"])
            vid_id = item["snippet"]["resourceId"]["videoId"]
            
            if vid_date > end_date: continue
            if vid_date < start_date: 
                next_token = None # Força parada
                break
            
            raw_videos.append({"id": vid_id, "title": item["snippet"]["title"], "date": vid_date})
            
        next_token = pl_resp.get("nextPageToken")
        if not next_token: break

    # Filtrar Shorts em Lotes (Economia de cota)
    print(f"Encontrados {len(raw_videos)} vídeos brutos. Filtrando Shorts...")
    long_videos = []
    
    for i in range(0, len(raw_videos), 50):
        chunk = raw_videos[i:i+50]
        ids = ",".join([v["id"] for v in chunk])
        vid_resp = youtube.videos().list(part="contentDetails", id=ids).execute()
        
        for item in vid_resp["items"]:
            duration = isodate.parse_duration(item["contentDetails"]["duration"]).total_seconds()
            original = next((v for v in chunk if v["id"] == item["id"]), None)
            if original and duration >= MIN_DURATION_SECONDS:
                long_videos.append(original)
    
    # Ordenar antigo -> novo
    long_videos.sort(key=lambda x: x["date"])
    return long_videos

# --- FUNÇÕES DE ARQUIVO E ESTADO ---

def carregar_estado():
    """Lê o arquivo e retorna o ID da playlist e a lista de vídeos com status."""
    if not os.path.exists(FILE_NAME):
        return None, []
    
    with open(FILE_NAME, "r", encoding="utf-8") as f:
        lines = f.readlines()
    
    playlist_id = None
    videos = []
    
    if lines and lines[0].startswith("#PLAYLIST_ID:"):
        playlist_id = lines[0].strip().split(":")[1]
    
    for line in lines:
        if line.startswith("#"): continue
        # Formato: [STATUS] ID | Titulo
        parts = line.strip().split("|", 1)
        if len(parts) < 2: continue
        
        meta = parts[0].strip().split() # [STATUS] ID
        status = meta[0]
        vid_id = meta[1]
        title = parts[1].strip()
        
        videos.append({"status": status, "id": vid_id, "title": title})
        
    return playlist_id, videos

def salvar_estado(playlist_id, videos):
    """Reescreve o arquivo com o status atualizado."""
    with open(FILE_NAME, "w", encoding="utf-8") as f:
        if playlist_id:
            f.write(f"#PLAYLIST_ID:{playlist_id}\n")
        else:
            f.write("#PLAYLIST_ID:\n")
            
        for v in videos:
            f.write(f"{v['status']} {v['id']} | {v['title']}\n")

# --- MAIN ---

def main():
    youtube = get_authenticated_service()
    
    # 1. Verificar se já existe um processamento em andamento
    playlist_id, videos = carregar_estado()
    
    if videos:
        print(f"Retomando processamento do arquivo '{FILE_NAME}'.")
        pendentes = [v for v in videos if v["status"] == "[PENDENTE]"]
        print(f"Total: {len(videos)} | Pendentes: {len(pendentes)}")
        if not pendentes:
            print("Todos os vídeos já foram processados!")
            return
    else:
        # 2. Iniciar novo processamento
        print("Nenhum estado anterior encontrado. Iniciando nova busca.")
        link1 = input("Link 1: ")
        link2 = input("Link 2: ")
        nome_playlist = input("Nome da Playlist: ")
        
        videos_limpos = fetch_and_filter_videos(youtube, link1, link2)
        if not videos_limpos:
            print("Nenhum vídeo encontrado no intervalo (após filtro de shorts).")
            return
            
        # Converter para formato de estado
        videos = [{"status": "[PENDENTE]", "id": v["id"], "title": v["title"]} for v in videos_limpos]
        
        # Criar a playlist AGORA (gasta 50 unidades)
        try:
            pl_resp = youtube.playlists().insert(
                part="snippet,status",
                body={"snippet": {"title": nome_playlist}, "status": {"privacyStatus": "private"}}
            ).execute()
            playlist_id = pl_resp["id"]
            print(f"Playlist Criada: {playlist_id}")
            salvar_estado(playlist_id, videos) # Salva imediatamente
        except Exception as e:
            print(f"Erro ao criar playlist: {e}")
            return

    # 3. Loop de Inserção (Consome cota)
    print("Iniciando inserção de vídeos...")
    try:
        for i, video in enumerate(videos):
            if video["status"] == "[OK]":
                continue # Já foi
            
            print(f"Adicionando: {video['title']}...", end="")
            
            try:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": video["id"]}
                        }
                    }
                ).execute()
                
                # Sucesso: Atualiza memória e disco
                video["status"] = "[OK]"
                print(" Sucesso.")
                
                # OTIMIZAÇÃO: Salvar a cada 5 vídeos para não moer o disco, 
                # ou salvar a cada 1 se quiser segurança máxima. Vamos salvar a cada 1.
                salvar_estado(playlist_id, videos)
                
            except HttpError as e:
                if e.resp.status in [403, 429]: # Erros de Cota
                    print("\n\n!!! COTA EXCEDIDA !!!")
                    print("O script parou com segurança. O estado foi salvo.")
                    print("Volte amanhã e rode o script novamente. Ele continuará daqui.")
                    break
                elif e.resp.status == 404:
                    print(" Vídeo não existe mais (404). Marcando como erro.")
                    video["status"] = "[ERRO-404]"
                    salvar_estado(playlist_id, videos)
                else:
                    print(f" Erro desconhecido: {e}")
                    # Não salvamos status de erro desconhecido para tentar de novo depois
                    
    except KeyboardInterrupt:
        print("\nInterrupção pelo usuário. Salvando estado...")
        salvar_estado(playlist_id, videos)

    print("Processo finalizado (por hoje).")

if __name__ == "__main__":
    main()