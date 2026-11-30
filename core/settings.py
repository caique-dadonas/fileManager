"""Configurações principais do projeto ReelVault."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# HTTPS via Caddy (rede local). HTTPS_HOSTS = endereços usados para acessar (IP/nome do servidor)
HTTPS_HOSTS = env_list("HTTPS_HOSTS")
if HTTPS_HOSTS:
    _port = os.environ.get("APP_PORT", "443")
    _suffix = "" if _port == "443" else f":{_port}"
    ALLOWED_HOSTS += [h for h in HTTPS_HOSTS if h not in ALLOWED_HOSTS]
    CSRF_TRUSTED_ORIGINS += [f"https://{h}{_suffix}" for h in HTTPS_HOSTS]

    # O Caddy termina o TLS e avisa o Django que a requisição original era HTTPS
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True   # cookie de sessão só trafega criptografado
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps do projeto
    "apps.accounts",
    "apps.library",
    "apps.streaming",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.library.context_processors.sidebar",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "reelvault"),
        "USER": os.environ.get("POSTGRES_USER", "reelvault"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "reelvault"),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

# Autenticação: tudo exige login
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "library:home"
LOGOUT_REDIRECT_URL = "accounts:login"

# Arquivos estáticos (CSS/JS/IMG) — servidos pelo WhiteNoise
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    # Grava direto na biblioteca, mantendo o nome original dos arquivos
    "default": {"BACKEND": "apps.library.storage.LibraryStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Mídia — MEDIA_ROOT É a biblioteca (pasta Privado, LIBRARY_PATH no .env).
# Tudo fica dentro dela: arquivos nas pastas reais, auxiliares em .reelvault/ e exclusões em .lixeira/
# Servida apenas para usuários logados (apps.streaming)
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
APP_DIR = ".reelvault"   # capas, miniaturas, prévias e temporários
TRASH_DIR = ".lixeira"   # itens excluídos (restauráveis)
# Mídia antiga (versões anteriores guardavam uploads fora da biblioteca) — migrada na subida
LEGACY_MEDIA_ROOT = Path(os.environ.get("LEGACY_MEDIA_ROOT", "/app/legacy_media"))

# Uploads grandes vão para um temporário no mesmo disco (move sem cópia)
FILE_UPLOAD_TEMP_DIR = str(MEDIA_ROOT / APP_DIR / "tmp")
os.makedirs(FILE_UPLOAD_TEMP_DIR, exist_ok=True)
FILE_UPLOAD_PERMISSIONS = 0o664
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o775
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

VIDEO_EXTENSIONS = {".mp4", ".m4v", ".webm", ".mkv", ".mov", ".avi", ".ogv"}

# Imagens -------------------------------------------------------------------
# Formatos que o navegador exibe direto (servimos o original)
IMAGE_BROWSER_EXTENSIONS = {".jpg", ".jpeg", ".jfif", ".pjpeg", ".png", ".apng", ".gif", ".webp",
                            ".avif", ".bmp", ".ico", ".svg"}
# Lidos pelo Pillow / pillow-heif (geramos uma prévia JPEG)
IMAGE_PILLOW_EXTENSIONS = {".heic", ".heif", ".hif", ".tif", ".tiff", ".tga", ".ppm", ".pgm", ".pbm",
                           ".pnm", ".pcx", ".dds", ".psd", ".jp2", ".j2k", ".jpf", ".jpx", ".icns",
                           ".qoi", ".sgi", ".rgb", ".xbm", ".dib", ".im", ".msp", ".blp", ".ras"}
# Fotos RAW de câmera (rawpy / LibRaw)
IMAGE_RAW_EXTENSIONS = {".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".orf",
                        ".rw2", ".raf", ".pef", ".srw", ".raw", ".rwl", ".3fr", ".erf", ".kdc", ".dcr",
                        ".mrw", ".x3f", ".mos", ".iiq", ".fff"}
IMAGE_EXTENSIONS = IMAGE_BROWSER_EXTENSIONS | IMAGE_PILLOW_EXTENSIONS | IMAGE_RAW_EXTENSIONS

# Conversão automática para MP4 (executada pelo worker: manage.py run_worker)
CONVERT_EXTENSIONS = {ext.lower() for ext in env_list("CONVERT_EXTENSIONS", ".mkv,.avi")}
CONVERT_PRESET = os.environ.get("CONVERT_PRESET", "veryfast")
CONVERT_CRF = os.environ.get("CONVERT_CRF", "22")
# O MP4 substitui o original na mesma pasta; o original vai para a lixeira

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
