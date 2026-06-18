const traitNames = {
    10: 'Эукариот', 11: 'Выносливость', 12: 'Быстрый рост',
    13: 'Синергия', 14: 'Аккумулятор',
    20: 'Хищник', 21: 'Падальщик', 22: 'Универсал',
    23: 'Паразит', 24: 'Фильтратор',
};

// Заполняем карту
function populateMap(counts, cssClass) {
    for (const [key, count] of Object.entries(counts)) {
        const [x, y] = key.split(',');
        const el = document.getElementById('cell-' + x + '-' + y);
        if (el && count > 0) {
            el.innerHTML += '<span class="' + cssClass + '">' + count + '</span>';
        }
    }
}

populateMap(phytoCounts, 'phyto');
populateMap(zooCounts, 'zoo');

// Выбор клетки
function selectCell(x, y) {
    document.querySelectorAll('.cell').forEach(el => el.classList.remove('selected'));
    const el = document.getElementById('cell-' + x + '-' + y);
    if (el) el.classList.add('selected');

    const info = document.getElementById('selected-info');
    info.innerHTML = '<div class="loading">Загрузка...</div>';

    fetch('/api/cell/' + x + '/' + y + '/')
        .then(r => r.json())
        .then(data => {
            const terrainName = data.terrain === 'water' ? 'Вода' : 'Суша';
            const terrainIcon = data.terrain === 'water' ? '🟦' : '🟫';

            let html = '<h3>' + terrainIcon + ' (' + x + ', ' + y + ') — ' + terrainName + '</h3>';
            html += '<div class="cell-stats">';
            html += '<div>🫧 O₂: ' + data.oxygen.toFixed(1) + '% | 💨 CO₂: ' + data.co2.toFixed(1) + '%</div>';
            html += '<div>🧪 Органика: ' + data.organic.toFixed(1) + '%</div>';
            html += '<div>🟢 Фито: ' + data.alive.filter(o => o.type === 'phyto').length;
            html += ' | 🔴 Зоо: ' + data.alive.filter(o => o.type === 'zoo').length;
            html += ' | 💀 Мёртвых: ' + data.dead_count + '</div>';
            html += '</div>';

            if (data.alive.length > 0) {
                html += '<div class="section-title">Живые (' + data.alive.length + ')</div>';
                data.alive.forEach(org => {
                    const icon = org.type === 'phyto' ? '🟢' : '🔴';
                    html += '<div class="organism-card ' + org.type + '">';
                    html += '<div><span class="trait-tag trait-' + org.trait + '">' + (traitNames[org.trait] || org.trait) + '</span> ' + icon + ' #' + org.id + '</div>';
                    html += '<div class="energy">⚡ ' + org.energy.toFixed(1) + (org.reserve > 0 ? ' (🔋' + org.reserve.toFixed(1) + ')' : '') + '</div>';

                    if (org.parasite_target_type) {
                        html += '<div class="parasite-link">🪱→ ' + org.parasite_target_type + ' #' + org.parasite_target_id + ' (⚡' + org.parasite_target_energy.toFixed(1) + ')</div>';
                    }

                    html += '<div class="age">🎂 ' + org.age + 'ч / ' + org.max_age + 'ч</div>';
                    html += '</div>';
                });
            }

            if (data.dead.length > 0) {
                html += '<div class="section-title">Мёртвые (' + data.dead.length + ')</div>';
                data.dead.slice(0, 10).forEach(d => {
                    html += '<div class="dead-card">';
                    html += '<div>💀 ' + d.type + ' (' + (traitNames[d.trait] || 'Нет') + ')</div>';
                    html += '<div>Энергия: ' + d.energy.toFixed(1) + ' | ' + d.cause + '</div>';
                    html += '<div style="font-size:9px;">Час: ' + d.hour + '</div>';
                    html += '</div>';
                });
            }

            info.innerHTML = html;
        });
}

// Автообновление сводки
function loadSummary() {
    fetch('/api/summary/')
        .then(r => r.json())
        .then(data => {
            document.getElementById('stat-phyto').textContent = data.phyto;
            document.getElementById('stat-zoo').textContent = data.zoo;
        });
}
setInterval(loadSummary, 60000);