# STUDIO VITAL — Sistema de Agendamento (Andreia Vital Estética Facial)

Sistema web de agendamento online e painel profissional desenvolvido em **Flask + PostgreSQL**, focado em estética facial (sobrancelhas, epilação e cuidados faciais), com fluxo guiado para clientes, controle de disponibilidade, bloqueio de horários, lembretes e gestão de serviços.

> Repositório: `https://github.com/GabrielTargino/Sistema-de-agendamento.git`

---

## Funcionalidades

### Área do Cliente
- Seleção de serviços por categoria (**Todos**, **Sobrancelhas**, **Epilação**, **Facial**) com cálculo automático do total.
- Escolha de data e horários disponíveis (respeitando conflitos e bloqueios do estúdio).
- Autenticação (cadastro, login e simulação/integração de conta Google).
- Confirmação de agendamento com código, resumo e atalho para envio no WhatsApp.
- Consulta de **Meus Agendamentos**.

### Área Profissional (Admin)
- KPIs do dia, confirmados e receita prevista.
- **Agenda** com busca, filtros por data e status, conclusão e cancelamento.
- **Lembretes (1h)** com apoio para WhatsApp e execução via API.
- **Clientes** com histórico de atendimentos e total gasto.
- **Serviços & Preços** editáveis.
- **Bloqueios** de horários por data.

---

## Estrutura do Projeto

```text
studio_vital/
├── backend/
│   └── routes/
│       ├── auth_routes.py
│       ├── booking_routes.py
│       └── admin_routes.py
├── database/
│   ├── seed.sql
│   └── fix_services.sql
├── web/
│   ├── app.py
│   ├── static/
│   │   ├── css/
│   │   └── js/
│   │       └── app.js
│   └── templates/
│       └── index.html
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## Pré-requisitos

- **Python 3.10+**
- **PostgreSQL** (rodando localmente ou em nuvem)
- **Git**

---

## Como Rodar Localmente (Windows / CMD)

1. **Clone o repositório e entre na pasta do projeto:**
   ```cmd
   git clone https://github.com/GabrielTargino/Sistema-de-agendamento.git
   cd Sistema-de-agendamento\studio_vital
   ```

2. **Crie e ative o ambiente virtual:**
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. **Instale as dependências:**
   ```cmd
   pip install -r requirements.txt
   ```

4. **Configure as variáveis de ambiente:**
   Crie um arquivo `.env` na raiz de `studio_vital` (ele é ignorado pelo Git):
   ```env
   PYTHONPATH=.
   DATABASE_URL=postgresql://postgres:SUA_SENHA@localhost:5432/studio_vital
   ADMIN_EMAIL=admin@studiovital.com
   ADMIN_PASSWORD=troque_esta_senha
   STUDIO_WA=5581996763595
   ```

5. **Prepare o banco de dados PostgreSQL:**
   - Crie o banco `studio_vital`.
   - Execute `database/seed.sql` (ou `database/fix_services.sql` caso já exista tabela `services`).

6. **Suba o servidor Flask:**
   ```cmd
   set PYTHONPATH=.
   python web/app.py
   ```
   Acesse `http://127.0.0.1:5000`.

---

## Segurança e Boas Práticas

- Nunca versione `.env`, `.venv/`, arquivos `*.pyc`/`__pycache__/` ou documentos com credenciais reais.
- Mantenha o repositório **Private** enquanto estiver em fase de ajustes/comercialização e use credenciais fortes em produção.
- Se alguma senha foi exposta em commits antigos, rotacione as credenciais do PostgreSQL e do painel admin.

---

## Próximos Passos Sugeridos

- Adicionar `.env.example` sem valores sensíveis.
- Implementar OAuth 2.0 real do Google para cadastro de novos clientes.
- Configurar disparo automático de lembretes (scheduler/worker + API oficial do WhatsApp).