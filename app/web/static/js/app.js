/**
 * WiFi Probe Monitor - Main JavaScript
 */

// ============ Configuration ============
const CONFIG = {
    refreshInterval: 5000,
    debounceDelay: 300,
    pageSize: 50,
    wsReconnectDelay: 3000,
};

// ============ State ============
const state = {
    probes: [],
    currentPage: 1,
    totalPages: 1,
    totalProbes: 0,
    sortBy: 'last_seen',
    sortOrder: 'desc',
    filters: {
        mac: '',
        ssid: '',
        vendor: '',
        rssiMin: -100,
        rssiMax: 0,
        hideRandomized: false,
        onlyWithLocation: false,
    },
    selectedProbeId: null,
    selectedSSID: null,
    locations: [],
    locationFilters: {
        country: '',
        city: '',
    },
    map: null,
    markers: [],
    ws: null,
};

// ============ Initialization ============
document.addEventListener('DOMContentLoaded', () => {
    initMap();
    initWebSocket();
    initEventListeners();
    loadVendors();
    loadProbes();
    loadStats();
    
    // Periodic refresh
    setInterval(loadStats, CONFIG.refreshInterval);
});

// ============ Map ============
function initMap() {
    state.map = L.map('map').setView([52.0, 19.0], 4);
    
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors'
    }).addTo(state.map);
}

function updateMap(locations) {
    // Clear existing markers
    state.markers.forEach(m => state.map.removeLayer(m));
    state.markers = [];
    
    if (!locations || locations.length === 0) {
        return;
    }
    
    const bounds = [];
    
    locations.forEach(loc => {
        if (!loc.latitude || !loc.longitude) return;
        
        const marker = L.marker([loc.latitude, loc.longitude])
            .addTo(state.map);
        
        // Build popup content
        let popup = `<b>${loc.city || 'Unknown'}</b>`;
        if (loc.street) {
            popup += `<br>${loc.street}`;
            if (loc.house_number) popup += ` ${loc.house_number}`;
        }
        if (loc.country) {
            popup += `<br><small>${loc.country}</small>`;
        }
        
        marker.bindPopup(popup);
        state.markers.push(marker);
        bounds.push([loc.latitude, loc.longitude]);
    });
    
    // Fit map to bounds
    if (bounds.length > 0) {
        if (bounds.length === 1) {
            state.map.setView(bounds[0], 12);
        } else {
            state.map.fitBounds(bounds, { padding: [20, 20] });
        }
    }
}

// ============ WebSocket ============
function initWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/ws`;
    
    state.ws = new WebSocket(wsUrl);
    
    state.ws.onopen = () => {
        console.log('WebSocket connected');
        updateSnifferStatus(true);
    };
    
    state.ws.onclose = () => {
        console.log('WebSocket disconnected');
        updateSnifferStatus(false);
        
        // Reconnect after delay
        setTimeout(initWebSocket, CONFIG.wsReconnectDelay);
    };
    
    state.ws.onerror = (err) => {
        console.error('WebSocket error:', err);
    };
    
    state.ws.onmessage = (event) => {
        try {
            const message = JSON.parse(event.data);
            handleWSMessage(message);
        } catch (err) {
            console.error('Failed to parse WS message:', err);
        }
    };
}

function handleWSMessage(message) {
    switch (message.type) {
        case 'new_probe':
            handleNewProbe(message.data);
            break;
        case 'update_probe':
            handleProbeUpdate(message.data);
            break;
        case 'location_found':
            handleLocationFound(message.data);
            break;
        case 'location_error':
            handleLocationError(message.data);
            break;
        case 'stats_update':
            updateStatsDisplay(message.data);
            break;
    }
}

function handleNewProbe(probe) {
    // Add to local state
    state.probes.unshift(probe);
    state.totalProbes++;
    
    // Update table if on first page
    if (state.currentPage === 1) {
        const tbody = document.getElementById('probe-tbody');
        const row = createProbeRow(probe);
        row.classList.add('new-row');
        tbody.insertBefore(row, tbody.firstChild);
        
        // Remove excess rows
        while (tbody.children.length > CONFIG.pageSize) {
            tbody.removeChild(tbody.lastChild);
        }
    }
    
    // Update stats
    document.getElementById('stat-probes').textContent = state.totalProbes;
}

function handleProbeUpdate(update) {
    // Find and update probe
    const probe = state.probes.find(p => p.id === update.id);
    if (probe) {
        Object.assign(probe, update);
        probe.count = (probe.count || 1) + 1;
        
        // Update row
        const row = document.querySelector(`tr[data-id="${update.id}"]`);
        if (row) {
            row.querySelector('.count-cell').textContent = probe.count;
            row.querySelector('.time-cell').textContent = formatTime(update.last_seen || new Date().toISOString());
            if (update.rssi) {
                row.querySelector('.rssi-cell').innerHTML = formatRSSI(update.rssi);
            }
        }
    }
}

function handleLocationFound(data) {
    showToast(`Found ${data.total_networks} locations for "${data.ssid}"`, 'success');
    
    // Update location icon if visible
    const rows = document.querySelectorAll(`tr[data-ssid="${data.ssid}"]`);
    rows.forEach(row => {
        const icon = row.querySelector('.location-icon');
        if (icon) {
            icon.className = 'location-icon has-location';
            icon.textContent = '📍';
        }
    });
    
    // Refresh if this SSID is selected
    if (state.selectedSSID === data.ssid) {
        loadLocations(data.ssid);
    }
}

function handleLocationError(data) {
    console.log('Location error:', data);
}

function subscribeToSSID(ssid) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify({
            type: 'subscribe_ssid',
            ssid: ssid
        }));
    }
}

// ============ Event Listeners ============
function initEventListeners() {
    // Filters
    const filterInputs = ['filter-mac', 'filter-ssid'];
    filterInputs.forEach(id => {
        document.getElementById(id).addEventListener('input', debounce(() => {
            state.filters.mac = document.getElementById('filter-mac').value;
            state.filters.ssid = document.getElementById('filter-ssid').value;
            state.currentPage = 1;
            loadProbes();
        }, CONFIG.debounceDelay));
    });
    
    document.getElementById('filter-vendor').addEventListener('change', () => {
        state.filters.vendor = document.getElementById('filter-vendor').value;
        state.currentPage = 1;
        loadProbes();
    });
    
    // RSSI range
    const rssiMin = document.getElementById('filter-rssi-min');
    const rssiMax = document.getElementById('filter-rssi-max');
    
    rssiMin.addEventListener('input', () => {
        document.getElementById('rssi-min-value').textContent = rssiMin.value;
        state.filters.rssiMin = parseInt(rssiMin.value);
    });
    
    rssiMax.addEventListener('input', () => {
        document.getElementById('rssi-max-value').textContent = rssiMax.value;
        state.filters.rssiMax = parseInt(rssiMax.value);
    });
    
    rssiMin.addEventListener('change', () => loadProbes());
    rssiMax.addEventListener('change', () => loadProbes());
    
    // Checkboxes
    document.getElementById('filter-hide-randomized').addEventListener('change', (e) => {
        state.filters.hideRandomized = e.target.checked;
        state.currentPage = 1;
        loadProbes();
    });
    
    document.getElementById('filter-only-location').addEventListener('change', (e) => {
        state.filters.onlyWithLocation = e.target.checked;
        state.currentPage = 1;
        loadProbes();
    });
    
    // Clear filters
    document.getElementById('btn-clear-filters').addEventListener('click', () => {
        state.filters = {
            mac: '',
            ssid: '',
            vendor: '',
            rssiMin: -100,
            rssiMax: 0,
            hideRandomized: false,
            onlyWithLocation: false,
        };
        
        document.getElementById('filter-mac').value = '';
        document.getElementById('filter-ssid').value = '';
        document.getElementById('filter-vendor').value = '';
        document.getElementById('filter-rssi-min').value = -100;
        document.getElementById('filter-rssi-max').value = 0;
        document.getElementById('rssi-min-value').textContent = '-100';
        document.getElementById('rssi-max-value').textContent = '0';
        document.getElementById('filter-hide-randomized').checked = false;
        document.getElementById('filter-only-location').checked = false;
        
        state.currentPage = 1;
        loadProbes();
    });
    
    // Clear data
    document.getElementById('btn-clear-data').addEventListener('click', async () => {
        if (!confirm('Are you sure you want to delete ALL captured data?')) {
            return;
        }
        
        try {
            await fetch('/api/probes', { method: 'DELETE' });
            state.probes = [];
            state.totalProbes = 0;
            loadProbes();
            showToast('All data cleared', 'success');
        } catch (err) {
            showToast('Failed to clear data', 'error');
        }
    });
    
    // Sorting
    document.querySelectorAll('.sortable').forEach(th => {
        th.addEventListener('click', () => {
            const sortBy = th.dataset.sort;
            
            if (state.sortBy === sortBy) {
                state.sortOrder = state.sortOrder === 'desc' ? 'asc' : 'desc';
            } else {
                state.sortBy = sortBy;
                state.sortOrder = 'desc';
            }
            
            updateSortIndicators();
            loadProbes();
        });
    });
    
    // Pagination
    document.getElementById('btn-prev-page').addEventListener('click', () => {
        if (state.currentPage > 1) {
            state.currentPage--;
            loadProbes();
        }
    });
    
    document.getElementById('btn-next-page').addEventListener('click', () => {
        if (state.currentPage < state.totalPages) {
            state.currentPage++;
            loadProbes();
        }
    });
    
    // Location filters
    document.getElementById('loc-filter-country').addEventListener('change', () => {
        state.locationFilters.country = document.getElementById('loc-filter-country').value;
        state.locationFilters.city = '';
        document.getElementById('loc-filter-city').value = '';
        loadLocations(state.selectedSSID);
    });
    
    document.getElementById('loc-filter-city').addEventListener('change', () => {
        state.locationFilters.city = document.getElementById('loc-filter-city').value;
        loadLocations(state.selectedSSID);
    });
}

function updateSortIndicators() {
    document.querySelectorAll('.sortable').forEach(th => {
        th.classList.remove('sorted-asc', 'sorted-desc');
        const text = th.textContent.replace(/[▲▼]/g, '').trim();
        th.textContent = text;
        
        if (th.dataset.sort === state.sortBy) {
            const arrow = state.sortOrder === 'desc' ? ' ▼' : ' ▲';
            th.textContent = text + arrow;
            th.classList.add(`sorted-${state.sortOrder}`);
        }
    });
}

// ============ Data Loading ============
async function loadProbes() {
    const params = new URLSearchParams({
        limit: CONFIG.pageSize,
        offset: (state.currentPage - 1) * CONFIG.pageSize,
        sort_by: state.sortBy,
        sort_order: state.sortOrder,
    });
    
    if (state.filters.mac) params.append('mac', state.filters.mac);
    if (state.filters.ssid) params.append('ssid', state.filters.ssid);
    if (state.filters.vendor) params.append('vendor', state.filters.vendor);
    if (state.filters.rssiMin > -100) params.append('rssi_min', state.filters.rssiMin);
    if (state.filters.rssiMax < 0) params.append('rssi_max', state.filters.rssiMax);
    if (state.filters.hideRandomized) params.append('hide_randomized', 'true');
    if (state.filters.onlyWithLocation) params.append('only_with_location', 'true');
    
    try {
        const response = await fetch(`/api/probes?${params}`);
        const data = await response.json();
        
        state.probes = data.data;
        state.totalProbes = data.total;
        state.totalPages = Math.ceil(data.total / CONFIG.pageSize) || 1;
        
        renderProbeTable();
        updatePagination();
    } catch (err) {
        console.error('Failed to load probes:', err);
        showToast('Failed to load data', 'error');
    }
}

async function loadVendors() {
    try {
        const response = await fetch('/api/probes/vendors');
        const vendors = await response.json();
        
        const select = document.getElementById('filter-vendor');
        vendors.forEach(vendor => {
            const option = document.createElement('option');
            option.value = vendor;
            option.textContent = vendor;
            select.appendChild(option);
        });
    } catch (err) {
        console.error('Failed to load vendors:', err);
    }
}

async function loadStats() {
    try {
        const response = await fetch('/api/stats');
        const stats = await response.json();
        updateStatsDisplay(stats);
    } catch (err) {
        console.error('Failed to load stats:', err);
    }
}

async function loadLocations(ssid) {
    if (!ssid) return;
    
    const params = new URLSearchParams({ limit: 100 });
    if (state.locationFilters.country) params.append('country', state.locationFilters.country);
    if (state.locationFilters.city) params.append('city', state.locationFilters.city);
    
    try {
        const response = await fetch(`/api/locations/${encodeURIComponent(ssid)}?${params}`);
        const data = await response.json();
        
        // Update header
        document.getElementById('details-ssid').textContent = `📶 ${ssid}`;
        document.getElementById('details-status').textContent = data.status;
        document.getElementById('details-status').className = `status-badge status-${data.status}`;
        
        // Show/hide content
        const content = document.getElementById('details-content');
        const empty = document.getElementById('details-empty');
        
        if (data.status === 'pending' || data.status === 'processing') {
            content.style.display = 'none';
            empty.style.display = 'flex';
            empty.innerHTML = `<p>⏳ Location lookup ${data.status}... (Queue position: ${data.queue_position || '?'})</p>`;
            return;
        }
        
        if (data.status === 'not_found' || data.status === 'error') {
            content.style.display = 'none';
            empty.style.display = 'flex';
            empty.innerHTML = `<p>❌ ${data.message || 'Location not found'}</p>`;
            return;
        }
        
        content.style.display = 'flex';
        empty.style.display = 'none';
        
        // Update counts
        document.getElementById('loc-count').textContent = data.filtered_count;
        document.getElementById('loc-total').textContent = data.total_networks;
        
        // Update filters
        updateLocationFilters(data.available_filters);
        
        // Render locations
        state.locations = data.locations;
        renderLocationsTable();
        updateMap(data.locations);
        
    } catch (err) {
        console.error('Failed to load locations:', err);
        showToast('Failed to load locations', 'error');
    }
}

// ============ Rendering ============
function renderProbeTable() {
    const tbody = document.getElementById('probe-tbody');
    tbody.innerHTML = '';
    
    if (state.probes.length === 0) {
        const row = document.createElement('tr');
        row.innerHTML = '<td colspan="7" style="text-align: center; color: var(--text-muted);">No probes captured yet</td>';
        tbody.appendChild(row);
        return;
    }
    
    state.probes.forEach(probe => {
        tbody.appendChild(createProbeRow(probe));
    });
}

function createProbeRow(probe) {
    const row = document.createElement('tr');
    row.dataset.id = probe.id;
    row.dataset.ssid = probe.ssid || '';
    
    if (probe.id === state.selectedProbeId) {
        row.classList.add('selected');
    }
    
    const macClass = probe.is_randomized ? 'mac-address mac-randomized' : 'mac-address';
    const ssidDisplay = probe.ssid || '<span class="ssid-broadcast">(broadcast)</span>';
    
    row.innerHTML = `
        <td class="time-cell">${formatTime(probe.last_seen || probe.timestamp)}</td>
        <td class="${macClass}">${probe.mac_address}</td>
        <td>${ssidDisplay}</td>
        <td class="rssi-cell">${formatRSSI(probe.rssi)}</td>
        <td>${probe.vendor || '-'}</td>
        <td class="count-cell">${probe.count || 1}</td>
        <td>${formatLocationIcon(probe)}</td>
    `;
    
    row.addEventListener('click', () => selectProbe(probe));
    
    return row;
}

function selectProbe(probe) {
    state.selectedProbeId = probe.id;
    state.selectedSSID = probe.ssid;
    state.locationFilters = { country: '', city: '' };
    
    // Update selection
    document.querySelectorAll('.probe-table tr').forEach(r => r.classList.remove('selected'));
    document.querySelector(`tr[data-id="${probe.id}"]`)?.classList.add('selected');
    
    // Reset filter dropdowns
    document.getElementById('loc-filter-country').value = '';
    document.getElementById('loc-filter-city').value = '';
    
    if (probe.ssid) {
        subscribeToSSID(probe.ssid);
        loadLocations(probe.ssid);
    } else {
        document.getElementById('details-ssid').textContent = 'Broadcast probe';
        document.getElementById('details-content').style.display = 'none';
        document.getElementById('details-empty').style.display = 'flex';
        document.getElementById('details-empty').innerHTML = '<p>📡 Broadcast probes have no SSID to look up</p>';
    }
}

function renderLocationsTable() {
    const tbody = document.getElementById('locations-tbody');
    tbody.innerHTML = '';
    
    state.locations.forEach(loc => {
        const row = document.createElement('tr');
        
        const coords = `${loc.latitude.toFixed(4)}, ${loc.longitude.toFixed(4)}`;
        const street = loc.street ? `${loc.street}${loc.house_number ? ' ' + loc.house_number : ''}` : '-';
        
        row.innerHTML = `
            <td>${loc.city || '-'}</td>
            <td>${street}</td>
            <td><small>${coords}</small></td>
        `;
        
        row.addEventListener('click', () => {
            // Pan to location on map
            state.map.setView([loc.latitude, loc.longitude], 15);
            
            // Find and open marker popup
            state.markers.forEach(m => {
                const pos = m.getLatLng();
                if (Math.abs(pos.lat - loc.latitude) < 0.0001 && 
                    Math.abs(pos.lng - loc.longitude) < 0.0001) {
                    m.openPopup();
                }
            });
        });
        
        tbody.appendChild(row);
    });
}

function updateLocationFilters(filters) {
    const countrySelect = document.getElementById('loc-filter-country');
    const citySelect = document.getElementById('loc-filter-city');
    
    // Preserve current selections
    const currentCountry = countrySelect.value;
    const currentCity = citySelect.value;
    
    // Update countries
    countrySelect.innerHTML = '<option value="">All countries</option>';
    filters.countries.forEach(c => {
        const option = document.createElement('option');
        option.value = c.code || c.name;
        option.textContent = `${c.name} (${c.count})`;
        countrySelect.appendChild(option);
    });
    countrySelect.value = currentCountry;
    
    // Update cities
    citySelect.innerHTML = '<option value="">All cities</option>';
    filters.cities.forEach(c => {
        const option = document.createElement('option');
        option.value = c.name;
        option.textContent = `${c.name} (${c.count})`;
        citySelect.appendChild(option);
    });
    citySelect.value = currentCity;
}

function updateStatsDisplay(stats) {
    document.getElementById('stat-probes').textContent = stats.total_probes || 0;
    document.getElementById('stat-macs').textContent = stats.unique_macs || 0;
    document.getElementById('stat-ssids').textContent = stats.unique_ssids || 0;
    document.getElementById('stat-randomized').textContent = `${stats.randomized_macs_percent || 0}%`;
    document.getElementById('stat-wigle').textContent = 
        `${stats.wigle_queries_today || 0}/${stats.wigle_queries_limit || 50}`;
}

function updatePagination() {
    document.getElementById('page-info').textContent = 
        `Page ${state.currentPage} of ${state.totalPages}`;
    document.getElementById('btn-prev-page').disabled = state.currentPage <= 1;
    document.getElementById('btn-next-page').disabled = state.currentPage >= state.totalPages;
}

function updateSnifferStatus(running) {
    const badge = document.getElementById('sniffer-status');
    if (running) {
        badge.textContent = '▶️ Running';
        badge.className = 'status-badge status-running';
    } else {
        badge.textContent = '⏹️ Stopped';
        badge.className = 'status-badge status-stopped';
    }
}

// ============ Helpers ============
function formatTime(isoString) {
    if (!isoString) return '-';
    const date = new Date(isoString);
    return date.toLocaleTimeString();
}

function formatRSSI(rssi) {
    if (rssi === null || rssi === undefined) return '-';
    
    const strength = rssi > -50 ? 'strong' : rssi > -70 ? 'medium' : 'weak';
    const bars = rssi > -50 ? 4 : rssi > -60 ? 3 : rssi > -70 ? 2 : 1;
    
    let html = '<span class="rssi-indicator">';
    for (let i = 0; i < 4; i++) {
        const active = i < bars;
        html += `<span class="rssi-bar ${active ? strength : ''}"></span>`;
    }
    html += ` ${rssi}</span>`;
    
    return html;
}

function formatLocationIcon(probe) {
    if (!probe.ssid) {
        return '<span class="location-icon no-location" title="Broadcast probe">-</span>';
    }
    
    if (probe.has_location) {
        return '<span class="location-icon has-location" title="Location found">📍</span>';
    }
    
    return '<span class="location-icon pending" title="Location pending">⏳</span>';
}

function debounce(fn, delay) {
    let timeout;
    return function(...args) {
        clearTimeout(timeout);
        timeout = setTimeout(() => fn.apply(this, args), delay);
    };
}

function showToast(message, type = 'info') {
    // Create toast if doesn't exist
    let toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        toast.className = 'toast';
        document.body.appendChild(toast);
    }
    
    toast.textContent = message;
    toast.className = `toast show ${type}`;
    
    setTimeout(() => {
        toast.className = 'toast';
    }, 3000);
}
