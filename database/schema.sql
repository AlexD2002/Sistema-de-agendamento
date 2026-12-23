CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'local',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price NUMERIC(10,2) NOT NULL,
    category TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    services_json JSONB NOT NULL,
    total NUMERIC(10,2) NOT NULL,
    status TEXT NOT NULL DEFAULT 'Confirmado',
    reminder_sent_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS blocked_slots (
    id SERIAL PRIMARY KEY,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    UNIQUE(date, time)
);

-- Um horário só pode ter UM agendamento ativo. Antes a checagem era só no Python
-- (verifica e depois insere), e duas pessoas clicando juntas reservavam o mesmo horário.
DO $$
BEGIN
    CREATE UNIQUE INDEX IF NOT EXISTS appointments_active_slot_uniq
        ON appointments (date, time) WHERE status <> 'Cancelado';
EXCEPTION WHEN unique_violation THEN
    RAISE WARNING 'Há agendamentos ativos duplicados no mesmo horário; o índice único não foi criado. Cancele os duplicados e reinicie o app.';
END $$;

CREATE INDEX IF NOT EXISTS appointments_user_idx ON appointments (user_id);
CREATE INDEX IF NOT EXISTS users_phone_digits_idx ON users ((regexp_replace(phone, '\D', '', 'g')));

-- Verificação em duas etapas (Google Authenticator / TOTP).
-- principal = 'admin' (painel profissional) ou 'user:<id>' (cliente).
CREATE TABLE IF NOT EXISTS mfa_totp (
    principal TEXT PRIMARY KEY,
    secret TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    last_used_step BIGINT NULL,
    failed_attempts INT NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    enabled_at TIMESTAMPTZ NULL
);
