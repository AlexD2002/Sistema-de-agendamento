from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Limita tentativas por IP (login, 2FA, cadastro...). Com vários workers do gunicorn,
# configure RATELIMIT_STORAGE_URI=redis://... para o limite ser compartilhado.
limiter = Limiter(get_remote_address)
