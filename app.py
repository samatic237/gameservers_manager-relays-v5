from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify ,send_from_directory
import sqlite3
import hashlib
import os
import json
from threading import Thread
from functools import wraps
from config import Config
import time
import requests
from datetime import datetime, timedelta
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import base64
import zipfile
import json
import shutil
import os
from slugify import slugify
import re
import unicodedata

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = app.config['SECRET_KEY']
ARDUINO_IP = app.config['ARDUINO_IP']
ARDUINO_URL = app.config['ARDUINO_URL']

# Хэширование пароля
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# Декоратор для проверки авторизации
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('is_admin'):
            flash('Доступ запрещен. Требуется авторизация.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def create_slug(text):
    """Создание slug из текста без использования slugify"""
    # Приводим текст к нижнему регистру
    text = text.lower()
    
    # Удаляем диакритические знаки (акценты)
    text = unicodedata.normalize('NFKD', text)
    text = ''.join([c for c in text if not unicodedata.combining(c)])
    
    # Заменяем все не буквы/цифры на дефисы
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    
    # Удаляем дефисы в начале и конце
    text = text.strip('-')
    
    return text

def encrypt_data(data: dict) -> str:
    """Шифрование данных с использованием AES"""
    json_data = json.dumps(data)
    key = hashlib.sha256(app.config['SECRET_KEY'].encode()).digest()
    cipher = AES.new(key, AES.MODE_CBC)
    ct_bytes = cipher.encrypt(pad(json_data.encode(), AES.block_size))
    iv = cipher.iv
    encrypted_data = iv + ct_bytes
    return base64.b64encode(encrypted_data).decode('utf-8')

def decrypt_data(encrypted_data: str) -> dict:
    """Дешифрование данных с использованием AES"""
    encrypted_data = base64.b64decode(encrypted_data)
    iv = encrypted_data[:AES.block_size]
    ct = encrypted_data[AES.block_size:]
    key = hashlib.sha256(app.config['SECRET_KEY'].encode()).digest()
    cipher = AES.new(key, AES.MODE_CBC, iv=iv)
    pt = unpad(cipher.decrypt(ct), AES.block_size)
    return json.loads(pt.decode('utf-8'))

def get_db():
    """соединение с БД"""
    db = sqlite3.connect(app.config['DATABASE_PATH'])
    db.row_factory = sqlite3.Row
    return db

def init_db():
    """инициализация БД"""
    try:
        db = get_db()
        with app.open_resource('schema.sql') as f:
            db.cursor().executescript(f.read().decode('utf-8'))
        
        admin_count = db.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1").fetchone()[0]
        
        if admin_count == 0:
            hashed_pw = hash_password(app.config['ADMIN_PASSWORD'])
            db.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                ('admin', hashed_pw, 1)
            )
            db.commit()
            print("Создан администратор по умолчанию: admin/"+app.config['ADMIN_PASSWORD'])
    except Exception as e:
        print(f"Ошибка инициализации БД: {e}")
        raise
    finally:
        if 'db' in locals():
            db.close()

def check_db_exists():
    if not os.path.exists(app.config['DATABASE_PATH']):
        return False
    
    try:
        db = get_db()
        tables = db.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' 
            AND name IN ('servers', 'registrations', 'server_load_history', 'users', 'sensor_history')
        """).fetchall()
        return len(tables) == 5
    except:
        return False
    finally:
        db.close()

# Фоновая задача для сохранения данных сенсоров
def sensor_data_collector():
    """Фоновая задача для сбора данных с датчиков Arduino"""
    while True:
        try:
            # Получаем текущие данные с Arduino
            response = requests.get(f"{ARDUINO_URL}/api/status", timeout=5)
            arduino_data = response.json()
            
            temperature = arduino_data.get('temperature')
            humidity = arduino_data.get('humidity')
            
            # Сохраняем в БД только если есть данные
            if temperature is not None or humidity is not None:
                db = get_db()
                db.execute("""
                    INSERT INTO sensor_history (temperature, humidity, timestamp) 
                    VALUES (?, ?, datetime('now'))
                """, (temperature, humidity))
                
                # Чистим старые данные (оставляем последние 1000 записей)
                db.execute("""
                    DELETE FROM sensor_history 
                    WHERE id NOT IN (
                        SELECT id FROM sensor_history 
                        ORDER BY timestamp DESC 
                        LIMIT 1000
                    )
                """)
                db.commit()
                db.close()
                
                print(f"Collected sensors data: temp={temperature}, hum={humidity}")
                
        except Exception as e:
            print(f"Ошибка сбора данных сенсоров: {e}")
        
        time.sleep(10)  # Сохраняем каждые 30 секунд

def reset_limits_task():
    """Фоновая задача для сброса лимитов"""
    while True:
        try:
            with app.app_context():
                db = get_db()
                db.execute("DROP TABLE IF EXISTS registration_limits")
                db.execute("""CREATE TABLE registration_limits (
                    ip_address TEXT PRIMARY KEY,
                    request_count INTEGER DEFAULT 1,
                    first_request_time TEXT NOT NULL,
                    last_request_time TEXT NOT NULL
                    )""")
                db.commit()
                app.logger.info("Старые лимиты очищены")
        except Exception as e:
            app.logger.error(f"Ошибка сброса лимитов: {str(e)}", exc_info=True)
        finally:
            if db:
                db.close()
            time.sleep(3600*24)

@app.before_request
def ensure_db_exists():
    if not check_db_exists():
        os.makedirs(os.path.dirname(app.config['DATABASE_PATH']), exist_ok=True)
        init_db()
    posts_folder = app.config['POSTS_FOLDER']
    if not os.path.exists(posts_folder):
        os.makedirs(posts_folder, exist_ok=True)

@app.route('/api/update_metrics', methods=['POST'])
def update_metrics():
    """API для обновления расширенной статистики серверов"""
    try:
        encrypted_data = request.json.get('data')
        if not encrypted_data:
            return jsonify({"status": "error", "message": "No data provided"}), 400
            
        data = decrypt_data(encrypted_data)
        
        db = get_db()
        try:
            # Обновляем текущие метрики сервера
            db.execute("""
                UPDATE servers SET 
                current_cpu = ?, current_ram = ?, current_gpu = ?, 
                current_network = ?, current_disk = ?, last_update = datetime('now')
                WHERE id = ?
            """, (
                data['cpu'], data['ram'], data['gpu'],
                data['network'], data['disk'], data['server_id']
            ))
            
            # Добавляем новые значения в историю
            db.execute("""
                INSERT INTO server_load_history 
                (server_id, cpu_value, ram_value, gpu_value, network_value, disk_value, timestamp) 
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            """, (
                data['server_id'], data['cpu'], data['ram'], data['gpu'],
                data['network'], data['disk']
            ))
            
            # Чистим старые данные
            db.execute("""
                DELETE FROM server_load_history 
                WHERE id NOT IN (
                    SELECT id FROM server_load_history 
                    WHERE server_id = ? 
                    ORDER BY timestamp DESC 
                    LIMIT 10000
                ) AND server_id = ?
            """, (data['server_id'], data['server_id']))
            
            db.commit()
            return jsonify({"status": "success"})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500
        finally:
            db.close()
    except Exception as e:
        return jsonify({"status": "error", "message": "Decryption failed"}), 400

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        if not username or not password:
            flash('Заполните все поля', 'danger')
            return redirect(url_for('login'))
        
        try:
            db = get_db()
            user = db.execute(
                "SELECT id, username, password_hash, is_admin FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            
            if user and user['password_hash'] == hash_password(password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['is_admin'] = bool(user['is_admin'])
                session['is_authenticated'] = True
                
                next_page = request.args.get('next') or url_for('admin')
                flash('Вы успешно авторизовались', 'success')
                return redirect(next_page)
            else:
                flash('Неверные учетные данные', 'danger')
        except Exception as e:
            flash('Ошибка авторизации', 'danger')
            print(f"Ошибка: {e}")
        finally:
            if 'db' in locals():
                db.close()
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Вы вышли из системы', 'success')
    return redirect(url_for('index'))

@app.route('/admin')
@login_required
def admin():
    db = get_db()
    servers = db.execute("SELECT * FROM servers").fetchall()
    registrations = db.execute("""
        SELECT r.id, r.nickname, r.request_ip, r.registration_date, 
               s.ip_address, s.purpose 
        FROM registrations r 
        JOIN servers s ON r.server_id = s.id
        ORDER BY r.registration_date DESC
    """).fetchall()
    db.close()
    
    return render_template('admin.html', 
                         servers=servers, 
                         registrations=registrations,
                         arduino_ip=ARDUINO_IP)

@app.route('/admin/delete_server/<int:server_id>', methods=['POST'])
@login_required
def delete_server(server_id):
    db = get_db()
    try:
        server = db.execute(
            "SELECT id FROM servers WHERE id = ?", 
            (server_id,)
        ).fetchone()
        
        if not server:
            flash('Сервер не найден', 'danger')
            return redirect(url_for('admin'))
        
        registrations_count = db.execute(
            "SELECT COUNT(*) FROM registrations WHERE server_id = ?",
            (server_id,)
        ).fetchone()[0]
        
        if registrations_count > 0:
            flash('Нельзя удалить сервер с активными регистрациями', 'danger')
            return redirect(url_for('admin'))
        
        db.execute("DELETE FROM server_load_history WHERE server_id = ?", (server_id,))
        db.execute("DELETE FROM servers WHERE id = ?", (server_id,))
        db.commit()
        flash('Сервер успешно удален', 'success')
    except sqlite3.Error as e:
        db.rollback()
        flash(f'Ошибка при удалении сервера: {str(e)}', 'danger')
    finally:
        db.close()
    
    return redirect(url_for('admin'))

@app.route('/admin/add_server', methods=['POST'])
@login_required
def add_server():
    ip = request.form.get('ip_address', '').strip()
    purpose = request.form.get('purpose', '').strip()
    is_available = request.form.get('is_available') == 'on'
    
    if not ip or not purpose:
        flash('Заполните все обязательные поля', 'danger')
        return redirect(url_for('admin'))
    
    try:
        db = get_db()
        db.execute(
            "INSERT INTO servers (ip_address, purpose, is_available) VALUES (?, ?, ?)",
            (ip, purpose, is_available)
        )
        db.commit()
        flash('Сервер успешно добавлен', 'success')
    except sqlite3.IntegrityError:
        flash('Сервер с таким IP уже существует', 'danger')
    except Exception as e:
        flash(f'Ошибка при добавлении сервера: {str(e)}', 'danger')
    finally:
        db.close()
    
    return redirect(url_for('admin'))

@app.route('/admin/edit_server/<int:server_id>', methods=['GET', 'POST'])
@login_required
def edit_server(server_id):
    """Редактирование сервера"""
    db = get_db()
    
    if request.method == 'GET':
        # Получаем информацию о сервере
        server = db.execute(
            "SELECT * FROM servers WHERE id = ?", 
            (server_id,)
        ).fetchone()
        
        if not server:
            flash('Сервер не найден', 'danger')
            return redirect(url_for('admin'))
        
        return jsonify({
            'success': True,
            'server': {
                'id': server['id'],
                'ip_address': server['ip_address'],
                'purpose': server['purpose'],
                'is_available': bool(server['is_available'])
            }
        })
    
    elif request.method == 'POST':
        # Обновляем сервер
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'Нет данных'}), 400
        
        ip_address = data.get('ip_address', '').strip()
        purpose = data.get('purpose', '').strip()
        is_available = data.get('is_available', True)
        
        if not ip_address or not purpose:
            return jsonify({'success': False, 'error': 'Заполните все поля'}), 400
        
        try:
            # Проверяем, не занят ли IP другим сервером
            existing = db.execute(
                "SELECT id FROM servers WHERE ip_address = ? AND id != ?",
                (ip_address, server_id)
            ).fetchone()
            
            if existing:
                return jsonify({'success': False, 'error': 'Такой IP адрес уже используется другим сервером'}), 400
            
            # Обновляем сервер
            db.execute("""
                UPDATE servers 
                SET ip_address = ?, purpose = ?, is_available = ?
                WHERE id = ?
            """, (ip_address, purpose, is_available, server_id))
            db.commit()
            
            return jsonify({
                'success': True,
                'message': 'Сервер обновлен',
                'server': {
                    'id': server_id,
                    'ip_address': ip_address,
                    'purpose': purpose,
                    'is_available': is_available
                }
            })
            
        except sqlite3.Error as e:
            return jsonify({'success': False, 'error': f'Ошибка БД: {str(e)}'}), 500
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/admin/arduino')
@login_required
def arduino_control():
    # Получаем текущие данные с Arduino
    try:
        response = requests.get(f"{ARDUINO_URL}/api/status", timeout=5)
        arduino_data = response.json()
        # Убедимся, что все поля существуют
        if 'contactorToRelay' not in arduino_data:
            arduino_data['contactorToRelay'] = list(range(6))  # Default mapping: 0→0, 1→1, etc.
        if 'error' not in arduino_data:
            arduino_data['error'] = None
    except Exception as e:
        arduino_data = {
            'relays': [False] * 12,
            'contactors': [False] * 6,
            'contactorToRelay': list(range(6)),  # Контактор 0→реле 0, 1→1 и т.д.
            'temperature': None,
            'humidity': None,
            'error': str(e)
        }
    
    # Получаем названия реле из БД без привязки к IP
    db = get_db()
    try:
        names = db.execute("""
            SELECT relay_id, name, description 
            FROM relay_names 
            WHERE arduino_ip = 'default' OR arduino_ip = ? OR arduino_ip IS NULL OR arduino_ip = ''
            ORDER BY relay_id
        """, (ARDUINO_IP,)).fetchall()
        
        # Создаем словарь с названиями для шаблона
        relay_names = {}
        for row in names:
            relay_names[row['relay_id']] = {
                'name': row['name'],
                'description': row['description']
            }
    except Exception as e:
        print(f"Ошибка загрузки названий реле: {e}")
        relay_names = {}
    finally:
        db.close()
    
    # Если это асинхронный запрос, возвращаем JSON
    if request.args.get('async'):
        return jsonify(arduino_data)
    
    return render_template('admin_arduino.html', 
                         arduino_data=arduino_data,
                         relay_names=relay_names,  # Передаем названия в шаблон
                         arduino_ip=ARDUINO_IP,
                         now=datetime.now().strftime('%H:%M:%S'))

@app.route('/admin/arduino/sensor_history')
@login_required
def arduino_sensor_history():
    """API для получения истории данных сенсоров"""
    interval = request.args.get('interval', '1hour')
    
    time_filters = {
        '1min': "datetime('now', '-1 minute')",
        '5min': "datetime('now', '-5 minutes')", 
        '30min': "datetime('now', '-30 minutes')",
        '1hour': "datetime('now', '-1 hour')",
        '12hour': "datetime('now', '-12 hours')",
        '1day': "datetime('now', '-1 day')",
        '1month': "datetime('now', '-1 month')"
    }
    
    time_filter = time_filters.get(interval, "datetime('now', '-1 hour')")
    
    db = get_db()
    try:
        history = db.execute(f"""
            SELECT temperature, humidity, strftime('%H:%M', timestamp) as display_time
            FROM sensor_history
            WHERE timestamp >= {time_filter}
            ORDER BY timestamp
        """).fetchall()
        
        # Ограничиваем количество точек на сервере
        limited_history = limit_data_points(history, 200)
        
        sensor_data = {
            'labels': [row['display_time'] for row in limited_history],
            'temperature': [row['temperature'] if row['temperature'] is not None else None for row in limited_history],
            'humidity': [row['humidity'] if row['humidity'] is not None else None for row in limited_history]
        }
        return json.dumps(sensor_data)
    finally:
        db.close()

@app.route('/admin/arduino/control_ajax', methods=['POST'])
@login_required
def arduino_relay_control_ajax():
    """AJAX управление реле на Arduino"""
    try:
        relay_id = request.form.get('relay_id')
        action = request.form.get('action')
        
        if not relay_id or not action:
            return jsonify({
                'success': False,
                'message': 'Не указаны relay_id или action'
            }), 400
        
        # Отправляем команду на Arduino
        print(f"Отправка команды на Arduino: relay={relay_id}, action={action}")
        response = requests.get(f"{ARDUINO_URL}/api/relay{relay_id}?action={action}", timeout=5)
        
        if response.status_code == 200:
            # Получаем обновленное состояние Arduino
            arduino_response = requests.get(f"{ARDUINO_URL}/api/status", timeout=5)
            arduino_data = arduino_response.json()
            
            # Определяем текущее состояние реле и контакторов
            relay_state = arduino_data['relays'][int(relay_id)]
            
            # Находим связанные контакторы для этого реле
            contactor_states = {}
            if 'contactorToRelay' in arduino_data:
                for cont_id, rel_id in enumerate(arduino_data['contactorToRelay']):
                    if rel_id == int(relay_id):
                        contactor_states[cont_id] = arduino_data['contactors'][cont_id]
            
            return jsonify({
                'success': True,
                'message': f'Реле {relay_id} {action}',
                'relay_state': relay_state,
                'contactor_states': contactor_states,
                'all_relays': arduino_data['relays'],
                'all_contactors': arduino_data['contactors']
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Ошибка управления реле'
            }), 400
            
    except requests.exceptions.Timeout:
        return jsonify({
            'success': False,
            'message': 'Таймаут подключения к Arduino'
        }), 500
    except requests.exceptions.ConnectionError:
        return jsonify({
            'success': False,
            'message': 'Невозможно подключиться к Arduino'
        }), 500
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Ошибка подключения к Arduino: {str(e)}'
        }), 500

@app.route('/admin/arduino/control', methods=['POST'])
@login_required
def arduino_relay_control():
    try:
        relay_id = request.form.get('relay_id')
        action = request.form.get('action')
        
        response = requests.get(f"{ARDUINO_URL}/api/relay{relay_id}?action={action}", timeout=5)
        
        if response.status_code == 200:
            flash(f'Реле {relay_id} {action}', 'success')
        else:
            flash('Ошибка управления реле', 'danger')
            
    except Exception as e:
        flash(f'Ошибка подключения к Arduino: {str(e)}', 'danger')
    
    return redirect(url_for('arduino_control'))

@app.route('/admin/arduino/relay_names', methods=['GET', 'POST'])
@login_required
def arduino_relay_names():
    """API для получения и обновления названий реле"""
    if request.method == 'GET':
        db = get_db()
        try:
            names = db.execute("""
                SELECT relay_id, name, description 
                FROM relay_names 
                WHERE arduino_ip = ?
                ORDER BY relay_id
            """, (ARDUINO_IP,)).fetchall()
            
            # Формируем словарь для удобства использования
            names_dict = {}
            for row in names:
                names_dict[row['relay_id']] = {
                    'name': row['name'],
                    'description': row['description']
                }
            
            return jsonify(names_dict)
        finally:
            db.close()
    
    elif request.method == 'POST':
        data = request.get_json()
        relay_id = data.get('relay_id')
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        
        if relay_id is None:
            return jsonify({'success': False, 'error': 'No relay_id provided'}), 400
        
        try:
            db = get_db()
            # Обновляем или создаем запись
            db.execute("""
                INSERT OR REPLACE INTO relay_names 
                (arduino_ip, relay_id, name, description, updated_at) 
                VALUES (?, ?, ?, ?, datetime('now'))
            """, (ARDUINO_IP, relay_id, name, description))
            db.commit()
            
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
        finally:
            db.close()

@app.route('/admin/arduino/relay_names/<int:relay_id>', methods=['DELETE'])
@login_required
def delete_relay_name(relay_id):
    """Удалить название реле"""
    try:
        db = get_db()
        db.execute(
            "DELETE FROM relay_names WHERE arduino_ip = ? AND relay_id = ?",
            (ARDUINO_IP, relay_id)
        )
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        db.close()

@app.route('/')
def index():
    db = get_db()
    try:
        servers = db.execute("SELECT * FROM servers").fetchall()
        return render_template('index.html', servers=servers)
    finally:
        db.close()

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/get_metrics_data/<int:server_id>')
def get_metrics_data(server_id):
    interval = request.args.get('interval', '1hour')
    
    time_filters = {
        '1min': "datetime('now', '-1 minute')",
        '5min': "datetime('now', '-5 minutes')", 
        '30min': "datetime('now', '-30 minutes')",
        '1hour': "datetime('now', '-1 hour')",
        '12hour': "datetime('now', '-12 hours')",
        '1day': "datetime('now', '-1 day')",
        '1month': "datetime('now', '-1 month')"
    }
    
    time_filter = time_filters.get(interval, "datetime('now', '-1 hour')")
    
    db = get_db()
    try:
        # Получаем все данные
        history = db.execute(f"""
            SELECT cpu_value, ram_value, gpu_value, network_value, disk_value,
                   strftime('%H:%M', timestamp) as display_time
            FROM server_load_history
            WHERE server_id = ? AND timestamp >= {time_filter}
            ORDER BY timestamp
        """, (server_id,)).fetchall()
        
        # Ограничиваем количество точек на сервере (максимум 200)
        limited_history = limit_data_points(history, 200)
        
        metrics_data = {
            'labels': [row['display_time'] for row in limited_history],
            'cpu': [row['cpu_value'] for row in limited_history],
            'ram': [row['ram_value'] for row in limited_history],
            'gpu': [row['gpu_value'] for row in limited_history],
            'network': [row['network_value'] for row in limited_history],
            'disk': [row['disk_value'] for row in limited_history]
        }
        return json.dumps(metrics_data)
    finally:
        db.close()

def limit_data_points(data, max_points=200):
    """Ограничивает количество точек данных на сервере"""
    if len(data) <= max_points:
        return data
    
    step = len(data) / max_points
    result = []
    
    # Всегда включаем первую точку
    result.append(data[0])
    
    # Равномерно выбираем точки
    for i in range(1, max_points - 1):
        index = int(i * step)
        if index < len(data):
            result.append(data[index])
    
    # Всегда включаем последнюю точку
    if len(data) > 1:
        result.append(data[-1])
    
    return result

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        ip = request.remote_addr
        nickname = request.form.get('nickname', '').strip()
        server_id = request.form.get('server_id', '')
        
        if not nickname or not server_id:
            flash('Заполните все поля', 'danger')
            return redirect(url_for('register'))
            
        try:
            db = get_db()
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            limit = db.execute(
                """SELECT request_count, 
                          julianday('now') - julianday(first_request_time) as days_passed
                   FROM registration_limits 
                   WHERE ip_address = ?""",
                (ip,)
            ).fetchone()
            
            if limit:
                if limit['days_passed'] < 1 and \
                   limit['request_count'] >= app.config['REGISTRATION_LIMITS']['MAX_REQUESTS_PER_DAY']:
                    flash('Превышен лимит заявок за сутки', 'danger')
                    return redirect(url_for('register'))
                
                db.execute(
                    """UPDATE registration_limits 
                    SET request_count = request_count + 1, 
                        last_request_time = ? 
                    WHERE ip_address = ?""",
                    (now, ip)
                )
            else:
                db.execute(
                    """INSERT INTO registration_limits 
                    (ip_address, first_request_time, last_request_time) 
                    VALUES (?, ?, ?)""",
                    (ip, now, now)
                )
            
            if len(nickname) < 3 or len(nickname) > 80:
                flash('Никнейм должен быть от 3 до 80 символов', 'danger')
                return redirect(url_for('register'))
            
            server = db.execute(
                "SELECT id FROM servers WHERE id = ? AND is_available = 1",
                (server_id,)
            ).fetchone()
            
            if not server:
                flash('Выбранный сервер недоступен', 'danger')
                return redirect(url_for('register'))
            
            db.execute(
                "INSERT INTO registrations (request_ip, nickname, server_id) VALUES (?, ?, ?)",
                (ip, nickname, server_id)
            )
            
            db.commit()
            flash('Заявка успешно отправлена!', 'success')
            return redirect(url_for('register'))
            
        except sqlite3.Error as e:
            db.rollback()
            flash('Ошибка базы данных при обработке заявки', 'danger')
            app.logger.error(f"DB error in registration: {str(e)}", exc_info=True)
        except Exception as e:
            flash('Неожиданная ошибка', 'danger')
            app.logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        finally:
            if db:
                db.close()
    
    try:
        db = get_db()
        servers = db.execute("SELECT * FROM servers WHERE is_available = 1").fetchall()
        return render_template('register.html', servers=servers)
    except Exception as e:
        flash('Ошибка загрузки списка серверов', 'danger')
        app.logger.error(f"Server list error: {str(e)}", exc_info=True)
        return redirect(url_for('index'))
    finally:
        if db:
            db.close()

@app.route('/admin/toggle_server/<int:server_id>', methods=['POST'])
@login_required
def toggle_server(server_id):
    db = get_db()
    try:
        server = db.execute(
            "SELECT is_available FROM servers WHERE id = ?",
            (server_id,)
        ).fetchone()
        
        if server:
            new_status = not server['is_available']
            db.execute(
                "UPDATE servers SET is_available = ? WHERE id = ?",
                (new_status, server_id)
            )
            db.commit()
            flash('Статус сервера обновлен', 'success')
    except sqlite3.Error as e:
        flash('Ошибка при изменении статуса сервера', 'error')
        print(f"Database error: {e}")
    finally:
        db.close()
    return redirect(url_for('admin'))

@app.route('/admin/delete_registration/<int:reg_id>', methods=['POST'])
@login_required
def delete_registration(reg_id):
    db = get_db()
    try:
        db.execute("DELETE FROM registrations WHERE id = ?", (reg_id,))
        db.commit()
        flash('Заявка успешно удалена', 'success')
    except sqlite3.Error as e:
        flash('Ошибка при удалении заявки', 'error')
        print(f"Database error: {e}")
    finally:
        db.close()
    return redirect(url_for('admin'))

@app.route('/admin/blog')
@login_required
def admin_blog():
    """Админка блога"""
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    db = get_db()
    
    # Получаем общее количество постов
    total_posts = db.execute("SELECT COUNT(*) FROM blog_posts").fetchone()[0]
    total_pages = (total_posts + per_page - 1) // per_page
    
    # Получаем посты для текущей страницы
    offset = (page - 1) * per_page
    posts = db.execute("""
        SELECT * FROM blog_posts 
        ORDER BY published_at DESC 
        LIMIT ? OFFSET ?
    """, (per_page, offset)).fetchall()
    
    return render_template('admin_blog.html', 
                         posts=posts,
                         current_page=page,
                         total_pages=total_pages)

@app.route('/admin/blog/upload', methods=['POST'])
@login_required
def upload_blog_post():
    """Загрузка архива с постом"""
    if 'blog_archive' not in request.files:
        flash('Файл не выбран', 'danger')
        return redirect(url_for('admin_blog'))
    
    file = request.files['blog_archive']
    if file.filename == '':
        flash('Файл не выбран', 'danger')
        return redirect(url_for('admin_blog'))
    
    if not file.filename.endswith('.zip'):
        flash('Файл должен быть в формате ZIP', 'danger')
        return redirect(url_for('admin_blog'))
    
    try:
        # Создаем временную директорию
        temp_dir = os.path.join(app.instance_path, 'temp')
        os.makedirs(temp_dir, exist_ok=True)
        
        # Сохраняем архив
        archive_path = os.path.join(temp_dir, file.filename)
        file.save(archive_path)
        
        # Распаковываем архив
        with zipfile.ZipFile(archive_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        
        # Читаем метаданные
        meta_path = os.path.join(temp_dir, 'meta.json')
        if not os.path.exists(meta_path):
            raise ValueError('Файл meta.json не найден в архиве')
        
        with open(meta_path, 'r', encoding='utf-8') as f:
            meta = json.load(f)
        
        # Проверяем обязательные поля
        if 'title' not in meta:
            raise ValueError('В meta.json отсутствует поле "title"')
        
        # Создаем slug
        slug = create_slug(meta['title'])
        
        # Создаем уникальное имя папки
        import time
        timestamp = int(time.time())
        folder_name = f"{slug}-{timestamp}"
        post_folder = app.config['POSTS_FOLDER'] / folder_name
        
        # Проверяем, не существует ли уже такой slug
        db = get_db()
        existing = db.execute("SELECT id FROM blog_posts WHERE slug = ?", (slug,)).fetchone()
        if existing:
            # Добавляем суффикс если slug уже существует
            slug = f"{slug}-{timestamp % 10000}"
            folder_name = f"{slug}-{timestamp}"
            post_folder = app.config['POSTS_FOLDER'] / folder_name
        
        # Создаем папку для поста
        os.makedirs(post_folder, exist_ok=True)
        
        # Копируем файлы
        for item in os.listdir(temp_dir):
            src = os.path.join(temp_dir, item)
            dst = os.path.join(post_folder, item)
            
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        
        # Преобразуем HTML контент - заменяем относительные пути
        post_html_path = post_folder / 'post.html'
        if os.path.exists(post_html_path):
            with open(post_html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            replacements = [
                # Заменяем src и href с content/
                (r'src="content/([^"]+)"', r'src="{{ content_folder }}\1"'),
                (r'href="content/([^"]+)"', r'href="{{ content_folder }}\1"'),
                (r"src='content/([^']+)'", r"src='{{ content_folder }}\1'"),
                (r"href='content/([^']+)'", r"href='{{ content_folder }}\1'"),

                # Заменяем src и href с assets/ (альтернативное название папки)
                (r'src="assets/([^"]+)"', r'src="{{ content_folder }}\1"'),
                (r'href="assets/([^"]+)"', r'href="{{ content_folder }}\1"'),

                # Заменяем относительные пути без кавычек (редкий случай)
                (r'src=content/(\S+)', r'src="{{ content_folder }}\1"'),
            ]

            import re
            for pattern, replacement in replacements:
                html_content = re.sub(pattern, replacement, html_content)

            # Также добавляем в контент пример использования других переменных
            # (комментарий, который можно удалить)
            if "<!-- Available variables -->" not in html_content:
                html_content = html_content.replace(
                    "</body>",
                    """<!-- 
                    Available variables in this post:
                    {{ content_folder }} - путь к папке content (/posts/folder/content/)
                    {{ post_folder }} - путь к папке поста (/posts/folder/)
                    {{ post_title }} - заголовок поста
                    {{ site_name }} - название сайта
                    {{ site_url }} - URL сайта
                    {{ current_year }} - текущий год
                    {{ post_description }} - описание поста
                    {{ post_tags }} - теги поста
                    {{ post_slug }} - URL-идентификатор поста
                    {{ post_id }} - ID поста
                    {{ post_views }} - количество просмотров
                    -->
                    </body>"""
                )

            with open(post_html_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
        
        # Подготавливаем дату публикации
        published_date = meta.get('published_at')
        if not published_date:
            published_date = datetime.now()
        else:
            try:
                date_formats = ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d']
                parsed_date = None
                for fmt in date_formats:
                    try:
                        parsed_date = datetime.strptime(published_date, fmt)
                        break
                    except ValueError:
                        continue
                if parsed_date:
                    published_date = parsed_date
                else:
                    published_date = datetime.now()
            except:
                published_date = datetime.now()
        
        # Форматируем дату для хранения в БД
        db_date = published_date.strftime('%Y-%m-%d %H:%M:%S')
        
        # Подготавливаем теги
        tags = meta.get('tags', [])
        if isinstance(tags, list):
            tags_str = ','.join(tags)
        else:
            tags_str = str(tags)
        
        # Сохраняем в БД
        db.execute("""
            INSERT INTO blog_posts 
            (title, slug, folder_name, meta_description, tags, published_at) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            meta['title'],
            slug,
            folder_name,
            meta.get('description', ''),
            tags_str,
            db_date
        ))
        db.commit()
        
        flash(f'Пост "{meta["title"]}" успешно загружен', 'success')
        
    except zipfile.BadZipFile:
        flash('Некорректный ZIP архив', 'danger')
    except json.JSONDecodeError:
        flash('Ошибка в формате meta.json', 'danger')
    except Exception as e:
        flash(f'Ошибка при загрузке поста: {str(e)}', 'danger')
        import traceback
        traceback.print_exc()
    
    finally:
        # Очищаем временные файлы
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
    
    return redirect(url_for('admin_blog'))

@app.route('/admin/blog/delete/<int:post_id>', methods=['POST'])
@login_required
def delete_blog_post(post_id):
    """Удаление поста"""
    try:
        db = get_db()
        
        # Получаем информацию о посте
        post = db.execute("SELECT folder_name FROM blog_posts WHERE id = ?", (post_id,)).fetchone()
        
        if not post:
            flash('Пост не найден', 'danger')
            return redirect(url_for('admin_blog'))
        
        # Удаляем папку с файлами
        post_folder = app.config['POSTS_FOLDER'] / post['folder_name']
        if os.path.exists(post_folder):
            shutil.rmtree(post_folder)
        
        # Удаляем запись из БД
        db.execute("DELETE FROM blog_posts WHERE id = ?", (post_id,))
        db.commit()
        
        flash('Пост успешно удален', 'success')
        
    except Exception as e:
        flash(f'Ошибка при удалении поста: {str(e)}', 'danger')
    
    return redirect(url_for('admin_blog'))

@app.route('/admin/blog/edit/<int:post_id>')
@login_required
def edit_blog_post(post_id):
    """Редактирование поста"""
    db = get_db()
    post = db.execute("SELECT * FROM blog_posts WHERE id = ?", (post_id,)).fetchone()
    
    if not post:
        flash('Пост не найден', 'danger')
        return redirect(url_for('admin_blog'))
    
    # Читаем текущий HTML контент
    post_file = app.config['POSTS_FOLDER'] / post['folder_name'] / 'post.html'
    if os.path.exists(post_file):
        with open(post_file, 'r', encoding='utf-8') as f:
            content = f.read()
    else:
        content = ""
    
    return render_template('edit_blog_post.html', post=post, content=content)

@app.route('/admin/blog/update/<int:post_id>', methods=['POST'])
@login_required
def update_blog_post(post_id):
    """Обновление поста"""
    try:
        title = request.form.get('title')
        meta_description = request.form.get('meta_description')
        tags = request.form.get('tags', '')
        content = request.form.get('content')
        
        is_published = request.form.get('is_published') == 'on'
        
        if not title:
            flash('Название обязательно', 'danger')
            return redirect(url_for('edit_blog_post', post_id=post_id))
        
        db = get_db()
        
        # Обновляем в БД
        db.execute("""
            UPDATE blog_posts 
            SET title = ?, meta_description = ?, tags = ?, is_published = ?
            WHERE id = ?
        """, (title, meta_description, tags, is_published, post_id))
        
        # Обновляем HTML файл
        post = db.execute("SELECT folder_name FROM blog_posts WHERE id = ?", (post_id,)).fetchone()
        if post:
            post_file = app.config['POSTS_FOLDER'] / post['folder_name'] / 'post.html'
            with open(post_file, 'w', encoding='utf-8') as f:
                f.write(content)
        
        db.commit()
        flash('Пост обновлен', 'success')
        
    except Exception as e:
        flash(f'Ошибка при обновлении: {str(e)}', 'danger')
    
    return redirect(url_for('admin_blog'))

@app.route('/blog')
def blog():
    """Главная страница блога"""
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    per_page = app.config['BLOG_POSTS_PER_PAGE']
    
    db = get_db()
    
    # Формируем запрос в зависимости от поиска
    if search:
        query = """
            SELECT * FROM blog_posts 
            WHERE is_published = 1 AND title LIKE ?
            ORDER BY published_at DESC
        """
        count_query = "SELECT COUNT(*) FROM blog_posts WHERE is_published = 1 AND title LIKE ?"
        params = (f'%{search}%',)
    else:
        query = """
            SELECT * FROM blog_posts 
            WHERE is_published = 1 
            ORDER BY published_at DESC
        """
        count_query = "SELECT COUNT(*) FROM blog_posts WHERE is_published = 1"
        params = ()
    
    # Получаем общее количество
    total_posts = db.execute(count_query, params).fetchone()[0]
    total_pages = (total_posts + per_page - 1) // per_page
    
    # Получаем посты для текущей страницы
    offset = (page - 1) * per_page
    posts = db.execute(f"{query} LIMIT ? OFFSET ?", (*params, per_page, offset)).fetchall()
    
    # Преобразуем посты в список словарей и добавляем объекты datetime
    posts_list = []
    for post in posts:
        post_dict = dict(post)
        
        # Преобразуем строку даты в объект datetime
        published_at_str = post_dict['published_at']
        try:
            if 'T' in published_at_str:
                published_date = datetime.fromisoformat(published_at_str.replace('Z', '+00:00'))
            else:
                published_date = datetime.strptime(published_at_str, '%Y-%m-%d %H:%M:%S')
        except:
            published_date = datetime.now()
        
        post_dict['published_date'] = published_date
        
        # Проверяем наличие обложки
        cover_path = app.config['POSTS_FOLDER'] / post_dict['folder_name'] / 'content' / 'cover.jpg'
        post_dict['has_cover'] = os.path.exists(cover_path)
        
        posts_list.append(post_dict)
    
    return render_template('blog.html',
                         posts=posts_list,
                         current_page=page,
                         total_pages=total_pages,
                         search_query=search)

@app.route('/blog/<slug>')
def view_blog_post(slug):
    """Просмотр конкретного поста"""
    db = get_db()
    
    # Получаем пост
    post = db.execute("SELECT * FROM blog_posts WHERE slug = ?", (slug,)).fetchone()
    
    if not post or not post['is_published']:
        flash('Пост не найден', 'danger')
        return redirect(url_for('blog'))
    
    # Увеличиваем счетчик просмотров
    db.execute("UPDATE blog_posts SET views = views + 1 WHERE id = ?", (post['id'],))
    db.commit()
    
    # Читаем HTML контент
    post_file = app.config['POSTS_FOLDER'] / post['folder_name'] / 'post.html'
    if os.path.exists(post_file):
        with open(post_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Создаем словарь замен для переменных
        replacements = {
            # Основные переменные
            '{{ content_folder }}': f'/posts/{post["folder_name"]}/content/',
            '{{ post_folder }}': f'/posts/{post["folder_name"]}/',
            '{{ post_title }}': post['title'],
            
            # Системные переменные
            '{{ site_name }}': 'SAMATIC Servers',
            '{{ site_url }}': request.host_url.rstrip('/'),
            '{{ current_year }}': str(datetime.now().year),
            
            # Мета-информация поста
            '{{ post_description }}': post['meta_description'] or '',
            '{{ post_tags }}': post['tags'] or '',
            '{{ post_slug }}': post['slug'],
            '{{ post_id }}': str(post['id']),
            '{{ post_views }}': str(post['views'] + 1),
        }
        
        # Выполняем все замены
        for placeholder, value in replacements.items():
            content = content.replace(placeholder, value)
        
        # Дополнительно: заменяем устаревшие или альтернативные варианты
        # (на случай, если кто-то использует другой синтаксис)
        alt_replacements = {
            '{% content_folder %}': f'/posts/{post["folder_name"]}/content/',
            '{% post_folder %}': f'/posts/{post["folder_name"]}/',
            '[[content_folder]]': f'/posts/{post["folder_name"]}/content/',
            '[[post_folder]]': f'/posts/{post["folder_name"]}/',
        }
        
        for placeholder, value in alt_replacements.items():
            content = content.replace(placeholder, value)
            
    else:
        content = "<p>Контент поста не найден</p>"
    
    # Преобразуем дату публикации
    try:
        published_date = datetime.strptime(post['published_at'], '%Y-%m-%d %H:%M:%S')
    except:
        try:
            published_date = datetime.strptime(post['published_at'], '%Y-%m-%d')
        except:
            published_date = datetime.now()
    
    return render_template('view_blog_post.html',
                         post=post,
                         content=content,
                         published_date=published_date)

@app.route('/posts/<path:path>')
def serve_post_files(path):
    """Сервис для обслуживания файлов постов"""
    posts_folder = app.config['POSTS_FOLDER']
    return send_from_directory(posts_folder, path)


if __name__ == '__main__':
    os.makedirs(os.path.dirname(app.config['DATABASE_PATH']), exist_ok=True)
    if not check_db_exists():
        print("Инициализация новой БД...")
        init_db()
    Thread(target=reset_limits_task, daemon=True).start()
    Thread(target=sensor_data_collector, daemon=True).start()
    app.run(host='0.0.0.0', debug=False, port=app.config["PORT"])