// State Management
const state = {
    user: null,
    currentView: 'dashboard',
    companies: [],
    tokens: [],
    endpoints: [],
    chains: [],
    steps: [],
    activeAlert: false
};

// Form schemas for dynamic CRUD modals
const schemas = {
    companies: {
        title: "Company",
        fields: [
            { name: "name", label: "Company Name", type: "text", required: true }
        ]
    },
    tokens: {
        title: "Auth Token",
        fields: [
            { name: "company_id", label: "Company", type: "select", options: [], required: true },
            { name: "token_name", label: "Token Name", type: "text", required: true },
            { name: "auth_type", label: "Auth Type", type: "select", options: ["bearer", "api_key", "basic", "oauth2"], required: true },
            { name: "encrypted_token", label: "Token Value / API Key", type: "text", required: false },
            { name: "refresh_token", label: "Refresh Token (OAuth2)", type: "text", required: false },
            { name: "client_id", label: "Client ID (OAuth2/Basic)", type: "text", required: false },
            { name: "client_secret", label: "Client Secret (OAuth2/Basic)", type: "text", required: false },
            { name: "token_url", label: "Token URL (OAuth2)", type: "text", required: false },
            { name: "expires_at", label: "Expires At (ISO DateTime)", type: "text", required: false },
            { name: "api_key_header", label: "API Key Header (e.g. X-API-Key)", type: "text", required: false }
        ]
    },
    endpoints: {
        title: "Endpoint",
        fields: [
            { name: "company_id", label: "Company", type: "select", options: [], required: true },
            { name: "endpoint_name", label: "Endpoint Name", type: "text", required: true },
            { name: "endpoint_url", label: "Endpoint URL", type: "text", required: true },
            { name: "frequency_seconds", label: "Frequency (Seconds)", type: "number", required: true, min: 1, default: 60 },
            { name: "method", label: "HTTP Method", type: "select", options: ["GET", "POST", "PUT", "DELETE", "PATCH"], required: true, default: "GET" },
            { name: "headers", label: "Headers (JSON String)", type: "textarea", required: false },
            { name: "request_body", label: "Request Body (JSON String)", type: "textarea", required: false },
            { name: "timeout_seconds", label: "Timeout (Seconds)", type: "number", required: true, default: 10 },
            { name: "auth_type", label: "Auth Type", type: "select", options: ["none", "bearer", "api_key", "basic", "oauth2"], required: true, default: "none" },
            { name: "token_id", label: "Auth Token Reference", type: "select", options: [], required: false },
            { name: "enabled", label: "Enabled", type: "select", options: ["true", "false"], required: true, default: "true" }
        ]
    },
    chains: {
        title: "Sequence Chain",
        fields: [
            { name: "company_id", label: "Company", type: "select", options: [], required: true },
            { name: "chain_name", label: "Sequence Name", type: "text", required: true },
            { name: "frequency_seconds", label: "Frequency (Seconds)", type: "number", required: true, default: 60 },
            { name: "enabled", label: "Enabled", type: "select", options: ["true", "false"], required: true, default: "true" }
        ]
    },
    probe_chain_steps: {
        title: "Sequence Step",
        fields: [
            { name: "chain_id", label: "Sequence ID", type: "number", required: true, readonly: true },
            { name: "endpoint_id", label: "Endpoint to Call", type: "select", options: [], required: true },
            { name: "step_number", label: "Step Number (order)", type: "number", required: true, min: 1 },
            { name: "extract_json_path", label: "Extract JSON Path (JSONPath expression)", type: "text", required: false },
            { name: "store_as", label: "Store Extracted Value As (Variable Name)", type: "text", required: false }
        ]
    },
    steps: {
        title: "Sequence Step",
        fields: [
            { name: "chain_id", label: "Sequence Chain", type: "select", options: [], required: true },
            { name: "endpoint_id", label: "Endpoint to Call", type: "select", options: [], required: true },
            { name: "step_number", label: "Step Number (order)", type: "number", required: true, min: 1 },
            { name: "extract_json_path", label: "Extract JSON Path (JSONPath expression)", type: "text", required: false },
            { name: "store_as", label: "Store Extracted Value As (Variable Name)", type: "text", required: false }
        ]
    }
};

// API Helpers
async function apiCall(url, method = 'GET', body = null) {
    const headers = {};
    if (state.user && state.user.access_token) {
        headers['Authorization'] = `Bearer ${state.user.access_token}`;
    }
    
    const options = { method, headers };
    
    if (body) {
        if (method === 'GET' || url.startsWith('/companies') || url.startsWith('/tokens') || url.startsWith('/endpoints') || url.startsWith('/probe_chains') || url.startsWith('/probe_chain_steps')) {
            const params = new URLSearchParams();
            for (const [key, val] of Object.entries(body)) {
                if (val !== null && val !== undefined && val !== '') {
                    params.append(key, val);
                }
            }
            const separator = url.includes('?') ? '&' : '?';
            url = `${url}${separator}${params.toString()}`;
        } else {
            headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }
    }
    
    const response = await fetch(url, options);
    if (!response.ok) {
        if (response.status === 401 && !url.endsWith('/login')) {
            logout();
            throw new Error("Session expired. Please log in again.");
        }
        const err = await response.json();
        let errMsg = "API call failed";
        if (err.detail) {
            if (typeof err.detail === 'string') {
                errMsg = err.detail;
            } else if (Array.isArray(err.detail)) {
                errMsg = err.detail.map(d => `${d.loc.slice(1).join('.')}: ${d.msg}`).join(', ');
            } else if (typeof err.detail === 'object') {
                errMsg = JSON.stringify(err.detail);
            }
        }
        throw new Error(errMsg);
    }
    return response.json();
}

// Authentication Flow
document.getElementById('login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    const errorEl = document.getElementById('login-error');
    errorEl.textContent = '';
    
    try {
        const data = await apiCall('/login', 'POST', { username, password });
        state.user = data;
        localStorage.setItem('user', JSON.stringify(data));
        showApp();
        loadAllData();
    } catch (err) {
        errorEl.textContent = err.message;
    }
});

document.getElementById('logout-btn').addEventListener('click', logout);

function logout() {
    state.user = null;
    localStorage.removeItem('user');
    apiCall('/logout', 'POST').catch(() => {});
    document.getElementById('app-container').classList.add('hidden');
    document.getElementById('login-overlay').classList.remove('hidden');
}

function showApp() {
    document.getElementById('login-overlay').classList.add('hidden');
    document.getElementById('app-container').classList.remove('hidden');
    document.getElementById('user-display-name').textContent = state.user.username;
    
    const scopeBadge = document.getElementById('tenant-scope-badge');
    const roleBadge = document.getElementById('user-display-role');
    
    roleBadge.textContent = state.user.role.toUpperCase();
    
    if (state.user.company_id) {
        scopeBadge.textContent = `Scope: Company ID ${state.user.company_id}`;
        // Hide Company view since company is hard-scoped
        document.querySelector('[data-view="companies"]').classList.add('hidden');
    } else {
        scopeBadge.textContent = "Scope: Global";
        document.querySelector('[data-view="companies"]').classList.remove('hidden');
    }
    
    // If read_only, hide Add New actions
    const addNewBtn = document.getElementById('btn-add-new');
    if (state.user.role === 'read_only') {
        addNewBtn.style.display = 'none';
    } else {
        addNewBtn.style.display = 'block';
    }
}

// Navigation
document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', (e) => {
        e.preventDefault();
        document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
        item.classList.add('active');
        const view = item.getAttribute('data-view');
        switchView(view);
    });
});

function switchView(view) {
    state.currentView = view;
    
    // Reset search inputs
    const crudSearch = document.getElementById('crud-search');
    if (crudSearch) crudSearch.value = '';
    const dashSearch = document.getElementById('dashboard-search');
    if (dashSearch) dashSearch.value = '';
    
    document.getElementById('view-title').textContent = view.charAt(0).toUpperCase() + view.slice(1);
    
    // Hide all view sub-sections
    document.getElementById('view-dashboard').classList.add('hidden');
    document.getElementById('view-crud').classList.add('hidden');
    
    if (view === 'dashboard') {
        document.getElementById('view-dashboard').classList.remove('hidden');
        renderDashboard();
    } else {
        document.getElementById('view-crud').classList.remove('hidden');
        renderCRUDTable(view);
    }
}

// Load Data
async function loadAllData() {
    const overlay = document.getElementById('loading-overlay');
    if (overlay) overlay.classList.remove('hidden');
    const startTime = Date.now();
    try {
        if (!state.user.company_id) {
            state.companies = await apiCall('/companies');
        } else {
            const comp = await apiCall(`/companies/${state.user.company_id}`);
            state.companies = [comp];
        }
        state.tokens = await apiCall('/tokens');
        state.endpoints = await apiCall('/endpoints');
        state.chains = await apiCall('/probe_chains');
        state.steps = await apiCall('/probe_chain_steps');
        
        // Refresh views
        if (state.currentView === 'dashboard') {
            renderDashboard();
        } else {
            renderCRUDTable(state.currentView);
        }
        
        // Check for active alerts in audit logs
        const logs = await apiCall('/audit-logs');
        const recentAlerts = logs.filter(l => l[2].includes("ALERT_FIRED"));
        const alertBanner = document.getElementById('alerts-banner');
        if (recentAlerts.length > 0) {
            state.activeAlert = true;
            alertBanner.classList.remove('hidden');
            
            let epName = "Unknown";
            let latVal = "N/A";
            const alertText = recentAlerts[0][3];
            const match = alertText.match(/Endpoint (.+?) \(Company (.+?)\) has p95 latency > 1s \((.+?)\)/);
            if (match) {
                epName = match[1];
                latVal = match[3];
            } else {
                epName = alertText;
            }
            
            document.getElementById('alert-endpoint-val').textContent = epName;
            document.getElementById('alert-latency-val').textContent = latVal;
            
            const alertTime = new Date(recentAlerts[0][4]);
            if (!isNaN(alertTime)) {
                document.getElementById('alert-since-val').textContent = alertTime.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
            } else {
                document.getElementById('alert-since-val').textContent = "Just now";
            }
        } else {
            state.activeAlert = false;
            alertBanner.classList.add('hidden');
        }
    } catch (err) {
        console.error("Data load failed:", err);
    } finally {
        const elapsed = Date.now() - startTime;
        const remaining = 500 - elapsed;
        if (remaining > 0) {
            await new Promise(resolve => setTimeout(resolve, remaining));
        }
        if (overlay) overlay.classList.add('hidden');
    }
}

// Render Dashboard
function renderDashboard() {
    const totalEl = document.getElementById('stat-total-endpoints');
    const failedEl = document.getElementById('stat-failed-probes');
    const successEl = document.getElementById('stat-success-rate');
    const body = document.getElementById('dashboard-table-body');
    
    // Real metric calculation
    const activeEndpoints = state.endpoints.filter(e => e[11]);
    const failedCount = activeEndpoints.filter(e => e[12] === null || e[12] === undefined || e[12] >= 400).length;
    const successfulCount = activeEndpoints.filter(e => e[12] !== null && e[12] !== undefined && e[12] >= 200 && e[12] < 400).length;
    const successRate = activeEndpoints.length > 0 ? `${((successfulCount / activeEndpoints.length) * 100).toFixed(1)}%` : "100%";
    
    // Populate cards
    const sysStatusEl = document.getElementById('stat-system-status');
    if (state.activeAlert) {
        sysStatusEl.textContent = "Incident Active";
        sysStatusEl.className = "stat-value text-danger";
    } else {
        sysStatusEl.textContent = "Operational";
        sysStatusEl.className = "stat-value text-success";
    }
    
    totalEl.textContent = state.endpoints.length;
    document.getElementById('stat-trend-endpoints').textContent = `↑ ${activeEndpoints.length} Active`;
    
    // Calculate average latency
    const latencies = activeEndpoints.map(e => e[13]).filter(l => l !== null && l !== undefined && l > 0);
    const avgLatency = latencies.length > 0 ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length) : 0;
    document.getElementById('stat-avg-latency').textContent = avgLatency > 0 ? `${avgLatency} ms` : '-';
    
    successEl.textContent = successRate;
    document.getElementById('stat-active-sequences').textContent = state.chains.length;
    
    const activeAlertsVal = state.activeAlert ? 1 : 0;
    document.getElementById('stat-active-alerts').textContent = activeAlertsVal;
    document.getElementById('stat-trend-alerts').textContent = `${activeAlertsVal} Active`;
    
    // Search filter
    const searchQuery = document.getElementById('dashboard-search')?.value.toLowerCase() || '';
    const filteredEndpoints = state.endpoints.filter(e => {
        const comp = state.companies.find(c => c.id === e[1]) || { name: '' };
        return e[2].toLowerCase().includes(searchQuery) ||
               e[3].toLowerCase().includes(searchQuery) ||
               e[5].toLowerCase().includes(searchQuery) ||
               comp.name.toLowerCase().includes(searchQuery);
    });
    
    body.innerHTML = '';
    filteredEndpoints.forEach(e => {
        const tr = document.createElement('tr');
        // e structure: id(0), company_id(1), name(2), url(3), freq(4), method(5), headers(6), body(7), timeout(8), auth_type(9), token_id(10), enabled(11), status_code(12), latency_ms(13)
        const comp = state.companies.find(c => c.id === e[1]) || { name: `ID: ${e[1]}` };
        
        const isEnabled = e[11];
        const statusCode = e[12];
        const latencyVal = e[13] !== null && e[13] !== undefined ? Math.round(e[13]) : null;
        
        const companyAvatar = `<span class="company-avatar" style="background: rgba(59, 130, 246, 0.15); border-radius: 4px; border: 1px solid var(--border-dark); padding: 0.1rem 0.2rem; font-size: 0.8rem; margin-right: 0.5rem;">🟦</span>`;
        
        const statusBadgeHtml = getStatusBadge(isEnabled, statusCode, latencyVal);
        const latencyBarHtml = getLatencyProgressBar(latencyVal);

        tr.innerHTML = `
            <td>
                <div class="company-cell">
                    ${companyAvatar}
                    <span>${comp.name}</span>
                </div>
            </td>
            <td>
                <div class="endpoint-name-cell">
                    <span class="endpoint-name-text">${e[2]}</span>
                </div>
            </td>
            <td><code class="url-code">${e[3]}</code></td>
            <td><span class="endpoint-method-badge method-${e[5].toLowerCase()}">${e[5]}</span></td>
            <td>${statusBadgeHtml}</td>
            <td>${latencyBarHtml}</td>
            <td>
                <div class="freq-cell">
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /></svg>
                    <span>Every ${e[4]}s</span>
                </div>
            </td>
        `;
        body.appendChild(tr);
    });
    
    if (filteredEndpoints.length === 0) {
        body.innerHTML = `
            <tr>
                <td colspan="7">
                    <div class="empty-state">
                        <div class="empty-state-icon">🔗</div>
                        <h4>${searchQuery ? 'No matching endpoints found' : 'No endpoints yet'}</h4>
                        <p>${searchQuery ? 'Try adjusting your search criteria.' : 'Create your first endpoint under Management > Endpoints to begin monitoring.'}</p>
                    </div>
                </td>
            </tr>
        `;
    }
    
    drawFallbackCharts();
}

function getLatencyProgressBar(latencyVal) {
    if (latencyVal === null || latencyVal === undefined || latencyVal === 0) {
        return `<div class="latency-bar-container">-</div>`;
    }
    const maxRep = 1500;
    const filledBlocks = Math.min(10, Math.max(1, Math.round((latencyVal / maxRep) * 10)));
    const emptyBlocks = 10 - filledBlocks;
    
    const fillChar = "█";
    const emptyChar = "░";
    const barText = fillChar.repeat(filledBlocks) + emptyChar.repeat(emptyBlocks);
    
    let barColorClass = "healthy";
    let textColor = "text-success";
    if (latencyVal > 1000) {
        barColorClass = "error";
        textColor = "text-danger";
    } else if (latencyVal > 500) {
        barColorClass = "warning";
        textColor = "text-warning";
    }
    
    return `
        <div class="latency-bar-container" title="${latencyVal}ms">
            <div class="latency-bar">
                <div class="latency-bar-fill ${barColorClass}" style="width: ${filledBlocks * 10}%;"></div>
            </div>
            <span class="${textColor}" style="font-weight: 500; font-family: monospace;">${barText} ${latencyVal}ms</span>
        </div>
    `;
}

function getStatusBadge(isEnabled, statusCode, latencyVal) {
    let statusClass = 'status-info';
    let statusText = 'Pending';
    let dotColor = '#3b82f6';
    
    if (!isEnabled) {
        statusClass = 'status-maintenance';
        statusText = 'Disabled';
        dotColor = '#8b5cf6';
    } else if (statusCode === null || statusCode === undefined) {
        statusClass = 'status-info';
        statusText = 'Pending';
        dotColor = '#3b82f6';
    } else if (statusCode >= 200 && statusCode < 300) {
        if (latencyVal && latencyVal > 1000) {
            statusClass = 'status-warning';
            statusText = 'Warning';
            dotColor = '#f59e0b';
        } else {
            statusClass = 'status-healthy';
            statusText = 'Healthy';
            dotColor = '#22c55e';
        }
    } else if (statusCode >= 300 && statusCode < 400) {
        statusClass = 'status-warning';
        statusText = 'Redirect';
        dotColor = '#f59e0b';
    } else {
        statusClass = 'status-error';
        statusText = 'Error';
        dotColor = '#ef4444';
    }
    
    return `<span class="status-pill ${statusClass}"><span class="status-dot" style="background-color: ${dotColor};"></span>● ${statusText}</span>`;
}

function drawFallbackCharts() {
    const latencyChart = document.getElementById('fallback-latency-chart');
    const errorChart = document.getElementById('fallback-error-chart');
    if (!latencyChart || !errorChart) return;
    
    const active = state.endpoints.filter(e => e[11] && e[13] > 0);
    let latPoints = active.map(e => ({ name: e[2], value: e[13] })).slice(0, 12);
    if (latPoints.length === 0) {
        latPoints = [
            { name: 'Gateway', value: 120 },
            { name: 'Auth Server', value: 340 },
            { name: 'User Store', value: 80 },
            { name: 'Billing', value: 750 },
            { name: 'Products', value: 210 },
            { name: 'Cart', value: 140 },
            { name: 'Shipping', value: 300 }
        ];
    }
    
    latencyChart.innerHTML = '';
    latPoints.forEach(pt => {
        const container = document.createElement('div');
        container.className = 'chart-bar-container';
        
        let barColor = '#22c55e';
        if (pt.value > 800) barColor = '#ef4444';
        else if (pt.value > 400) barColor = '#f59e0b';
        
        const heightPct = Math.min(90, Math.max(10, (pt.value / 1200) * 100));
        
        container.innerHTML = `
            <div class="chart-bar" style="height: ${heightPct}%; background-color: ${barColor};" title="${pt.name}: ${Math.round(pt.value)}ms"></div>
            <div class="chart-label" style="max-width: 60px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${pt.name}</div>
        `;
        latencyChart.appendChild(container);
    });
    
    let count2xx = 0, count3xx = 0, count4xx = 0, count5xx = 0;
    state.endpoints.forEach(e => {
        if (e[11] && e[12] > 0) {
            if (e[12] >= 200 && e[12] < 300) count2xx++;
            else if (e[12] >= 300 && e[12] < 400) count3xx++;
            else if (e[12] >= 400 && e[12] < 500) count4xx++;
            else if (e[12] >= 500) count5xx++;
        }
    });
    
    if (count2xx === 0 && count3xx === 0 && count4xx === 0 && count5xx === 0) {
        count2xx = 8; count3xx = 1; count4xx = 0; count5xx = 0;
    }
    
    const total = count2xx + count3xx + count4xx + count5xx;
    const pct2xx = (count2xx / total) * 100;
    const pct3xx = (count3xx / total) * 100;
    const pct4xx = (count4xx / total) * 100;
    const pct5xx = (count5xx / total) * 100;
    
    errorChart.innerHTML = `
        <div class="chart-bar-container">
            <div class="chart-bar" style="height: ${pct2xx}%; background-color: #22c55e;" title="2xx: ${count2xx}"></div>
            <div class="chart-label">2xx Success</div>
        </div>
        <div class="chart-bar-container">
            <div class="chart-bar" style="height: ${pct3xx}%; background-color: #f59e0b;" title="3xx: ${count3xx}"></div>
            <div class="chart-label">3xx Redirect</div>
        </div>
        <div class="chart-bar-container">
            <div class="chart-bar" style="height: ${pct4xx}%; background-color: #3b82f6;" title="4xx: ${count4xx}"></div>
            <div class="chart-label">4xx Client</div>
        </div>
        <div class="chart-bar-container">
            <div class="chart-bar" style="height: ${pct5xx}%; background-color: #ef4444;" title="5xx: ${count5xx}"></div>
            <div class="chart-label">5xx Server</div>
        </div>
    `;
}

// Render CRUD tables
function renderCRUDTable(view) {
    const head = document.getElementById('crud-table-head');
    const body = document.getElementById('crud-table-body');
    head.innerHTML = '';
    body.innerHTML = '';
    
    const readOnly = state.user.role === 'read_only';
    const searchQuery = document.getElementById('crud-search')?.value.toLowerCase() || '';
    
    if (view === 'companies') {
        head.innerHTML = `<tr><th>ID</th><th>Company Name</th>${readOnly ? '' : '<th>Actions</th>'}</tr>`;
        const filtered = state.companies.filter(c => c.name.toLowerCase().includes(searchQuery));
        filtered.forEach(c => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${c.id}</td>
                <td><strong>${c.name}</strong></td>
                ${readOnly ? '' : `<td>
                    <button class="btn btn-secondary btn-sm edit-btn" data-id="${c.id}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm delete-btn" data-id="${c.id}">🗑️ Delete</button>
                </td>`}
            `;
            body.appendChild(tr);
        });
        if (filtered.length === 0) {
            body.innerHTML = `<tr><td colspan="${readOnly ? 2 : 3}"><div class="empty-state"><div class="empty-state-icon">🏢</div><h4>No companies found</h4><p>${searchQuery ? 'Try adjusting your search term.' : 'Get started by adding a company.'}</p></div></td></tr>`;
        }
    } else if (view === 'tokens') {
        head.innerHTML = `<tr><th>ID</th><th>Company</th><th>Token Name</th><th>Auth Type</th><th>Expires At</th>${readOnly ? '' : '<th>Actions</th>'}</tr>`;
        const filtered = state.tokens.filter(t => {
            const comp = state.companies.find(c => c.id === t[1]) || { name: '' };
            return t[2].toLowerCase().includes(searchQuery) ||
                   t[3].toLowerCase().includes(searchQuery) ||
                   comp.name.toLowerCase().includes(searchQuery);
        });
        filtered.forEach(t => {
            const comp = state.companies.find(c => c.id === t[1]) || { name: `ID: ${t[1]}` };
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${t[0]}</td>
                <td>${comp.name}</td>
                <td><strong>${t[2]}</strong></td>
                <td><span class="badge">${t[3].toUpperCase()}</span></td>
                <td>${t[9] || 'Never'}</td>
                ${readOnly ? '' : `<td>
                    <button class="btn btn-secondary btn-sm edit-btn" data-id="${t[0]}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm delete-btn" data-id="${t[0]}">🗑️ Delete</button>
                </td>`}
            `;
            body.appendChild(tr);
        });
        if (filtered.length === 0) {
            body.innerHTML = `<tr><td colspan="${readOnly ? 5 : 6}"><div class="empty-state"><div class="empty-state-icon">🔑</div><h4>No auth tokens found</h4><p>${searchQuery ? 'Try adjusting your search term.' : 'Create an auth token to begin.'}</p></div></td></tr>`;
        }
    } else if (view === 'endpoints') {
        head.innerHTML = `<tr><th>ID</th><th>Company</th><th>Endpoint</th><th>URL</th><th>Method</th><th>Auth</th><th>Enabled</th>${readOnly ? '' : '<th>Actions</th>'}</tr>`;
        const filtered = state.endpoints.filter(e => {
            const comp = state.companies.find(c => c.id === e[1]) || { name: '' };
            return e[2].toLowerCase().includes(searchQuery) ||
                   e[3].toLowerCase().includes(searchQuery) ||
                   e[5].toLowerCase().includes(searchQuery) ||
                   comp.name.toLowerCase().includes(searchQuery);
        });
        filtered.forEach(e => {
            const comp = state.companies.find(c => c.id === e[1]) || { name: `ID: ${e[1]}` };
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${e[0]}</td>
                <td>${comp.name}</td>
                <td><strong>${e[2]}</strong></td>
                <td><code>${e[3]}</code></td>
                <td><span class="badge">${e[5]}</span></td>
                <td><span class="badge">${e[9].toUpperCase()}</span></td>
                <td><span class="badge ${e[11] ? 'text-success' : 'text-danger'}">${e[11] ? 'Yes' : 'No'}</span></td>
                ${readOnly ? '' : `<td>
                    <button class="btn btn-secondary btn-sm edit-btn" data-id="${e[0]}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm delete-btn" data-id="${e[0]}">🗑️ Delete</button>
                </td>`}
            `;
            body.appendChild(tr);
        });
        if (filtered.length === 0) {
            body.innerHTML = `<tr><td colspan="${readOnly ? 7 : 8}"><div class="empty-state"><div class="empty-state-icon">🔗</div><h4>No endpoints found</h4><p>${searchQuery ? 'Try adjusting your search term.' : 'Add your first endpoint to start monitoring.'}</p></div></td></tr>`;
        }
    } else if (view === 'chains') {
        head.innerHTML = `<tr><th>ID</th><th>Company</th><th>Sequence Name</th><th>Frequency</th><th>Enabled</th>${readOnly ? '' : '<th>Actions</th>'}</tr>`;
        const filtered = state.chains.filter(chain => {
            const comp = state.companies.find(c => c.id === chain[1]) || { name: '' };
            return chain[2].toLowerCase().includes(searchQuery) ||
                   comp.name.toLowerCase().includes(searchQuery);
        });
        filtered.forEach(chain => {
            const comp = state.companies.find(c => c.id === chain[1]) || { name: `ID: ${chain[1]}` };
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${chain[0]}</td>
                <td>${comp.name}</td>
                <td><strong>${chain[2]}</strong></td>
                <td>${chain[3]}s</td>
                <td><span class="badge ${chain[4] ? 'text-success' : 'text-danger'}">${chain[4] ? 'Yes' : 'No'}</span></td>
                ${readOnly ? '' : `<td>
                    <button class="btn btn-primary btn-sm steps-btn" data-id="${chain[0]}">🔗 Steps</button>
                    <button class="btn btn-secondary btn-sm edit-btn" data-id="${chain[0]}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm delete-btn" data-id="${chain[0]}">🗑️ Delete</button>
                </td>`}
            `;
            body.appendChild(tr);
        });
        if (filtered.length === 0) {
            body.innerHTML = `<tr><td colspan="${readOnly ? 5 : 6}"><div class="empty-state"><div class="empty-state-icon">⛓️</div><h4>No sequences found</h4><p>${searchQuery ? 'Try adjusting your search term.' : 'Define sequences for step-by-step calls.'}</p></div></td></tr>`;
        }
    } else if (view === 'steps') {
        head.innerHTML = `<tr><th>ID</th><th>Sequence Chain</th><th>Step #</th><th>Endpoint Name</th><th>Method & URL</th><th>Extract JSON Path</th><th>Store As</th>${readOnly ? '' : '<th>Actions</th>'}</tr>`;
        const filtered = state.steps.filter(step => {
            const chain = state.chains.find(ch => ch[0] === step[1]) || { name: '' };
            const ep = state.endpoints.find(e => e[0] === step[2]) || { name: '', url: '' };
            const chainName = chain[2] || '';
            const epName = ep[2] || '';
            const epUrl = ep[3] || '';
            return chainName.toLowerCase().includes(searchQuery) ||
                   epName.toLowerCase().includes(searchQuery) ||
                   epUrl.toLowerCase().includes(searchQuery) ||
                   (step[4] && step[4].toLowerCase().includes(searchQuery)) ||
                   (step[5] && step[5].toLowerCase().includes(searchQuery));
        });
        filtered.forEach(step => {
            const chain = state.chains.find(ch => ch[0] === step[1]) || { name: `ID: ${step[1]}` };
            const ep = state.endpoints.find(e => e[0] === step[2]) || { name: `ID: ${step[2]}`, url: '', method: '' };
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${step[0]}</td>
                <td><strong>${chain[2]}</strong></td>
                <td><strong># ${step[3]}</strong></td>
                <td>${ep[2]}</td>
                <td><code>[${ep[5] || 'GET'}]</code> <small style="color: var(--text-secondary);">${ep[3]}</small></td>
                <td><code>${step[4] || '-'}</code></td>
                <td><span style="color: var(--accent-blue); font-weight: 500;">${step[5] || '-'}</span></td>
                ${readOnly ? '' : `<td>
                    <button class="btn btn-secondary btn-sm edit-btn" data-id="${step[0]}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm delete-btn" data-id="${step[0]}">🗑️ Delete</button>
                </td>`}
            `;
            body.appendChild(tr);
        });
        if (filtered.length === 0) {
            body.innerHTML = `<tr><td colspan="${readOnly ? 7 : 8}"><div class="empty-state"><div class="empty-state-icon">⚙️</div><h4>No sequence steps found</h4><p>${searchQuery ? 'Try adjusting your search term.' : 'Define step sequences for workflows.'}</p></div></td></tr>`;
        }
    } else if (view === 'audit') {
        head.innerHTML = `<tr><th>ID</th><th>Actor</th><th>Action</th><th>Timestamp</th><th>Details</th></tr>`;
        apiCall('/audit-logs').then(logs => {
            const filtered = logs.filter(l => {
                return l[1].toLowerCase().includes(searchQuery) ||
                       l[2].toLowerCase().includes(searchQuery) ||
                       l[4].toLowerCase().includes(searchQuery);
            });
            filtered.forEach(l => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${l[0]}</td>
                    <td><span class="badge">${l[1]}</span></td>
                    <td><strong>${l[2]}</strong></td>
                    <td><small>${l[3]}</small></td>
                    <td><code>${l[4]}</code></td>
                `;
                body.appendChild(tr);
            });
            if (filtered.length === 0) {
                body.innerHTML = `<tr><td colspan="5"><div class="empty-state"><div class="empty-state-icon">📜</div><h4>No audit logs found</h4><p>Logs will appear when operations occur.</p></div></td></tr>`;
            }
            attachCRUDListeners(body, readOnly, view);
        });
        return;
    }
    
    attachCRUDListeners(body, readOnly, view);
}

function attachCRUDListeners(body, readOnly, view) {
    if (!readOnly) {
        body.querySelectorAll('.steps-btn').forEach(btn => {
            btn.addEventListener('click', () => openStepsModal(btn.getAttribute('data-id')));
        });
        body.querySelectorAll('.edit-btn').forEach(btn => {
            btn.addEventListener('click', () => openFormModal(view, btn.getAttribute('data-id')));
        });
        body.querySelectorAll('.delete-btn').forEach(btn => {
            btn.addEventListener('click', () => deleteItem(view, btn.getAttribute('data-id')));
        });
    }
}

// Modal Form Operations
const modal = document.getElementById('modal-container');
const modalForm = document.getElementById('modal-form');
const fieldsContainer = document.getElementById('modal-fields-container');
let currentEditId = null;
let activeChainId = null;
let activeSteps = [];

document.getElementById('btn-add-new').addEventListener('click', () => openFormModal(state.currentView));
document.getElementById('modal-close').addEventListener('click', closeModal);
document.getElementById('modal-btn-cancel').addEventListener('click', closeModal);

function openFormModal(view, id = null) {
    currentEditId = id;
    currentFormView = view;
    const schema = schemas[view];
    document.getElementById('modal-title').textContent = `${id ? 'Edit' : 'Add New'} ${schema.title}`;
    fieldsContainer.innerHTML = '';
    
    let editItem = null;
    if (id) {
        if (view === 'companies') editItem = state.companies.find(c => c.id == id);
        else if (view === 'tokens') editItem = state.tokens.find(t => t[0] == id);
        else if (view === 'endpoints') editItem = state.endpoints.find(e => e[0] == id);
        else if (view === 'chains') editItem = state.chains.find(ch => ch[0] == id);
        else if (view === 'probe_chain_steps') editItem = activeSteps.find(s => s[0] == id);
        else if (view === 'steps') editItem = state.steps.find(s => s[0] == id);
    }
    
    schema.fields.forEach(field => {
        const group = document.createElement('div');
        group.classList.add('form-group');
        if (field.name === 'endpoint_url' || field.name === 'headers' || field.name === 'request_body' ||
            field.name === 'encrypted_token' || field.name === 'refresh_token' || field.name === 'client_secret' || field.name === 'token_url') {
            group.classList.add('full-width');
        }
        
        const label = document.createElement('label');
        label.textContent = field.label;
        group.appendChild(label);
        
        let value = '';
        if (id && editItem) {
            // Mapping DB tuple to form values
            if (view === 'companies') {
                value = editItem.name;
            } else if (view === 'tokens') {
                const idx = ["id", "company_id", "token_name", "auth_type", "encrypted_token", "refresh_token", "client_id", "client_secret", "token_url", "expires_at", "api_key_header"].indexOf(field.name);
                value = editItem[idx];
            } else if (view === 'endpoints') {
                const idx = ["id", "company_id", "endpoint_name", "endpoint_url", "frequency_seconds", "method", "headers", "request_body", "timeout_seconds", "auth_type", "token_id", "enabled"].indexOf(field.name);
                value = editItem[idx];
                if (field.name === 'enabled') value = value ? 'true' : 'false';
            } else if (view === 'chains') {
                const idx = ["id", "company_id", "chain_name", "frequency_seconds", "enabled"].indexOf(field.name);
                value = editItem[idx];
                if (field.name === 'enabled') value = value ? 'true' : 'false';
            } else if (view === 'probe_chain_steps' || view === 'steps') {
                const idx = ["id", "chain_id", "endpoint_id", "step_number", "extract_json_path", "store_as"].indexOf(field.name);
                value = editItem[idx];
            }
        } else {
            value = field.default !== undefined ? field.default : '';
            if (view === 'probe_chain_steps' && field.name === 'chain_id') {
                value = activeChainId;
            }
        }
        
        if (field.type === 'select') {
            const select = document.createElement('select');
            select.name = field.name;
            select.required = field.required;
            
            if (field.name === 'company_id') {
                state.companies.forEach(c => {
                    const opt = document.createElement('option');
                    opt.value = c.id;
                    opt.textContent = c.name;
                    select.appendChild(opt);
                });
            } else if (field.name === 'chain_id' && field.type === 'select') {
                state.chains.forEach(ch => {
                    const opt = document.createElement('option');
                    opt.value = ch[0];
                    const comp = state.companies.find(c => c.id === ch[1]) || { name: '' };
                    opt.textContent = `${ch[2]} (${comp.name})`;
                    select.appendChild(opt);
                });
                select.addEventListener('change', () => {
                    const selectedChainId = select.value;
                    const chain = state.chains.find(ch => ch[0] == selectedChainId);
                    const chainCompanyId = chain ? chain[1] : null;
                    const epSelect = fieldsContainer.querySelector('[name="endpoint_id"]');
                    if (epSelect) {
                        epSelect.innerHTML = '';
                        const endpoints = state.endpoints.filter(e => !chainCompanyId || e[1] == chainCompanyId);
                        endpoints.forEach(e => {
                            const opt = document.createElement('option');
                            opt.value = e[0];
                            opt.textContent = `[${e[5]}] ${e[2]} (${e[3]})`;
                            epSelect.appendChild(opt);
                        });
                    }
                });
            } else if (field.name === 'token_id') {
                const optNone = document.createElement('option');
                optNone.value = '';
                optNone.textContent = '-- None --';
                select.appendChild(optNone);
                state.tokens.forEach(t => {
                    const opt = document.createElement('option');
                    opt.value = t[0];
                    opt.textContent = t[2];
                    select.appendChild(opt);
                });
            } else if (field.name === 'endpoint_id') {
                let chainIdToUse = activeChainId;
                if (view === 'steps') {
                    const chainSelect = fieldsContainer.querySelector('[name="chain_id"]');
                    chainIdToUse = chainSelect ? chainSelect.value : (state.chains[0] ? state.chains[0][0] : null);
                }
                const chain = state.chains.find(ch => ch[0] == chainIdToUse);
                const chainCompanyId = chain ? chain[1] : null;
                const endpoints = state.endpoints.filter(e => !chainCompanyId || e[1] == chainCompanyId);
                endpoints.forEach(e => {
                    const opt = document.createElement('option');
                    opt.value = e[0];
                    opt.textContent = `[${e[5]}] ${e[2]} (${e[3]})`;
                    select.appendChild(opt);
                });
            } else {
                field.options.forEach(optVal => {
                    const opt = document.createElement('option');
                    opt.value = optVal;
                    opt.textContent = optVal.toUpperCase();
                    select.appendChild(opt);
                });
            }
            select.value = value;
            group.appendChild(select);
        } else if (field.type === 'textarea') {
            const textarea = document.createElement('textarea');
            textarea.name = field.name;
            textarea.required = field.required;
            textarea.rows = 3;
            textarea.value = typeof value === 'object' ? JSON.stringify(value) : value;
            group.appendChild(textarea);
        } else {
            const input = document.createElement('input');
            input.type = field.type;
            input.name = field.name;
            input.required = field.required;
            if (field.min !== undefined) input.min = field.min;
            input.value = value;
            if (field.readonly) {
                input.readOnly = true;
                input.style.backgroundColor = 'rgba(255,255,255,0.05)';
                input.style.cursor = 'not-allowed';
            }
            group.appendChild(input);
        }
        
        fieldsContainer.appendChild(group);
    });
    
    // Hardcode company scoping for scoped tenant forms
    if (state.user.company_id) {
        const compSelect = fieldsContainer.querySelector('[name="company_id"]');
        if (compSelect) {
            compSelect.value = state.user.company_id;
            compSelect.disabled = true; // prevent changing company
            // inject hidden input so form submission gets the correct value
            const hidden = document.createElement('input');
            hidden.type = 'hidden';
            hidden.name = 'company_id';
            hidden.value = state.user.company_id;
            fieldsContainer.appendChild(hidden);
        }
    }
    
    modal.classList.remove('hidden');
}

// Sequence Steps Modal management
const stepsModal = document.getElementById('steps-modal-container');
const stepsTableBody = document.getElementById('steps-table-body');
let currentFormView = null;

if (document.getElementById('steps-modal-close')) {
    document.getElementById('steps-modal-close').addEventListener('click', () => {
        stepsModal.classList.add('hidden');
    });
}
if (document.getElementById('steps-modal-btn-close')) {
    document.getElementById('steps-modal-btn-close').addEventListener('click', () => {
        stepsModal.classList.add('hidden');
    });
}
if (document.getElementById('btn-add-step')) {
    document.getElementById('btn-add-step').addEventListener('click', () => {
        openFormModal('probe_chain_steps');
    });
}

async function openStepsModal(chainId) {
    activeChainId = chainId;
    const chain = state.chains.find(ch => ch[0] == chainId);
    document.getElementById('steps-modal-subtitle').textContent = `Sequence: ${chain ? chain[2] : `ID ${chainId}`}`;
    stepsModal.classList.remove('hidden');
    loadStepsData(chainId);
}

async function loadStepsData(chainId) {
    stepsTableBody.innerHTML = '<tr><td colspan="6" style="text-align: center;">Loading steps...</td></tr>';
    try {
        const steps = await apiCall(`/probe_chains/${chainId}/steps`);
        activeSteps = steps;
        stepsTableBody.innerHTML = '';
        
        steps.sort((a, b) => a[3] - b[3]);
        
        steps.forEach(step => {
            const tr = document.createElement('tr');
            const ep = state.endpoints.find(e => e[0] == step[2]) || [null, null, `Endpoint ID: ${step[2]}`, "", "", "GET"];
            tr.innerHTML = `
                <td><strong># ${step[3]}</strong></td>
                <td>${ep[2]}</td>
                <td><code>[${ep[5]}]</code> <small style="color: var(--text-secondary);">${ep[3]}</small></td>
                <td><code>${step[4] || '-'}</code></td>
                <td><span style="color: var(--accent-blue); font-weight: 500;">${step[5] || '-'}</span></td>
                <td>
                    <button class="btn btn-secondary btn-sm step-edit-btn" data-id="${step[0]}">✏️ Edit</button>
                    <button class="btn btn-danger btn-sm step-delete-btn" data-id="${step[0]}">🗑️ Delete</button>
                </td>
            `;
            stepsTableBody.appendChild(tr);
        });
        
        if (steps.length === 0) {
            stepsTableBody.innerHTML = '<tr><td colspan="6"><div class="empty-state"><div class="empty-state-icon">🔗</div><h4>No steps defined for this sequence</h4><p>Click "+ Add Step" to create the first step of this workflow.</p></div></td></tr>';
        }
        
        stepsTableBody.querySelectorAll('.step-edit-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                openFormModal('probe_chain_steps', btn.getAttribute('data-id'));
            });
        });
        stepsTableBody.querySelectorAll('.step-delete-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                deleteItem('probe_chain_steps', btn.getAttribute('data-id'));
            });
        });
    } catch (err) {
        stepsTableBody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--status-red);">${err.message}</td></tr>`;
    }
}

function closeModal() {
    modal.classList.add('hidden');
}

modalForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const formData = new FormData(modalForm);
    const body = {};
    
    modalForm.querySelectorAll('select[disabled], input[type="hidden"]').forEach(el => {
        body[el.name] = el.value;
    });
    
    for (let [key, value] of formData.entries()) {
        body[key] = value;
    }
    
    if (body.enabled !== undefined) body.enabled = body.enabled === 'true';
    
    const view = currentFormView || state.currentView;
    const endpointMap = {
        'companies': 'companies',
        'tokens': 'tokens',
        'endpoints': 'endpoints',
        'chains': 'probe_chains',
        'probe_chain_steps': 'probe_chain_steps',
        'steps': 'probe_chain_steps',
        'audit': 'audit-logs'
    };
    const endpoint = endpointMap[view] || view;
    const url = currentEditId ? `/${endpoint}/${currentEditId}` : `/${endpoint}`;
    const method = currentEditId ? 'PUT' : 'POST';
    
    try {
        await apiCall(url, method, body);
        closeModal();
        if (view === 'probe_chain_steps') {
            loadStepsData(activeChainId);
        } else {
            loadAllData();
        }
    } catch (err) {
        alert(err.message);
    }
});

// Delete Item
async function deleteItem(view, id) {
    if (!confirm("Are you sure you want to delete this item?")) return;
    const endpointMap = {
        'companies': 'companies',
        'tokens': 'tokens',
        'endpoints': 'endpoints',
        'chains': 'probe_chains',
        'probe_chain_steps': 'probe_chain_steps',
        'steps': 'probe_chain_steps',
        'audit': 'audit-logs'
    };
    const endpoint = endpointMap[view] || view;
    try {
        await apiCall(`/${endpoint}/${id}`, 'DELETE');
        if (view === 'probe_chain_steps') {
            loadStepsData(activeChainId);
        } else {
            loadAllData();
        }
    } catch (err) {
        alert(err.message);
    }
}

// Trigger Weekly SLA report download
document.getElementById('trigger-report-btn').addEventListener('click', async () => {
    try {
        const headers = {};
        if (state.user && state.user.access_token) {
            headers['Authorization'] = `Bearer ${state.user.access_token}`;
        }
        const res = await fetch('/sla-report/download', { headers });
        if (!res.ok) throw new Error("Could not download report");
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `SLA_Report_${new Date().toISOString().split('T')[0]}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
    } catch (err) {
        alert("SLA Report generation failed: " + err.message);
    }
});

// Init
const cachedUser = localStorage.getItem('user');
if (cachedUser) {
    state.user = JSON.parse(cachedUser);
    showApp();
    loadAllData();
    // Poll updates every 10 seconds
    setInterval(loadAllData, 10000);
} else {
    document.getElementById('login-overlay').classList.remove('hidden');
}
switchView('dashboard');

// Setup Search Event Listeners
document.getElementById('dashboard-search').addEventListener('input', () => {
    renderDashboard();
});
document.getElementById('crud-search').addEventListener('input', () => {
    renderCRUDTable(state.currentView);
});

// Setup Chart View Toggles
function initChartToggles() {
    const btnNative = document.getElementById('btn-show-native');
    const btnGrafana = document.getElementById('btn-show-grafana');
    const viewNative = document.getElementById('charts-native-view');
    const viewGrafana = document.getElementById('charts-grafana-view');
    
    if (!btnNative || !btnGrafana) return;
    
    btnNative.addEventListener('click', () => {
        btnNative.className = 'btn btn-primary btn-sm';
        btnGrafana.className = 'btn btn-secondary btn-sm';
        viewNative.classList.remove('hidden');
        viewGrafana.classList.add('hidden');
    });
    
    btnGrafana.addEventListener('click', () => {
        btnNative.className = 'btn btn-secondary btn-sm';
        btnGrafana.className = 'btn btn-primary btn-sm';
        viewNative.classList.add('hidden');
        viewGrafana.classList.remove('hidden');
        
        const hostname = window.location.hostname;
        const iframe1 = document.getElementById('grafana-iframe-1');
        const iframe2 = document.getElementById('grafana-iframe-2');
        const dashboardUid = "adrlc4f"; 
        
        if (iframe1 && iframe1.src === "") {
            iframe1.src = `http://${hostname}:3001/d-solo/${dashboardUid}/phase-3-timescaledb-analytics-dashboard?orgId=1&panelId=2&refresh=5s`;
        }
        if (iframe2 && iframe2.src === "") {
            iframe2.src = `http://${hostname}:3001/d-solo/${dashboardUid}/phase-3-timescaledb-analytics-dashboard?orgId=1&panelId=4&refresh=5s`;
        }
    });
}
initChartToggles();
