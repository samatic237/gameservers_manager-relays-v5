let sensorChart = null;
let contactorToRelay = [];
let relayNames = {};
let currentEditingRelayId = null;
let autoUpdateInterval = null;

document.addEventListener('DOMContentLoaded', function() {
    console.log('DOM загружен, инициализация Arduino управления...');
    
    // Загружаем названия реле
    loadRelayNames();
    
    // Загружаем данные Arduino сразу
    updateArduinoData();
    
    // Проверяем наличие необходимых элементов
    const sensorIntervalSelect = document.getElementById('sensor-interval-select');
    const chartCanvas = document.getElementById('sensor-chart');
    
    if (sensorIntervalSelect && chartCanvas) {
        setTimeout(updateSensorChart, 100);
        setInterval(updateSensorChart, 30000);
    }
    
    // Запускаем автообновление данных Arduino
    startAutoUpdate();
});

// Запуск автообновления
function startAutoUpdate() {
    if (autoUpdateInterval) {
        clearInterval(autoUpdateInterval);
    }
    
    autoUpdateInterval = setInterval(() => {
        console.log('Автообновление данных Arduino...');
        updateArduinoData();
    }, 5000); // Обновляем каждые 5 секунд
}

// Остановка автообновления
function stopAutoUpdate() {
    if (autoUpdateInterval) {
        clearInterval(autoUpdateInterval);
        autoUpdateInterval = null;
    }
}

// Функция загрузки названий реле
async function loadRelayNames() {
    try {
        console.log('Загрузка названий реле...');
        const response = await fetch('/admin/arduino/relay_names');
        if (response.ok) {
            relayNames = await response.json();
            console.log('Названия реле загружены:', relayNames);
            updateRelayNamesDisplay();
        } else {
            console.error('Ошибка загрузки названий:', response.status);
        }
    } catch (error) {
        console.error('Ошибка загрузки названий реле:', error);
    }
}

// Обновление отображения названий
function updateRelayNamesDisplay() {
    for (let i = 0; i < 12; i++) {
        const nameElement = document.getElementById(`relay-name-${i}`);
        const btnOn = document.getElementById(`btn-on-${i}`);
        const btnOff = document.getElementById(`btn-off-${i}`);
        const btnToggle = document.getElementById(`btn-toggle-${i}`);
        
        if (nameElement) {
            if (relayNames[i] && relayNames[i].name) {
                let html = relayNames[i].name;
                if (relayNames[i].description) {
                    html += `<br><small class="text-muted">${relayNames[i].description}</small>`;
                }
                nameElement.innerHTML = html;
                nameElement.parentElement.classList.remove('text-muted');
            } else {
                nameElement.innerHTML = '<span class="text-muted">Реле ' + (i + 1) + '</span>';
                nameElement.parentElement.classList.add('text-muted');
            }
        }
        
        // Обновляем tooltip кнопок
        const relayName = relayNames[i] ? relayNames[i].name : `Реле ${i+1}`;
        if (btnOn) btnOn.title = `Включить ${relayName}`;
        if (btnOff) btnOff.title = `Выключить ${relayName}`;
        if (btnToggle) btnToggle.title = `Переключить ${relayName}`;
    }
}

// Функция управления реле через AJAX
async function controlRelay(relayId, action) {
    console.log(`Управление реле ${relayId}: ${action}`);
    
    const buttons = [
        document.getElementById(`btn-on-${relayId}`),
        document.getElementById(`btn-off-${relayId}`),
        document.getElementById(`btn-toggle-${relayId}`)
    ];
    
    // Отключаем кнопки на время выполнения запроса
    buttons.forEach(btn => {
        if (btn) btn.disabled = true;
    });
    
    try {
        const response = await fetch('/admin/arduino/control_ajax', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: `relay_id=${relayId}&action=${action}`
        });
        
        const result = await response.json();
        console.log('Результат управления реле:', result);
        
        if (result.success) {
            // Обновляем состояние реле
            updateRelayState(relayId, result.relay_state);
            
            // Обновляем все реле если пришли
            if (result.all_relays) {
                result.all_relays.forEach((state, id) => {
                    updateRelayState(id, state);
                });
            }
            
            // Обновляем контакторы если пришли
            if (result.all_contactors && result.contactor_states) {
                console.log('Обновление контакторов из ответа:', result.contactor_states);
                updateContactorsFromStates(result.contactor_states);
            }
            
            showNotification(`Реле ${relayId + 1} ${action === 'on' ? 'включено' : action === 'off' ? 'выключено' : 'переключено'}`, 'success');
            
            // Обновляем все данные через 1 секунду для синхронизации
            setTimeout(updateArduinoData, 1000);
            
        } else {
            showNotification(`Ошибка: ${result.message}`, 'danger');
        }
        
    } catch (error) {
        console.error('Ошибка подключения:', error);
        showNotification('Ошибка подключения к серверу', 'danger');
    } finally {
        // Включаем кнопки обратно
        buttons.forEach(btn => {
            if (btn) btn.disabled = false;
        });
    }
}

// Обновление состояния реле
function updateRelayState(relayId, relayState) {
    const stateElement = document.getElementById(`relay-state-${relayId}`);
    if (stateElement) {
        stateElement.className = relayState ? 'badge bg-success' : 'badge bg-danger';
        stateElement.textContent = relayState ? 'ВКЛ' : 'ВЫКЛ';
    }
}

// Обновление контакторов из состояний
function updateContactorsFromStates(contactorStates) {
    if (!contactorStates || !contactorToRelay) {
        console.warn('Нет данных о контакторах для обновления');
        return;
    }
    
    console.log('Обновление контакторов из состояний:', contactorStates);
    console.log('Связь контакторов с реле:', contactorToRelay);
    
    // Сначала очищаем все подсветки
    clearMismatchHighlights();
    
    // Обновляем отображение контакторов
    Object.keys(contactorStates).forEach(contactorIndex => {
        const relayId = contactorToRelay[contactorIndex];
        if (relayId !== undefined) {
            const contactorCell = document.getElementById(`contactor-cell-${relayId}`);
            if (contactorCell) {
                const isActive = contactorStates[contactorIndex];
                contactorCell.innerHTML = isActive ? 
                    '<span class="badge bg-success">Замкнут</span>' : 
                    '<span class="badge bg-secondary">Разомкнут</span>';
            }
        }
    });
    
    // Проверяем несоответствия
    checkMismatch();
}

// Обновление всех данных Arduino
async function updateArduinoData() {
    console.log('Начало обновления данных Arduino...');
    
    try {
        const response = await fetch('/admin/arduino?async=1');
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        console.log('Данные получены от сервера:', data);
        
        // Обновляем температуру
        const tempElement = document.getElementById('temperature-value');
        if (tempElement && data.temperature !== null && data.temperature !== undefined) {
            tempElement.innerHTML = `<span class="badge bg-info">${data.temperature.toFixed(1)} °C</span>`;
        }
        
        // Обновляем влажность
        const humElement = document.getElementById('humidity-value');
        if (humElement && data.humidity !== null && data.humidity !== undefined) {
            humElement.innerHTML = `<span class="badge bg-info">${data.humidity.toFixed(1)} %</span>`;
        }
        
        // Обновляем состояния реле
        if (data.relays && Array.isArray(data.relays)) {
            console.log('Обновление состояний реле:', data.relays);
            data.relays.forEach((relayState, relayId) => {
                updateRelayState(relayId, relayState);
            });
        } else {
            console.warn('Нет данных о реле или данные не массив');
        }
        
        // Сохраняем связь контакторов
        if (data.contactorToRelay && Array.isArray(data.contactorToRelay)) {
            contactorToRelay = data.contactorToRelay;
            console.log('Связь контакторов с реле обновлена:', contactorToRelay);
        }
        
        // Обновляем контакторы
        if (data.contactors && Array.isArray(data.contactors)) {
            console.log('Обновление контакторов:', data.contactors);
            updateContactors(data.contactors);
        } else {
            console.warn('Нет данных о контакторах или данные не массив');
        }
        
        // Обновляем время последнего обновления
        const lastUpdateElement = document.getElementById('last-update');
        if (lastUpdateElement) {
            const now = new Date();
            lastUpdateElement.textContent = `Последнее обновление: ${now.toLocaleTimeString()}`;
        }
        
        // Обрабатываем ошибки
        const errorElement = document.getElementById('sensor-error');
        if (errorElement) {
            if (data.error) {
                errorElement.innerHTML = `<div class="alert alert-warning mt-3">
                    <strong>Ошибка подключения:</strong> ${data.error}
                </div>`;
                console.error('Ошибка от сервера:', data.error);
            } else {
                errorElement.innerHTML = '';
            }
        }
        
        console.log('Данные Arduino успешно обновлены');
        
    } catch (error) {
        console.error('Ошибка обновления данных Arduino:', error);
        const errorElement = document.getElementById('sensor-error');
        if (errorElement) {
            errorElement.innerHTML = 
                `<div class="alert alert-danger mt-3">
                    <strong>Ошибка обновления:</strong> ${error.message}
                </div>`;
        }
    }
}

// Обновление контакторов (общая функция)
function updateContactors(contactors) {
    if (!contactors || !Array.isArray(contactors) || !contactorToRelay || !Array.isArray(contactorToRelay)) {
        console.warn('Некорректные данные для обновления контакторов');
        return;
    }
    
    console.log('Обновление контакторов:', contactors);
    console.log('Связь контактор->реле:', contactorToRelay);
    
    // Сначала очищаем все подсветки
    clearMismatchHighlights();
    
    // Очищаем все ячейки контакторов (на случай если контакторы отвязались)
    for (let relayId = 0; relayId < 12; relayId++) {
        const contactorCell = document.getElementById(`contactor-cell-${relayId}`);
        if (contactorCell) {
            contactorCell.innerHTML = '';
        }
    }
    
    // Группируем контакторы по реле
    const grouped = {};
    for (let j = 0; j < contactors.length; j++) {
        const relayId = contactorToRelay[j];
        if (relayId !== undefined) {
            if (!grouped[relayId]) grouped[relayId] = [];
            grouped[relayId].push({
                id: j,
                state: contactors[j]
            });
        }
    }
    
    // Обновляем отображение контакторов ТОЛЬКО для реле, у которых есть контакторы
    for (let relayId = 0; relayId < 12; relayId++) {
        const contactorCell = document.getElementById(`contactor-cell-${relayId}`);
        if (contactorCell) {
            if (grouped[relayId] && grouped[relayId].length > 0) {
                let html = '';
                grouped[relayId].forEach(cont => {
                    html += cont.state ? 
                        '<span class="badge bg-success">Замкнут</span> ' : 
                        '<span class="badge bg-secondary">Разомкнут</span> ';
                });
                contactorCell.innerHTML = html;
            }
            // Если контакторов нет - ячейка остается пустой (мы ее уже очистили выше)
        }
    }
    
    // Проверяем несоответствия (только для реле с контакторами)
    checkMismatch();
}

// Проверка несоответствия и подсветка
function checkMismatch() {
    console.log('Проверка несоответствия состояний...');
    
    // Получаем текущие состояния из DOM
    for (let i = 0; i < 12; i++) {
        const relayStateElement = document.getElementById(`relay-state-${i}`);
        const contactorCell = document.getElementById(`contactor-cell-${i}`);
        
        if (!relayStateElement || !contactorCell) {
            console.warn(`Элементы для реле ${i} не найдены`);
            continue;
        }
        
        // Проверяем, есть ли контакторы у этого реле
        const hasContactors = contactorToRelay.some(relayId => relayId === i);
        
        if (!hasContactors) {
            // У реле нет контакторов - очищаем ячейку и убираем подсветку
            contactorCell.innerHTML = '';
            contactorCell.classList.remove('mismatch-warning');
            
            // Убираем иконку предупреждения
            const mismatchIcon = contactorCell.querySelector('.mismatch-icon');
            if (mismatchIcon) {
                mismatchIcon.remove();
            }
            continue;
        }
        
        // Получаем состояние реле
        const relayIsOn = relayStateElement.classList.contains('bg-success');
        
        // Получаем состояние контактора из DOM
        const contactorBadge = contactorCell.querySelector('.badge');
        if (contactorBadge) {
            const contactorIsClosed = contactorBadge.classList.contains('bg-success');
            
            console.log(`Реле ${i}: ${relayIsOn ? 'ВКЛ' : 'ВЫКЛ'}, Контактор: ${contactorIsClosed ? 'Замкнут' : 'Разомкнут'}`);
            
            // Если состояния не совпадают - подсвечиваем ячейку контактора
            if (relayIsOn !== contactorIsClosed) {
                contactorCell.classList.add('mismatch-warning');
                console.log(`Несоответствие на реле ${i}!`);
                
                // Добавляем иконку предупреждения перед бейджем
                if (!contactorCell.querySelector('.mismatch-icon')) {
                    const icon = document.createElement('span');
                    icon.className = 'mismatch-icon me-1';
                    icon.innerHTML = '⚠';
                    icon.title = 'Несоответствие состояния реле и контактора';
                    contactorBadge.parentNode.insertBefore(icon, contactorBadge);
                }
            } else {
                contactorCell.classList.remove('mismatch-warning');
                
                // Убираем иконку предупреждения
                const mismatchIcon = contactorCell.querySelector('.mismatch-icon');
                if (mismatchIcon) {
                    mismatchIcon.remove();
                }
            }
        } else {
            console.warn(`Бейдж контактора для реле ${i} не найден`);
            // Нет бейджа - значит нет контактора, оставляем пустую ячейку
            contactorCell.innerHTML = '';
            contactorCell.classList.remove('mismatch-warning');
        }
    }
}

// Очистка подсветок несоответствия
function clearMismatchHighlights() {
    for (let i = 0; i < 12; i++) {
        const contactorCell = document.getElementById(`contactor-cell-${i}`);
        if (contactorCell) {
            contactorCell.classList.remove('mismatch-warning');
            
            // Убираем иконки предупреждения
            const mismatchIcon = contactorCell.querySelector('.mismatch-icon');
            if (mismatchIcon) {
                mismatchIcon.remove();
            }
        }
    }
}

// Функции для работы с названиями реле
function editRelayName(relayId) {
    currentEditingRelayId = relayId;
    
    // Создаем модальное окно если его нет
    createEditModalIfNeeded();
    
    // Заполняем форму
    const nameInput = document.getElementById('relay-name-input');
    const descriptionInput = document.getElementById('relay-description-input');
    const modalRelayId = document.getElementById('modal-relay-id');
    
    modalRelayId.textContent = relayId + 1;
    
    if (relayNames[relayId]) {
        nameInput.value = relayNames[relayId].name || '';
        descriptionInput.value = relayNames[relayId].description || '';
    } else {
        nameInput.value = '';
        descriptionInput.value = '';
    }
    
    // Показываем модальное окно
    const modal = new bootstrap.Modal(document.getElementById('editRelayNameModal'));
    modal.show();
}

function createEditModalIfNeeded() {
    if (document.getElementById('editRelayNameModal')) return;
    
    const modalHTML = `
    <div class="modal fade" id="editRelayNameModal" tabindex="-1">
        <div class="modal-dialog">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title">Редактирование реле <span id="modal-relay-id"></span></h5>
                    <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                </div>
                <div class="modal-body">
                    <div class="mb-3">
                        <label for="relay-name-input" class="form-label">Название реле</label>
                        <input type="text" class="form-control" id="relay-name-input" 
                               placeholder="Например: Основной свет">
                        <div class="form-text">Краткое описание функции реле</div>
                    </div>
                    <div class="mb-3">
                        <label for="relay-description-input" class="form-label">Описание</label>
                        <textarea class="form-control" id="relay-description-input" 
                                  rows="2" placeholder="Дополнительное описание..."></textarea>
                        <div class="form-text">Необязательное поле</div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-danger" onclick="deleteRelayName()">
                        <i class="bi bi-trash"></i> Сбросить
                    </button>
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Отмена</button>
                    <button type="button" class="btn btn-primary" onclick="saveRelayName()">Сохранить</button>
                </div>
            </div>
        </div>
    </div>`;
    
    document.body.insertAdjacentHTML('beforeend', modalHTML);
}

async function saveRelayName() {
    if (currentEditingRelayId === null) return;
    
    const nameInput = document.getElementById('relay-name-input');
    const descriptionInput = document.getElementById('relay-description-input');
    
    const name = nameInput.value.trim();
    const description = descriptionInput.value.trim();
    
    try {
        const response = await fetch('/admin/arduino/relay_names', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                relay_id: currentEditingRelayId,
                name: name,
                description: description
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            // Закрываем модальное окно
            const modal = bootstrap.Modal.getInstance(document.getElementById('editRelayNameModal'));
            modal.hide();
            
            // Обновляем названия
            await loadRelayNames();
            
            showNotification('Название сохранено', 'success');
        } else {
            showNotification(`Ошибка: ${result.error}`, 'danger');
        }
    } catch (error) {
        console.error('Ошибка сохранения названия:', error);
        showNotification('Ошибка сохранения', 'danger');
    }
}

async function deleteRelayName() {
    if (currentEditingRelayId === null) return;
    
    if (!confirm('Сбросить название для этого реле к стандартному?')) {
        return;
    }
    
    try {
        const response = await fetch(`/admin/arduino/relay_names/${currentEditingRelayId}`, {
            method: 'DELETE'
        });
        
        const result = await response.json();
        
        if (result.success) {
            // Закрываем модальное окно
            const modal = bootstrap.Modal.getInstance(document.getElementById('editRelayNameModal'));
            modal.hide();
            
            // Обновляем названия
            await loadRelayNames();
            
            showNotification('Название сброшено', 'success');
        } else {
            showNotification(`Ошибка: ${result.error}`, 'danger');
        }
    } catch (error) {
        console.error('Ошибка удаления названия:', error);
        showNotification('Ошибка удаления', 'danger');
    }
}

function showNotification(message, type = 'info') {
    return null; //функция вообще не нужна, но удалять все вызовы лень
}

// Обновление графика сенсоров
function updateSensorChart() {
    const intervalSelect = document.getElementById('sensor-interval-select');
    const chartCanvas = document.getElementById('sensor-chart');
    
    if (!intervalSelect || !chartCanvas) return;
    
    const interval = intervalSelect.value;
    const ctx = chartCanvas.getContext('2d');
    
    ctx.clearRect(0, 0, chartCanvas.width, chartCanvas.height);
    ctx.fillStyle = '#f8f9fa';
    ctx.fillRect(0, 0, chartCanvas.width, chartCanvas.height);
    ctx.fillStyle = '#6c757d';
    ctx.textAlign = 'center';
    ctx.font = '16px Arial';
    ctx.fillText('Загрузка данных...', chartCanvas.width / 2, chartCanvas.height / 2);
    
    fetch(`/admin/arduino/sensor_history?interval=${interval}`)
        .then(response => {
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(data => {
            if (sensorChart) {
                sensorChart.destroy();
            }
            createSensorChart(data, interval);
        })
        .catch(error => {
            console.error('Error loading sensor data:', error);
            ctx.clearRect(0, 0, chartCanvas.width, chartCanvas.height);
            ctx.fillStyle = '#f8f9fa';
            ctx.fillRect(0, 0, chartCanvas.width, chartCanvas.height);
            ctx.fillStyle = '#dc3545';
            ctx.textAlign = 'center';
            ctx.font = '16px Arial';
            ctx.fillText('Ошибка загрузки данных', chartCanvas.width / 2, chartCanvas.height / 2);
        });
}

// Создание графика сенсоров
function createSensorChart(data, interval) {
    const chartCanvas = document.getElementById('sensor-chart');
    if (!chartCanvas) return;
    
    const ctx = chartCanvas.getContext('2d');
    const showPoints = interval === '1min' || interval === '5min' || interval === '30min';
    
    let titleText = 'Температура и влажность';
    const intervalNames = {
        '1min': 'последняя минута',
        '5min': 'последние 5 минут', 
        '30min': 'последние 30 минут',
        '1hour': 'последний час',
        '12hour': 'последние 12 часов',
        '1day': 'последние 24 часа',
        '1month': 'последний месяц'
    };
    titleText += ` (${intervalNames[interval] || intervalNames['1hour']})`;
    
    sensorChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: data.labels || [],
            datasets: [
                {
                    label: 'Температура (°C)',
                    data: data.temperature || [],
                    borderColor: 'rgb(255, 99, 132)',
                    backgroundColor: 'rgba(255, 99, 132, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0,
                    yAxisID: 'y'
                },
                {
                    label: 'Влажность (%)',
                    data: data.humidity || [],
                    borderColor: 'rgb(54, 162, 235)',
                    backgroundColor: 'rgba(54, 162, 235, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0,
                    yAxisID: 'y1'
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false
            },
            scales: {
                y: {
                    type: 'linear',
                    display: true,
                    position: 'left',
                    title: {
                        display: true,
                        text: 'Температура (°C)'
                    },
                    ticks: {
                        callback: function(value) {
                            return value + '°C';
                        }
                    }
                },
                y1: {
                    type: 'linear',
                    display: true,
                    position: 'right',
                    title: {
                        display: true,
                        text: 'Влажность (%)'
                    },
                    ticks: {
                        callback: function(value) {
                            return value + '%';
                        }
                    },
                    grid: {
                        drawOnChartArea: false
                    }
                }
            },
            plugins: {
                legend: {
                    display: true,
                    position: 'top'
                },
                title: {
                    display: true,
                    text: titleText
                },
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    callbacks: {
                        label: function(context) {
                            let label = context.dataset.label || '';
                            if (label) {
                                if (label.includes('Температура')) {
                                    label += ': ' + context.parsed.y + '°C';
                                } else if (label.includes('Влажность')) {
                                    label += ': ' + context.parsed.y + '%';
                                }
                            }
                            return label;
                        }
                    }
                }
            }
        }
    });
}



// Вызывается из кнопки обновления
function updateSensorData() {
    console.log('Ручное обновление данных...');
    updateArduinoData();
    updateSensorChart();
}