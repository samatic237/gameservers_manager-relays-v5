CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin BOOLEAN DEFAULT 0
);

CREATE TABLE IF NOT EXISTS servers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip_address TEXT UNIQUE NOT NULL,
    purpose TEXT NOT NULL,
    is_available BOOLEAN DEFAULT 1,
    current_cpu INTEGER DEFAULT 0,
    current_ram INTEGER DEFAULT 0,
    current_gpu INTEGER DEFAULT 0,
    current_network INTEGER DEFAULT 0,
    current_disk INTEGER DEFAULT 0,
    last_update TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_ip TEXT NOT NULL,
    nickname TEXT NOT NULL,
    server_id INTEGER NOT NULL,
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (server_id) REFERENCES servers (id) ON DELETE CASCADE
);

DROP TABLE IF EXISTS registration_limits;

CREATE TABLE registration_limits (
    ip_address TEXT PRIMARY KEY,
    request_count INTEGER DEFAULT 1,
    first_request_time TEXT NOT NULL,
    last_request_time TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS server_load_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_id INTEGER NOT NULL,
    cpu_value INTEGER NOT NULL,
    ram_value INTEGER NOT NULL,
    gpu_value INTEGER NOT NULL,
    network_value INTEGER NOT NULL,
    disk_value INTEGER NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (server_id) REFERENCES servers (id) ON DELETE CASCADE
);

-- Новая таблица для хранения истории данных сенсоров
CREATE TABLE IF NOT EXISTS sensor_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    temperature REAL,
    humidity REAL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Создаем индексы для ускорения запросов
CREATE INDEX IF NOT EXISTS idx_timestamp ON server_load_history (timestamp);
CREATE INDEX IF NOT EXISTS idx_server_timestamp ON server_load_history (server_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_sensor_timestamp ON sensor_history (timestamp);

CREATE TABLE IF NOT EXISTS relay_names (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arduino_ip TEXT NOT NULL,
    relay_id INTEGER NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(arduino_ip, relay_id)
);

-- Добавить несколько стандартных названий для примера
INSERT OR IGNORE INTO relay_names (arduino_ip, relay_id, name) VALUES
    ('127.0.0.1', 0, 'Основной свет'),
    ('127.0.0.1', 1, 'Вентиляция'),
    ('127.0.0.1', 2, 'Обогреватель'),
    ('127.0.0.1', 3, 'Полив растений'),
    ('127.0.0.1', 4, 'Кондиционер'),
    ('127.0.0.1', 5, 'Насос'),
    ('127.0.0.1', 6, 'Сигнализация'),
    ('127.0.0.1', 7, 'Розетка 1'),
    ('127.0.0.1', 8, 'Розетка 2'),
    ('127.0.0.1', 9, 'Резерв'),
    ('127.0.0.1', 10, 'Резерв'),
    ('127.0.0.1', 11, 'Резерв');

-- Начальные данные серверов
INSERT INTO servers (ip_address, purpose, is_available, current_cpu, current_ram, current_gpu, current_network, current_disk)
VALUES 
    ('192.168.1.8', 'WEB server', 1, 45, 60, 0, 25, 15);


CREATE TABLE IF NOT EXISTS blog_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    folder_name TEXT UNIQUE NOT NULL,
    views INTEGER DEFAULT 0,
    published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_published BOOLEAN DEFAULT 1,
    meta_description TEXT,
    tags TEXT
);

-- Индекс для поиска
CREATE INDEX IF NOT EXISTS idx_blog_published ON blog_posts (published_at, is_published);
CREATE INDEX IF NOT EXISTS idx_blog_slug ON blog_posts (slug);
CREATE INDEX IF NOT EXISTS idx_blog_title ON blog_posts (title);