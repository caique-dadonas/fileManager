# ReelVault

Plataforma de vídeos particulares organizada por pastas (no estilo Jellyfin), feita em Django + PostgreSQL e rodando em Docker.

## Subir

```bash
cp .env.example .env   # ajuste senha do admin e SECRET_KEY
docker compose up -d --build
```

Acesse **http://localhost:9999** e entre com o usuário/senha definidos em `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD` (padrão `admin` / `admin123`).

A porta do host é configurada por `APP_PORT` no `.env` (padrão `9999`). Dentro do container o Gunicorn escuta na `8000`.

## Como adicionar vídeos

1. **Pela interface** — botão *Enviar vídeo*. Na hora do envio você escolhe a capa:
   - frame em um **segundo aleatório** (padrão);
   - frame em um **segundo específico**;
   - **upload** de uma imagem sua.
2. **Pela biblioteca** — coloque arquivos/pastas direto na pasta `LIBRARY_PATH` (Finder, SMB...) e clique em *Escanear biblioteca* na tela de Pastas (ou rode `docker compose exec web python manage.py scan_library`). A estrutura de diretórios vira a estrutura de pastas da plataforma e cada vídeo recebe uma capa de um segundo aleatório.

## Onde ficam os arquivos

A pasta `LIBRARY_PATH` é o **único** lugar com arquivos — nada é copiado para outro lugar:

```
LIBRARY_PATH/
├── Viagens/foto.heic        ← pastas e arquivos reais (uploads vão para a pasta escolhida, com o nome original)
├── .reelvault/              ← capas, miniaturas e prévias (regeneráveis) + temporários
└── .lixeira/                ← itens excluídos pela interface (restaurar / excluir definitivamente em "Lixeira")
```

- Criar, renomear, mover ou excluir pastas/arquivos pela interface faz o mesmo no disco.
- Mudanças feitas pelo Finder/SMB entram na plataforma no próximo *Escanear biblioteca*.
- Excluir nunca apaga: move para `.lixeira/`. Só "Excluir definitivamente"/"Esvaziar lixeira" apaga.
- Os arquivos são criados com o seu usuário — defina `PUID`/`PGID` no `.env` (`id -u` / `id -g`).
- Se a biblioteca estiver vazia/desmontada, o scan não limpa o catálogo.
- O banco (Postgres) fica em `data/postgres` — só dados, nenhum arquivo de mídia.

No player é possível trocar a capa a qualquer momento: **Usar frame atual** (o segundo em que o vídeo está pausado) ou **Aleatória**.

## Estrutura

```
core/               configurações (settings, urls, wsgi/asgi)
apps/
  accounts/         login, logout, troca de senha
  library/          pastas, vídeos, favoritos, progresso, capas (ffmpeg), scanner
  streaming/        entrega dos vídeos com suporte a Range e mídia protegida por login
templates/          HTML (sem CSS/JS embutido)
static/css|js|img   arquivos estáticos
library/            biblioteca padrão (LIBRARY_PATH) — todos os arquivos ficam aqui
data/postgres       banco de dados
```

## Fotos

Pastas podem misturar vídeos e fotos; use o filtro **Tudo / Vídeos / Fotos** dentro de cada pasta.

Formatos aceitos: JPG, PNG, GIF, WebP, AVIF, BMP, ICO, SVG, **HEIC/HEIF** (iPhone), TIFF (inclusive 16-bit), PSD, JPEG 2000, TGA, QOI e outros lidos pelo Pillow, além de **RAW de câmera** (DNG, CR2, CR3, NEF, ARW, RAF, ORF, RW2, PEF, SRW...).

O container `worker-photos` gera miniaturas (WebP) e, para formatos que o navegador não abre (HEIC, RAW, TIFF...), uma prévia JPEG em `.reelvault/`. A rotação EXIF é aplicada e a data/câmera da foto são lidas automaticamente. O conteúdo dos originais nunca é alterado e eles podem ser baixados pelo visualizador.

No visualizador: ← → (ou deslizar no celular) navegam, `i` mostra informações, clique/toque duplo dá zoom, Esc volta.

## Observações

- Todo conteúdo (vídeos e capas) só é servido para usuários logados.
- Novos usuários são criados pelo admin em `/admin/`.
- **Conversão automática:** arquivos com extensão em `CONVERT_EXTENSIONS` (padrão `.mkv,.avi`) são convertidos para MP4 pelo container `worker`. Se o vídeo já for H.264 + AAC/MP3, só o contêiner é trocado (segundos); senão é recodificado com x264 (`CONVERT_PRESET` / `CONVERT_CRF`). O MP4 substitui o original na mesma pasta e o original vai para a `.lixeira/`. Acompanhe com `docker compose logs -f worker`.
