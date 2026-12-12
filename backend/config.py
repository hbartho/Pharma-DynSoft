import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# JWT configuration (variable d'environnement, sinon paramètre d'installation locale en base)
SECRET_KEY = os.environ.get('JWT_SECRET_KEY')
if not SECRET_KEY:
    from services.local_settings import get as _local_get
    SECRET_KEY = _local_get('JWT_SECRET_KEY')
if not SECRET_KEY and os.environ.get('LOCAL_SERVER') == '1':
    # Serveur local sans .env : clé générée une fois et conservée chiffrée en base (clé temporaire si la base n'est pas encore initialisée)
    import secrets as _secrets
    SECRET_KEY = _secrets.token_urlsafe(48)
    try:
        from services.local_settings import set_value as _local_set
        _local_set('JWT_SECRET_KEY', SECRET_KEY)
    except Exception:
        pass
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY manquant (.env ou paramètres d'installation en base) — refus de démarrer avec une clé par défaut")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

# CORS configuration
CORS_ORIGINS = [o.strip() for o in os.environ.get('CORS_ORIGINS', '').split(',') if o.strip() and o.strip() != '*']
