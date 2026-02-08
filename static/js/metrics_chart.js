let metricsChart = null;

function updateMetricsChart() {
    const serverId = document.getElementById('server-select').value;
    const interval = document.getElementById('interval-select').value;
    
    // Показываем индикатор загрузки
    const chartCanvas = document.getElementById('metrics-chart');
    const ctx = chartCanvas.getContext('2d');
    ctx.clearRect(0, 0, chartCanvas.width, chartCanvas.height);
    ctx.fillStyle = '#f8f9fa';
    ctx.fillRect(0, 0, chartCanvas.width, chartCanvas.height);
    ctx.fillStyle = '#6c757d';
    ctx.textAlign = 'center';
    ctx.font = '16px Arial';
    ctx.fillText('Загрузка данных...', chartCanvas.width / 2, chartCanvas.height / 2);
    
    fetch(`/get_metrics_data/${serverId}?interval=${interval}`)
        .then(response => response.json())
        .then(data => {
            console.log('Received data for chart:', data);
            if (metricsChart) {
                metricsChart.destroy();
            }
            createMetricsChart(data, interval);
        })
        .catch(error => {
            console.error('Error loading metrics data:', error);
            ctx.clearRect(0, 0, chartCanvas.width, chartCanvas.height);
            ctx.fillStyle = '#f8f9fa';
            ctx.fillRect(0, 0, chartCanvas.width, chartCanvas.height);
            ctx.fillStyle = '#dc3545';
            ctx.textAlign = 'center';
            ctx.font = '16px Arial';
            ctx.fillText('Ошибка загрузки данных', chartCanvas.width / 2, chartCanvas.height / 2);
        });
}

function createMetricsChart(data, interval) {
    const ctx = document.getElementById('metrics-chart').getContext('2d');
    
    // Определяем, показывать ли точки на графике
    const showPoints = interval === '1min' || interval === '5min' || interval === '30min';
    
    // Определяем заголовок в зависимости от интервала
    let titleText = 'Нагрузка сервера';
    const intervalNames = {
        '1min': 'последняя минута',
        '5min': 'последние 5 минут', 
        '30min': 'последние 30 минут',
        '1hour': 'последний час',
        '12hour': 'последние 12 часов',
        '1day': 'последние 24 часа',
        '1month': 'последний месяц'
    };
    titleText += ` (${intervalNames[interval]})`;
    
    metricsChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: data.labels,
            datasets: [
                {
                    label: 'CPU (%)',
                    data: data.cpu,
                    borderColor: 'rgb(54, 162, 235)',
                    backgroundColor: 'rgba(54, 162, 235, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0
                },
                {
                    label: 'RAM (%)',
                    data: data.ram,
                    borderColor: 'rgb(75, 192, 192)',
                    backgroundColor: 'rgba(75, 192, 192, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0
                },
                {
                    label: 'GPU (%)',
                    data: data.gpu,
                    borderColor: 'rgb(255, 205, 86)',
                    backgroundColor: 'rgba(255, 205, 86, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0
                },
                {
                    label: 'Сеть (%)',
                    data: data.network,
                    borderColor: 'rgb(153, 102, 255)',
                    backgroundColor: 'rgba(153, 102, 255, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0
                },
                {
                    label: 'Диск (%)',
                    data: data.disk,
                    borderColor: 'rgb(201, 203, 207)',
                    backgroundColor: 'rgba(201, 203, 207, 0.1)',
                    borderWidth: 2,
                    tension: 0.1,
                    fill: true,
                    pointRadius: showPoints ? 3 : 0,
                    pointHoverRadius: showPoints ? 5 : 0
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
                    beginAtZero: true,
                    max: 100,
                    ticks: {
                        callback: function(value) {
                            return value + '%';
                        }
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
                                label += ': ';
                            }
                            if (context.parsed.y !== null) {
                                label += context.parsed.y + '%';
                            }
                            return label;
                        }
                    }
                }
            }
        }
    });
}
// Инициализация при загрузке
document.addEventListener('DOMContentLoaded', function() {
    setTimeout(updateMetricsChart, 100);
    setInterval(updateMetricsChart, 5000);
});