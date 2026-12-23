# Sistema de Agendamento — Estética Facial

Sistema web de agendamento online e painel profissional desenvolvido em **Flask + PostgreSQL**, focado em estética facial (sobrancelhas, epilação e cuidados faciais), com fluxo guiado para clientes, controle de disponibilidade, bloqueio de horários, lembretes, gestão de serviços e **verificação em duas etapas com Google Authenticator**.

> Repositório: `https://github.com/GabrielTargino/Sistema-de-agendamento.git`

## Funcionalidades

### Área do Cliente

* Seleção de serviços por categoria (**Todos**, **Sobrancelhas**, **Epilação**, **Facial**) com cálculo automático do total.
* Escolha de data e horários disponíveis (respeitando conflitos, bloqueios e horários que já passaram).
* Cadastro e login por e-mail ou WhatsApp.
* **Verificação em duas etapas (opcional)** com Google Authenticator, em *Minha conta*.
* Confirmação de agendamento com código, resumo e atalho para envio no WhatsApp.
* Consulta de **Meus Agendamentos**.

### Área Profissional (Admin)

* KPIs do dia, confirmados e receita prevista.
* **Agenda** com busca, filtros por data e status, conclusão, cancelamento e reativação.
* **Lembretes (1h)** com apoio para WhatsApp e execução via API.
* **Clientes** com histórico, total gasto e status da 2FA (com botão para resetar se a cliente perder o celular).
* **Serviços & Preços** editáveis.
* **Bloqueios** de horários por data.
* **Segurança**: ativar/desativar o Google Authenticator para o login do painel.

## Estrutura do Projeto

```
Sistema-de-agendamento/
├── backend/
│   ├── config.py            # configuração a partir das variáveis de ambiente
│   ├── extensions.py        # rate limit (Flask-Limiter)
│   ├── security.py          # CSRF, cabeçalhos de segurança, erros em JSON
│   ├── models/auth_helpers.py
│   ├── routes/              # auth_routes, booking_routes, admin_routes
│   └── services/            # mfa.py (Google Authenticator), schedule.py, whatsapp_reminder.py
├── database/                # connection.py, schema.sql, seed.sql
├── scripts/gerar_hash_senha.py
├── tests/                   # testes automatizados (pytest)
├── web/                     # app.py, templates/, static/
├── .env.example
└── requirements.txt
```

## Pré-requisitos

* **Python 3.10+**
* **PostgreSQL** (local ou em nuvem)
* **Git**

## Como Rodar Localmente

1. **Clone e entre na pasta:**

   ```
   git clone https://github.com/GabrielTargino/Sistema-de-agendamento.git
   cd Sistema-de-agendamento
   ```

2. **Crie e ative o ambiente virtual:**

   ```
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   source .venv/bin/activate       # macOS / Linux
   ```

3. **Instale as dependências:**

   ```
   pip install -r requirements.txt
   ```

4. **Configure o `.env`:** copie `.env.example` para `.env` e preencha. O arquivo é carregado automaticamente.

   * `APP_ENV=development` para rodar local (em produção, deixe sem ou use `production`).
   * `SECRET_KEY`: gere com `python -c "import secrets; print(secrets.token_hex(32))"`.
   * `DATABASE_URL`, `ADMIN_EMAIL` e `ADMIN_PASSWORD_HASH` (gere com `python scripts/gerar_hash_senha.py`).

5. **Crie o banco** no PostgreSQL (ex.: `createdb studio_vital`). As tabelas e os serviços iniciais são criados sozinhos na primeira execução.

6. **Suba o servidor:**

   ```
   python web/app.py
   ```

   Acesse `http://127.0.0.1:5000`.

## Google Authenticator (verificação em duas etapas)

* **Painel:** entre na Área Profissional → **Segurança** → *Ativar Google Authenticator* → leia o QR code no app → digite o código de 6 dígitos. A partir daí o login do painel pede senha **e** código.
* **Clientes:** em *Minha conta* → *Segurança da conta*. É opcional.
* Funciona com Google Authenticator, Microsoft Authenticator, Authy, 1Password etc. (padrão TOTP).
* Cada código só pode ser usado uma vez. Após 5 erros seguidos, a conta fica 15 min sem aceitar códigos.
* **Perdeu o celular?**
  * Admin: no servidor, rode `flask --app web.app reset-mfa admin`.
  * Cliente: o admin clica em *Resetar* na aba Clientes (confirme a identidade da cliente antes), ou rode `flask --app web.app reset-mfa email@da.cliente`.

## Deploy (produção)

* **Obrigatório:** `SECRET_KEY` (64+ caracteres aleatórios) e `ADMIN_PASSWORD_HASH`. Sem `SECRET_KEY` o app não sobe; sem senha de admin o login profissional fica desativado.
* Use HTTPS. Os cookies de sessão só trafegam por HTTPS em produção.
* Atrás de proxy (Render, Railway, Nginx), use `TRUST_PROXY=1` (no Render já é automático) para o limite de tentativas usar o IP real do cliente.
* Com mais de um worker do gunicorn, configure `RATELIMIT_STORAGE_URI=redis://...` para o limite ser compartilhado.
* Comando: `gunicorn web.app:app`.
* **Ative a 2FA do painel** logo após o primeiro login.

## Testes

Precisam de um PostgreSQL de teste **vazio** (as tabelas são apagadas a cada teste):

```
pip install -r requirements-dev.txt
createdb studio_test
TEST_DATABASE_URL=postgresql://postgres:SENHA@localhost:5432/studio_test pytest
```

## Segurança e Boas Práticas

* Nunca versione `.env`, `.venv/`, arquivos `*.pyc`/`__pycache__/` ou documentos com credenciais reais.
* Mantenha o repositório **Private** enquanto estiver em fase de ajustes/comercialização.
* Se alguma senha foi exposta, troque-a e gere uma nova `SECRET_KEY` (isso desloga todo mundo).
* Rode `pip-audit -r requirements.txt` de tempos em tempos para checar vulnerabilidades nas dependências.

## Próximos Passos Sugeridos

* Implementar OAuth 2.0 real do Google para cadastro de novos clientes (a simulação atual só funciona em `APP_ENV=development`).
* Configurar disparo automático de lembretes (scheduler/worker + API oficial do WhatsApp).
* Compilar o Tailwind no build em vez de usar `cdn.tailwindcss.com` (o CDN não é recomendado para produção).
