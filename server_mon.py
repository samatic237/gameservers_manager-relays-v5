import requests
import psutil
import time
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import base64
import hashlib
import json
from datetime import datetime
import threading

SERVER_ID = 1
CENTRAL_SERVER_URL = "http://127.0.0.1:5000/api/update_metrics"
SECRET_KEY = "x"

# Глобальные переменные для точного измерения сети
network_stats = {
    'samples': [],
    'last_bytes_sent': 0,
    'last_bytes_recv': 0,
    'last_time': time.time(),
    'lock': threading.Lock()
}

def encrypt_data(data: dict) -> str:
    """Шифрование данных с использованием AES"""
    json_data = json.dumps(data)
    key = hashlib.sha256(SECRET_KEY.encode()).digest()
    cipher = AES.new(key, AES.MODE_CBC)
    ct_bytes = cipher.encrypt(pad(json_data.encode(), AES.block_size))
    iv = cipher.iv
    encrypted_data = iv + ct_bytes
    return base64.b64encode(encrypted_data).decode('utf-8')

def collect_network_samples():
    """Сбор образцов сетевой активности каждую секунду"""
    global network_stats
    
    while True:
        try:
            net_io = psutil.net_io_counters()
            current_time = time.time()
            
            with network_stats['lock']:
                # Вычисляем скорость с момента последнего измерения
                time_diff = current_time - network_stats['last_time']
                if time_diff > 0:
                    bytes_sent_diff = net_io.bytes_sent - network_stats['last_bytes_sent']
                    bytes_recv_diff = net_io.bytes_recv - network_stats['last_bytes_recv']
                    total_bytes = bytes_sent_diff + bytes_recv_diff
                    
                    # Скорость в МБ/с
                    speed_mb_per_sec = total_bytes / (1024 * 1024) / time_diff
                    
                    # Добавляем в samples (храним последние 5 измерений)
                    network_stats['samples'].append(speed_mb_per_sec)
                    if len(network_stats['samples']) > 5:
                        network_stats['samples'].pop(0)
                    
                    # Обновляем последние значения
                    network_stats['last_bytes_sent'] = net_io.bytes_sent
                    network_stats['last_bytes_recv'] = net_io.bytes_recv
                    network_stats['last_time'] = current_time
                
        except Exception as e:
            print(f"Ошибка сбора сетевых образцов: {e}")
        
        time.sleep(1)

def get_network_speed():
    """Получаем среднюю скорость сети за последние 5 секунд"""
    global network_stats
    
    with network_stats['lock']:
        if not network_stats['samples']:
            return 0
        
        # Берем среднее значение из последних измерений
        avg_speed = sum(network_stats['samples']) / len(network_stats['samples'])
        return round(avg_speed, 2)

def get_server_metrics():
    """Получаем расширенную статистику сервера"""
    # CPU нагрузка
    cpu_load = psutil.cpu_percent(interval=1)
    
    # RAM использование
    ram_usage = psutil.virtual_memory().percent
    
    # GPU нагрузка (упрощенно)
    gpu_load = 0
    
    # Сетевая активность (МБ/с)
    network_speed = get_network_speed()
    
    # Для прогресс-бара нормализуем до 100 МБ/с
    network_usage = min(network_speed, 100)
    
    # Дисковая активность (%)
    disk_usage = psutil.disk_usage('/').percent
    
    return {
        "cpu": round(cpu_load),
        "ram": round(ram_usage),
        "gpu": round(gpu_load),
        "network": network_usage,
        "disk": round(disk_usage)
    }

def send_metrics_to_central():
    print("Запуск мониторинга сервера с улучшенным измерением сети...")
    
    # Запускаем поток для сбора сетевых образцов
    network_thread = threading.Thread(target=collect_network_samples, daemon=True)
    network_thread.start()
    
    # Даем время на сбор начальных данных
    time.sleep(2)
    
    while True:
        try:
            metrics = get_server_metrics()
            # Отправляем только метрики, время добавит сервер
            data = {
                "server_id": SERVER_ID,
                "cpu": metrics["cpu"],
                "ram": metrics["ram"],
                "gpu": metrics["gpu"],
                "network": metrics["network"],
                "disk": metrics["disk"]
            }
            
            encrypted_data = encrypt_data(data)
            
            response = requests.post(
                CENTRAL_SERVER_URL,
                json={"data": encrypted_data},
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code != 200:
                print(f"Ошибка отправки: {response.text}")
            else:
                current_time = datetime.now().strftime('%H:%M:%S')
                print(f"[{current_time}] Метрики отправлены: CPU={metrics['cpu']}%, RAM={metrics['ram']}%, "
                      f"Сеть={metrics['network']}%, Диск={metrics['disk']}%")
                
        except Exception as e:
            print(f"Ошибка: {str(e)}")
        
        time.sleep(5)

if __name__ == "__main__":
    send_metrics_to_central()