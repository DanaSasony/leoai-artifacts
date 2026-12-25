CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('engineer', 'admin'))
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    revisionable INTEGER NOT NULL DEFAULT 0 CHECK (revisionable IN (0, 1)),
    metadata TEXT NOT NULL DEFAULT '{}' CHECK (json_type(metadata) = 'object'),
    locked_by INTEGER REFERENCES users(id),
    locked_at TEXT,
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK ((locked_by IS NULL) = (locked_at IS NULL))
);

CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id),
    number INTEGER NOT NULL CHECK (number >= 1),
    revision TEXT,
    filename TEXT NOT NULL,
    size INTEGER NOT NULL CHECK (size >= 0),
    sha256 TEXT NOT NULL,
    storage_path TEXT NOT NULL UNIQUE,
    prompt TEXT,
    parameters TEXT CHECK (parameters IS NULL OR json_valid(parameters)),
    comment TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (item_id, number),
    UNIQUE (item_id, revision)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    action TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS events_by_item ON events(item_id, id);

INSERT INTO users (id, name, role) VALUES
    (1, 'Alice', 'engineer'),
    (2, 'Bob', 'engineer'),
    (3, 'Morgan', 'admin')
ON CONFLICT (id) DO NOTHING;
