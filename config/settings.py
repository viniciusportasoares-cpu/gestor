"""
GR Tático (demonstração) - configurações do Django (arquivo config/settings.py).

As informações secretas NÃO ficam escritas aqui: vêm de "variáveis de ambiente".
Assim este arquivo pode ir para o GitHub sem expor nada.

  DJANGO_SECRET_KEY     chave secreta (obrigatória quando DJANGO_DEBUG=0)
  DJANGO_DEBUG          1 = modo de desenvolvimento (padrão), 0 = site publicado
  DJANGO_ALLOWED_HOSTS  endereços do site publicado, separados por vírgula
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

# Só para rodar no próprio computador. Publicado (DEBUG=0), a chave é obrigatória.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Defina a variável DJANGO_SECRET_KEY para publicar o site.")
    SECRET_KEY = "somente-para-desenvolvimento-nao-use-em-producao"

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h not in ("127.0.0.1", "localhost")]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cadastro",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Anota quem está logado, para o histórico saber "quem fez" (cadastro/auditoria.py)
    "cadastro.auditoria.UsuarioAtualMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # generico e nome_sistema em todas as páginas (cadastro/contexto.py)
                "cadastro.contexto.sistema",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"   # usado só ao publicar (collectstatic)

# Login: a tela de entrar é a do app cadastro
LOGIN_URL = "cadastro:entrar"
LOGIN_REDIRECT_URL = "cadastro:inicio"
LOGOUT_REDIRECT_URL = "cadastro:entrar"

# Versão genérica: esconde o que é só de empresa de alarme (central, zonas, chips...)
SISTEMA_GENERICO = True
NOME_SISTEMA = "Gestor"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
