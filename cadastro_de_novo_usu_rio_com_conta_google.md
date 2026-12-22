# Como cadastrar um novo usuário com conta Google no STUDIO VITAL

## Situação atual
No código atual (`backend/routes/auth_routes.py` e `web/static/js/app.js`), o endpoint `/api/auth/google-sim` tem `email` e `name` fixos (`mariana.silva@gmail.com` / `Mariana Silva`). Por isso, ele serve apenas para testar o fluxo, não para cadastrar contas Google variadas.

## Opção 1: Google OAuth 2.0 real (recomendado para produção)
1. No **Google Cloud Console**, crie credenciais **OAuth client ID (Web application)** e adicione:
   - Authorized redirect URI: `http://127.0.0.1:5000/api/auth/google/callback`
2. Instale `Authlib` (ou `requests`) no `.venv` e configure no `.env`:
   - `GOOGLE_CLIENT_ID=...`
   - `GOOGLE_CLIENT_SECRET=...`
3. No callback do Google:
   - Leia `email`, `name` e `sub` do perfil retornado pelo Google.
   - Faça `SELECT` em `users` por `email`.
   - Se não existir, faça `INSERT` com `provider = 'google'` (criando o novo usuário automaticamente).
   - Se o telefone ainda não estiver preenchido, redirecione/abra o campo de WhatsApp para completar o cadastro.
   - Salve `session["role"] = "client"` e `session["user_id"] = user_id`.

## Opção 2: Simulação multi-usuário (para testes locais rápidos)
- Adicione campos **Nome** e **E-mail** dentro do `#google-modal` em `web/templates/index.html` (junto com o WhatsApp).
- Envie `name`, `email` e `phone` para `/api/auth/google-sim` e faça o `INSERT`/`UPDATE` na tabela `users` usando o `email` informado.