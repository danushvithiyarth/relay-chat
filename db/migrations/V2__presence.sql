-- Who is connected right now. Shared in the database so every pod sees the same list.
CREATE TABLE presence (
    conn_id   UUID PRIMARY KEY,
    user_id   BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX presence_last_seen_idx ON presence (last_seen);
