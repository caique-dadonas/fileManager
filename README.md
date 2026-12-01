# ReelVault

Plataforma de vídeos particulares organizada por pastas (no estilo Jellyfin), feita em Django + PostgreSQL e rodando em Docker.

## Subir

```bash
cp .env.example .env   # ajuste senha do admin e SECRET_KEY
docker compose up -d --build
```

Acesse **https://<IP-do-servidor>:9999** e entre com o usuário/senha definidos em `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD` (padrão `admin` / `admin123` — troque após o primeiro acesso).

## HTTPS na rede local (sem domínio)

Todo o acesso é criptografado (TLS 1.3) pelo container `caddy`, o único exposto na rede. O Django não fica acessível diretamente e não existe acesso por HTTP.

No `.env`:

```env
APP_PORT=9999
# O PRIMEIRO endereço deve ser o IP do servidor
HTTPS_HOSTS=192.168.0.8,localhost
```

O Caddy cria uma autoridade certificadora própria (em `data/caddy`, guarde com cuidado) e emite os certificados. Para o navegador confiar, **instale o certificado raiz uma vez em cada aparelho** — baixe em `https://<IP>:9999/certificado` (o navegador vai avisar na primeira vez; pode prosseguir só para baixar):

- **iPhone/iPad:** abra o link no Safari → *Permitir* → Ajustes → *Perfil Transferido* → Instalar. Depois: Ajustes → Geral → Sobre → *Ajustes de Confiança de Certificados* → ative "Caddy Local Authority".
- **Mac:** abra o arquivo baixado → Acesso às Chaves → clique duas vezes em "Caddy Local Authority" → Confiar → *Sempre Confiar*.
- **Android:** Configurações → Segurança → Criptografia e credenciais → Instalar certificado → *Certificado CA*.
- **Windows:** abra o arquivo → Instalar Certificado → Máquina Local → *Autoridades de Certificação Raiz Confiáveis*.

Se você mudar o IP do servidor, atualize `HTTPS_HOSTS` e rode `docker compose up -d` (o certificado raiz continua o mesmo, não precisa reinstalar).

## Como adicionar vídeos e fotos

1. **Em lote** — *Enviar → Arquivos / ZIP*: vários vídeos e fotos de uma vez, ou arquivos `.zip`.
   O ZIP é extraído direto na pasta escolhida (mantendo as subpastas internas; `__MACOSX`, ocultos e
   formatos não suportados são ignorados) e não fica guardado. Opção *Separar em subpastas* coloca
   tudo em `Fotos/` e `Vídeos/`. Vídeos recebem capa de um segundo aleatório.
2. **Vídeo com capa** — *Enviar → Vídeo com capa*, um vídeo por vez, escolhendo a capa:
   - frame em um **segundo aleatório** (padrão);
   - frame em um **segundo específico**;
   - **upload** de uma imagem sua.
3. **Pela biblioteca** — coloque arquivos/pastas direto na pasta `LIBRARY_PATH` (Finder, SMB...) e clique em *Escanear biblioteca* na tela de Pastas (ou rode `docker compose exec web python manage.py scan_library`). A estrutura de diretórios vira a estrutura de pastas da plataforma e cada vídeo recebe uma capa de um segundo aleatório.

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

- Todo conteúdo (vídeos e capas) só é servido para usuários logados, sempre por HTTPS; cookies de sessão são `Secure` e `HttpOnly`.
- Novos usuários são criados pelo admin em `/admin/`.
- **Conversão automática:** arquivos com extensão em `CONVERT_EXTENSIONS` (padrão `.mkv,.avi`) são convertidos para MP4 pelo container `worker`. Se o vídeo já for H.264 + AAC/MP3, só o contêiner é trocado (segundos); senão é recodificado com x264 (`CONVERT_PRESET` / `CONVERT_CRF`). O MP4 substitui o original na mesma pasta e o original vai para a `.lixeira/`. Acompanhe com `docker compose logs -f worker`.
