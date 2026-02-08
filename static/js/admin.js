// Функция для редактирования сервера
function editServer(serverId) {
    console.log('Редактирование сервера:', serverId);
    
    // Показываем индикатор загрузки
    showLoading();
    
    // Загружаем данные сервера
    fetch(`/admin/edit_server/${serverId}`)
        .then(response => {
            if (!response.ok) {
                throw new Error('Ошибка загрузки данных сервера');
            }
            return response.json();
        })
        .then(data => {
            if (data.success) {
                const server = data.server;
                
                // Заполняем форму
                document.getElementById('edit-server-id').value = server.id;
                document.getElementById('edit-ip-address').value = server.ip_address;
                document.getElementById('edit-purpose').value = server.purpose;
                document.getElementById('edit-is-available').checked = server.is_available;
                
                // Скрываем ошибку если была
                document.getElementById('edit-error-alert').classList.add('d-none');
                
                // Показываем модальное окно
                const modal = new bootstrap.Modal(document.getElementById('editServerModal'));
                modal.show();
            } else {
                alert('Ошибка загрузки данных сервера: ' + (data.error || 'Неизвестная ошибка'));
            }
        })
        .catch(error => {
            console.error('Ошибка:', error);
            alert('Ошибка загрузки данных сервера');
        })
        .finally(() => {
            hideLoading();
        });
}

// Функция для сохранения изменений
function saveServerChanges() {
    const serverId = document.getElementById('edit-server-id').value;
    const ipAddress = document.getElementById('edit-ip-address').value.trim();
    const purpose = document.getElementById('edit-purpose').value.trim();
    const isAvailable = document.getElementById('edit-is-available').checked;
    
    if (!ipAddress || !purpose) {
        showEditError('Заполните все поля');
        return;
    }
    
    // Показываем индикатор загрузки
    showLoading();
    
    // Отправляем данные на сервер
    fetch(`/admin/edit_server/${serverId}`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            ip_address: ipAddress,
            purpose: purpose,
            is_available: isAvailable
        })
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('Ошибка сети');
        }
        return response.json();
    })
    .then(data => {
        if (data.success) {
            // Обновляем строку в таблице
            updateServerRow(data.server);
            
            // Закрываем модальное окно
            const modal = bootstrap.Modal.getInstance(document.getElementById('editServerModal'));
            modal.hide();
            
            // Показываем уведомление
            showNotification('Сервер успешно обновлен', 'success');
        } else {
            showEditError(data.error || 'Ошибка сохранения');
        }
    })
    .catch(error => {
        console.error('Ошибка:', error);
        showEditError('Ошибка сети при сохранении');
    })
    .finally(() => {
        hideLoading();
    });
}

// Функция обновления строки в таблице
function updateServerRow(server) {
    const row = document.getElementById(`server-row-${server.id}`);
    if (row) {
        // Обновляем IP адрес
        const ipCell = row.querySelector('.server-ip');
        if (ipCell) ipCell.textContent = server.ip_address;
        
        // Обновляем назначение
        const purposeCell = row.querySelector('.server-purpose');
        if (purposeCell) purposeCell.textContent = server.purpose;
        
        // Обновляем статус
        const statusCell = row.querySelector('.badge');
        if (statusCell) {
            if (server.is_available) {
                statusCell.className = 'badge bg-success';
                statusCell.textContent = 'Доступен';
            } else {
                statusCell.className = 'badge bg-danger';
                statusCell.textContent = 'Недоступен';
            }
        }
        
        // Обновляем кнопку переключения статуса
        const toggleForm = row.querySelector('form[action*="toggle_server"]');
        if (toggleForm) {
            const toggleBtn = toggleForm.querySelector('button');
            if (toggleBtn) {
                if (server.is_available) {
                    toggleBtn.className = 'btn btn-sm btn-warning me-2';
                    toggleBtn.title = 'Отключить';
                    toggleBtn.innerHTML = '<i class="bi bi-power"></i>';
                } else {
                    toggleBtn.className = 'btn btn-sm btn-success me-2';
                    toggleBtn.title = 'Включить';
                    toggleBtn.innerHTML = '<i class="bi bi-power"></i>';
                }
            }
        }
        
        // Добавляем анимацию обновления
        row.classList.remove('highlight-update');
        void row.offsetWidth; // Триггер перерисовки
        row.classList.add('highlight-update');
        
        // Убираем класс после анимации
        setTimeout(() => {
            row.classList.remove('highlight-update');
        }, 1500);
    }
}

// Функция показа ошибки в форме редактирования
function showEditError(message) {
    const errorAlert = document.getElementById('edit-error-alert');
    errorAlert.textContent = message;
    errorAlert.classList.remove('d-none');
}

// Функция показа уведомления
function showNotification(message, type = 'info') {
    // Создаем элемент уведомления
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type} alert-dismissible fade show`;
    alertDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    // Добавляем в начало контейнера
    const container = document.querySelector('.container');
    container.insertBefore(alertDiv, container.firstChild);
    
    // Автоматически скрываем через 5 секунд
    setTimeout(() => {
        if (alertDiv.parentNode) {
            alertDiv.remove();
        }
    }, 5000);
}

// Функции для индикатора загрузки
function showLoading() {
    // Можно добавить индикатор загрузки
    console.log('Загрузка...');
}

function hideLoading() {
    console.log('Загрузка завершена');
}

// Обработчик закрытия модального окна
document.getElementById('editServerModal').addEventListener('hidden.bs.modal', function () {
    // Очищаем форму
    document.getElementById('editServerForm').reset();
    document.getElementById('edit-error-alert').classList.add('d-none');
});

// Удаление сервера
document.getElementById('deleteServerModal').addEventListener('show.bs.modal', function (event) {
    const button = event.relatedTarget;
    const serverId = button.getAttribute('data-server-id');
    const serverName = button.getAttribute('data-server-name');
    
    document.getElementById('serverName').textContent = serverName;
    document.getElementById('deleteServerForm').action = `/admin/delete_server/${serverId}`;
});

function toggleServerStatus(serverId) {
    if (!confirm('Вы уверены, что хотите изменить статус сервера?')) {
        return;
    }
    
    showLoading();
    
    // Отправляем запрос на переключение статуса
    fetch(`/admin/toggle_server/${serverId}`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: `server_id=${serverId}`
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('Ошибка сети');
        }
        return response.text().then(text => {
            try {
                return JSON.parse(text);
            } catch {
                // Если ответ не JSON, значит это была переадресация
                // Перезагружаем страницу для отображения изменений
                location.reload();
                return null;
            }
        });
    })
    .then(data => {
        if (data && data.redirect) {
            // Если сервер вернул redirect, переходим по нему
            window.location.href = data.redirect;
        } else if (data && data.success) {
            // Если есть JSON ответ с success, обновляем строку
            updateServerStatus(serverId, !data.is_available);
            showNotification('Статус сервера обновлен', 'success');
        } else {
            // В любом другом случае перезагружаем страницу
            location.reload();
        }
    })
    .catch(error => {
        console.error('Ошибка:', error);
        showNotification('Ошибка при изменении статуса сервера', 'danger');
    })
    .finally(() => {
        hideLoading();
    });
}
