"""Gera o valor de ADMIN_PASSWORD_HASH (assim a senha do painel não fica em texto puro no servidor).

Uso:  python scripts/gerar_hash_senha.py
"""
from getpass import getpass

from werkzeug.security import generate_password_hash

senha = getpass("Nova senha do painel (mín. 12 caracteres): ")
if len(senha) < 12:
    raise SystemExit("Senha curta demais.")
if senha != getpass("Repita a senha: "):
    raise SystemExit("As senhas não conferem.")
print("\nCopie a linha abaixo para o .env / variáveis do servidor:\n")
print(f"ADMIN_PASSWORD_HASH='{generate_password_hash(senha)}'")
