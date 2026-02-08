from flask import Flask, request, jsonify
import threading
import time
import random
import json
from datetime import datetime

app = Flask(__name__)

# --- Состояния системы ---
relay_states = [False] * 12
contactor_states = [False] * 6
contactor_to_relay = [4]  # Контактор 0 привязан к реле 4
temperature = 25.0
humidity = 50.0

# --- Эмуляция дисплея ---
display_digits = [0b11111111] * 6

# --- Флаги для управления потоками ---
running = True

def dht_sensor_emulator():
    """Эмулятор датчика DHT11"""
    global temperature, humidity
    while running:
        # Случайные колебания температуры и влажности
        temperature += random.uniform(-0.5, 0.5)
        temperature = max(-10, min(40, temperature))  # Ограничение диапазона
        
        humidity += random.uniform(-2, 2)
        humidity = max(20, min(80, humidity))  # Ограничение диапазона
        
        time.sleep(2)

def display_emulator():
    """Эмулятор обновления дисплея"""
    while running:
        update_display()
        time.sleep(2)

def update_display():
    """Обновление виртуального дисплея"""
    global display_digits
    
    # Очистка дисплея
    display_digits = [0b11111111] * 6
    
    # Влажность (первые 3 цифры)
    hum_int = int(humidity)
    display_digits[0] = get_digit_pattern(hum_int // 100)
    display_digits[1] = get_digit_pattern((hum_int // 10) % 10)
    display_digits[2] = get_digit_pattern(hum_int % 10)
    
    # Температура (последние 3 цифры)
    temp_int = int(temperature)
    temp_frac = int((temperature - temp_int) * 10)
    
    if temperature < 0:
        temp_abs = abs(temp_int)
        display_digits[3] = 0b10111111  # Минус
        if temp_abs < 10:
            display_digits[5] = get_digit_pattern(temp_abs)
        else:
            display_digits[4] = get_digit_pattern(temp_abs // 10)
            display_digits[5] = get_digit_pattern(temp_abs % 10)
    else:
        if temp_int < 10:
            display_digits[4] = get_digit_pattern(temp_int) & 0b01111111  # С точкой
            display_digits[5] = get_digit_pattern(temp_frac)
        else:
            display_digits[3] = get_digit_pattern(temp_int // 10)
            display_digits[4] = get_digit_pattern(temp_int % 10) & 0b01111111  # С точкой
            display_digits[5] = get_digit_pattern(temp_frac)
    
    print(f"Дисплей: Влажность {humidity:.1f}% | Температура {temperature:.1f}°C")

def get_digit_pattern(digit):
    """Получение паттерна для цифры"""
    patterns = [
        0b11000000, 0b11111001, 0b10100100, 0b10110000,
        0b10011001, 0b10010010, 0b10000010, 0b11111000,
        0b10000000, 0b10010000, 0b11111111, 0b11111111,
        0b11111111, 0b11111111, 0b11111111, 0b11111111
    ]
    return patterns[digit] if 0 <= digit <= 15 else 0b11111111

def contactor_emulator():
    """Эмулятор работы контакторов"""
    global contactor_states
    while running:
        for i in range(len(contactor_states)):
            # Контактор следует за состоянием соответствующего реле
            if i < len(contactor_to_relay):
                relay_index = contactor_to_relay[i]
                if relay_index < len(relay_states):
                    # Добавляем небольшую задержку для реалистичности
                    contactor_states[i] = relay_states[relay_index]
        
        time.sleep(0.1)

@app.route('/')
def main_page():
    """Главная страница веб-интерфейса"""
    html = f'''
    <!DOCTYPE HTML>
    <html>
    <head>
        <meta charset='UTF-8'>
        <meta name='viewport' content='width=device-width, initial-scale=1.0'>
        <title>Умный гараж - Эмулятор</title>
        <style>
            body {{ font-family: Arial; margin: 20px; background: #f0f0f0; }}
            .container {{ max-width: 1000px; margin: 0 auto; background: #fff; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
            .sensor-data {{ background: #e3f2fd; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
            .relay-grid {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin-bottom: 20px; }}
            .relay-control {{ background: #f5f5f5; padding: 15px; border-radius: 5px; position: relative; }}
            .relay-on {{ background: #d4edda; border-left: 4px solid #28a745; }}
            .relay-off {{ background: #f8d7da; border-left: 4px solid #dc3545; }}
            .btn {{ padding: 8px 16px; margin: 3px; border: none; border-radius: 5px; cursor: pointer; font-size: 13px; }}
            .btn-on {{ background: #4caf50; color: #fff; }}
            .btn-off {{ background: #f44336; color: #fff; }}
            .btn-toggle {{ background: #2196f3; color: #fff; }}
            .status {{ display: inline-block; width: 90px; font-weight: bold; font-size: 13px; }}
            .status-on {{ color: #4caf50; }}
            .status-off {{ color: #f44336; }}
            .contactor-indicator {{ position: absolute; top: 10px; right: 10px; padding: 3px 8px; border-radius: 10px; font-size: 10px; font-weight: bold; color: #fff; }}
            .contactor-on {{ background: #28a745; }}
            .contactor-off {{ background: #6c757d; }}
            .mismatch-warning {{ background: #ffc107; color: #856404; padding: 3px 8px; border-radius: 3px; font-size: 11px; margin-top: 5px; }}
            .info-box {{ background: #fff3cd; padding: 15px; border-radius: 5px; margin-top: 20px; }}
            .loading {{ color: #2196f3; margin-left: 10px; }}
            @media (max-width: 800px) {{ .relay-grid {{ grid-template-columns: 1fr 1fr; }} }}
            @media (max-width: 500px) {{ .relay-grid {{ grid-template-columns: 1fr; }} }}
        </style>
    </head>
    <body>
        <div class='container'>
            <h2>🔧 Умный гараж - Эмулятор Python</h2>
            
            <div class='sensor-data'>
                <h3>📊 Данные с датчиков</h3>
                <p><strong>Температура:</strong> <span id='temperature'>{temperature:.1f}</span> °C</p>
                <p><strong>Влажность:</strong> <span id='humidity'>{humidity:.1f}</span> %</p>
                <button class='btn' onclick='updateSensors()'>Обновить</button>
            </div>
            
            <h3>⚡ Управление реле</h3>
            <div class='relay-grid'>
    '''
    
    # Генерация реле
    for i in range(12):
        relay_class = "relay-on" if relay_states[i] else "relay-off"
        status_class = "status-on" if relay_states[i] else "status-off"
        status_text = "ВКЛЮЧЕНО" if relay_states[i] else "ВЫКЛЮЧЕНО"
        
        html += f'''
                <div class='relay-control {relay_class}' id='relay{i}'>
        '''
        
        # Контакторы для этого реле
        for j in range(len(contactor_to_relay)):
            if contactor_to_relay[j] == i:
                contactor_class = "contactor-on" if contactor_states[j] else "contactor-off"
                html += f'''<div class='contactor-indicator {contactor_class}' id='contactor{j}'>Контактор</div>'''
        
        html += f'''
                    <strong>Реле {i+1} (пин {22 + i})</strong><br>
                    <span class='status {status_class}' id='status{i}'>{status_text}</span><br>
                    <div class='mismatch-warning' id='mismatch{i}' style='display:none'>⚠ Несоответствие!</div>
                    <button class='btn btn-on' onclick="controlRelay({i},'on')">ВКЛ</button>
                    <button class='btn btn-off' onclick="controlRelay({i},'off')">ВЫКЛ</button>
                    <button class='btn btn-toggle' onclick="controlRelay({i},'toggle')">ПЕРЕКЛ</button>
                    <span class='loading' id='loading{i}'></span>
                </div>
        '''
    
    html += f'''
            </div>
            
            <div class='info-box'>
                <p><strong>💡 Информация:</strong></p>
                <p>Эмулятор Arduino Mega на Python</p>
                <p>Время запуска: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
                <p>Контакторы: зеленый=замкнут, серый=разомкнут</p>
                <p>⚠ Предупреждение при несоответствии</p>
            </div>
        </div>
        
        <script>
            function controlRelay(r, a) {{
                var l = document.getElementById('loading' + r);
                l.textContent = '...';
                var x = new XMLHttpRequest();
                x.open('GET', '/api/relay' + r + '?action=' + a);
                x.onload = function() {{
                    l.textContent = '';
                    if (x.status == 200) {{
                        var d = JSON.parse(x.responseText);
                        updateRelayDisplay(r, d.state);
                        updateSensors();
                    }}
                }};
                x.send();
            }}
            
            function updateRelayDisplay(r, s) {{
                var d = document.getElementById('relay' + r);
                var t = document.getElementById('status' + r);
                if (s) {{
                    d.className = 'relay-control relay-on';
                    t.className = 'status status-on';
                    t.textContent = 'ВКЛЮЧЕНО';
                }} else {{
                    d.className = 'relay-control relay-off';
                    t.className = 'status status-off';
                    t.textContent = 'ВЫКЛЮЧЕНО';
                }}
            }}
            
            function updateSensors() {{
                var x = new XMLHttpRequest();
                x.open('GET', '/api/status');
                x.onload = function() {{
                    if (x.status == 200) {{
                        var d = JSON.parse(x.responseText);
                        if (d.temperature !== null) document.getElementById('temperature').textContent = d.temperature.toFixed(1);
                        if (d.humidity !== null) document.getElementById('humidity').textContent = d.humidity.toFixed(1);
                        
                        for (var i = 0; i < d.relays.length; i++) {{
                            updateRelayDisplay(i, d.relays[i]);
                        }}
                        
                        for (var j = 0; j < d.contactors.length; j++) {{
                            var c = document.getElementById('contactor' + j);
                            if (c) c.className = d.contactors[j] ? 'contactor-indicator contactor-on' : 'contactor-indicator contactor-off';
                        }}
                        
                        checkMismatch(d);
                    }}
                }};
                x.send();
            }}
            
            function checkMismatch(d) {{
                for (var i = 0; i < d.relays.length; i++) {{
                    document.getElementById('mismatch' + i).style.display = 'none';
                }}
                for (var j = 0; j < d.contactorToRelay.length; j++) {{
                    var r = d.contactorToRelay[j];
                    if (d.relays[r] !== d.contactors[j]) {{
                        document.getElementById('mismatch' + r).style.display = 'block';
                    }}
                }}
            }}
            
            setInterval(updateSensors, 1000);
        </script>
    </body>
    </html>
    '''
    
    return html

@app.route('/api/status')
def api_status():
    """API статуса системы"""
    return jsonify({
        'relays': relay_states,
        'contactors': contactor_states[:len(contactor_to_relay)],
        'contactorToRelay': contactor_to_relay,
        'temperature': round(temperature, 1),
        'humidity': round(humidity, 1)
    })

@app.route('/api/relay<int:relay_id>')
def api_relay(relay_id):
    """API управления реле"""
    action = request.args.get('action', '')
    
    if 0 <= relay_id < len(relay_states):
        if action == 'on':
            relay_states[relay_id] = True
        elif action == 'off':
            relay_states[relay_id] = False
        elif action == 'toggle':
            relay_states[relay_id] = not relay_states[relay_id]
        
        print(f"Реле {relay_id} установлено в: {relay_states[relay_id]}")
        
        return jsonify({
            'relay': relay_id,
            'state': relay_states[relay_id]
        })
    
    return jsonify({'error': 'Invalid relay ID'})

def start_emulator():
    """Запуск эмулятора"""
    print("🚀 Запуск эмулятора Arduino Mega...")
    print("⏹️  Для остановки нажмите Ctrl+C")
    
    # Запуск потоков эмуляции
    threads = [
        threading.Thread(target=dht_sensor_emulator, daemon=True),
        threading.Thread(target=display_emulator, daemon=True),
        threading.Thread(target=contactor_emulator, daemon=True)
    ]
    
    for thread in threads:
        thread.start()
    
    # Запуск Flask сервера
    app.run(host='0.0.0.0', port=80, debug=False)

if __name__ == '__main__':
    try:
        start_emulator()
    except KeyboardInterrupt:
        print("\n🛑 Остановка эмулятора...")
        running = False