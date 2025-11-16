// Telegram Web App initialization
const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();

// Apply Telegram theme
document.documentElement.style.setProperty('--tg-theme-bg-color', tg.themeParams.bg_color || '#ffffff');
document.documentElement.style.setProperty('--tg-theme-text-color', tg.themeParams.text_color || '#000000');
document.documentElement.style.setProperty('--tg-theme-hint-color', tg.themeParams.hint_color || '#999999');
document.documentElement.style.setProperty('--tg-theme-button-color', tg.themeParams.button_color || '#2481cc');
document.documentElement.style.setProperty('--tg-theme-button-text-color', tg.themeParams.button_text_color || '#ffffff');
document.documentElement.style.setProperty('--tg-theme-secondary-bg-color', tg.themeParams.secondary_bg_color || '#f4f4f5');

// App State
const state = {
    currentPage: 'overview',
    data: {},
    selectedPeriod: 'month'
};

// API Base URL
const API_BASE = '/api/webapp';

// Utility: API call
async function apiCall(endpoint, method = 'GET', data = null) {
    const options = {
        method,
        headers: {
            'Content-Type': 'application/json'
        }
    };

    if (data && method !== 'GET') {
        options.body = JSON.stringify(data);
    }

    const url = endpoint.startsWith('http') ? endpoint : `${API_BASE}${endpoint}`;
    const response = await fetch(url, options);

    if (!response.ok) {
        throw new Error(`API error: ${response.statusText}`);
    }

    return response.json();
}

// Format currency
function formatCurrency(amount) {
    return `AED ${parseFloat(amount).toFixed(2)}`;
}

// Format date
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

// Page: Overview
async function renderOverview() {
    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading">Loading...</div>';

    try {
        const data = await apiCall('/init');
        const spending = await apiCall('/spending?period=month');

        let html = `
            <div class="card">
                <div class="card-title">Total Balance</div>
                <div class="card-value">${formatCurrency(data.total_balance)}</div>
            </div>

            <div class="card">
                <div class="card-title">This Month Spending</div>
                <div class="card-value">${formatCurrency(data.month_spending)}</div>
            </div>
        `;

        if (spending.category_breakdown && spending.category_breakdown.length > 0) {
            html += `
                <div class="card">
                    <div class="card-title">Top Categories</div>
                    <div class="category-list">
            `;

            spending.category_breakdown.slice(0, 5).forEach(cat => {
                html += `
                    <div class="category-item">
                        <span class="category-name">${cat.category}</span>
                        <span class="category-amount">${formatCurrency(cat.amount)}</span>
                    </div>
                `;
            });

            html += `</div></div>`;
        }

        if (data.budgets_count > 0) {
            html += `
                <div class="card">
                    <div class="card-title">Active Budgets</div>
                    <div class="card-value">${data.budgets_count}</div>
                    <div class="card-subtitle">budgets tracking this month</div>
                </div>
            `;
        }

        content.innerHTML = html;
    } catch (error) {
        content.innerHTML = `<div class="loading">Error loading data: ${error.message}</div>`;
    }
}

// Page: Spending
async function renderSpending() {
    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading">Loading...</div>';

    try {
        const data = await apiCall(`/spending?period=${state.selectedPeriod}`);

        let html = `
            <div class="period-selector">
                <button class="period-btn ${state.selectedPeriod === 'week' ? 'active' : ''}" onclick="changePeriod('week')">Week</button>
                <button class="period-btn ${state.selectedPeriod === 'month' ? 'active' : ''}" onclick="changePeriod('month')">Month</button>
                <button class="period-btn ${state.selectedPeriod === 'year' ? 'active' : ''}" onclick="changePeriod('year')">Year</button>
            </div>
        `;

        // Category Breakdown
        if (data.category_breakdown && data.category_breakdown.length > 0) {
            html += `
                <div class="card">
                    <div class="card-title">By Category</div>
                    <div class="category-list">
            `;

            let total = 0;
            data.category_breakdown.forEach(cat => {
                total += cat.amount;
            });

            data.category_breakdown.forEach(cat => {
                const percentage = total > 0 ? (cat.amount / total * 100).toFixed(0) : 0;
                html += `
                    <div class="category-item">
                        <div>
                            <div class="category-name">${cat.category}</div>
                            <div style="font-size: 12px; color: var(--tg-theme-hint-color);">${percentage}%</div>
                        </div>
                        <span class="category-amount">${formatCurrency(cat.amount)}</span>
                    </div>
                `;
            });

            html += `</div></div>`;
        }

        // Top Merchants
        if (data.top_merchants && data.top_merchants.length > 0) {
            html += `
                <div class="card">
                    <div class="card-title">Top Merchants</div>
                    <div class="transaction-list">
            `;

            data.top_merchants.forEach(merchant => {
                html += `
                    <div class="transaction-item">
                        <span class="transaction-icon">🏪</span>
                        <div class="transaction-info">
                            <div class="transaction-merchant">${merchant.name}</div>
                            <div class="transaction-date">${merchant.count} transactions</div>
                        </div>
                        <div class="transaction-amount debit">${formatCurrency(merchant.amount)}</div>
                    </div>
                `;
            });

            html += `</div></div>`;
        }

        content.innerHTML = html;
    } catch (error) {
        content.innerHTML = `<div class="loading">Error loading data: ${error.message}</div>`;
    }
}

// Page: Budgets
async function renderBudgets() {
    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading">Loading...</div>';

    try {
        const data = await apiCall('/budgets');

        let html = `
            <button class="btn" onclick="showAddBudgetModal()">+ Add Budget</button>
        `;

        if (data.budgets && data.budgets.length > 0) {
            data.budgets.forEach(budget => {
                const percentage = budget.percentage;
                const isWarning = percentage >= 80 && percentage < 100;
                const isDanger = percentage >= 100;

                html += `
                    <div class="budget-item">
                        <div class="budget-header">
                            <div class="budget-name">${budget.category}</div>
                            <div class="budget-amount">${formatCurrency(budget.spent)} / ${formatCurrency(budget.budget)}</div>
                        </div>
                        <div class="progress-bar">
                            <div class="progress-fill ${isDanger ? 'danger' : isWarning ? 'warning' : ''}"
                                 style="width: ${Math.min(percentage, 100)}%"></div>
                        </div>
                        <div class="budget-percentage">${percentage.toFixed(0)}% used</div>
                    </div>
                `;
            });
        } else {
            html += `
                <div class="card" style="text-align: center; padding: 40px;">
                    <div style="font-size: 48px; margin-bottom: 16px;">🎯</div>
                    <div style="font-size: 16px; color: var(--tg-theme-hint-color);">No budgets yet</div>
                    <div style="font-size: 14px; color: var(--tg-theme-hint-color); margin-top: 8px;">
                        Create your first budget to start tracking
                    </div>
                </div>
            `;
        }

        content.innerHTML = html;
    } catch (error) {
        content.innerHTML = `<div class="loading">Error loading budgets: ${error.message}</div>`;
    }
}

// Page: Receipts
async function renderReceipts() {
    const content = document.getElementById('content');
    content.innerHTML = '<div class="loading">Loading...</div>';

    try {
        const data = await apiCall('/receipts?limit=20');

        let html = '';

        if (data.receipts && data.receipts.length > 0) {
            html += `<div class="transaction-list">`;

            data.receipts.forEach(receipt => {
                const statusEmoji = receipt.match_status === 'matched' ? '✅' :
                                  receipt.match_status === 'cash_payment' ? '💵' : '⏳';

                html += `
                    <div class="transaction-item">
                        <span class="transaction-icon">🧾</span>
                        <div class="transaction-info">
                            <div class="transaction-merchant">${receipt.merchant} ${statusEmoji}</div>
                            <div class="transaction-date">${formatDate(receipt.date)} · ${receipt.item_count} items</div>
                        </div>
                        <div class="transaction-amount">${formatCurrency(receipt.total)}</div>
                    </div>
                `;
            });

            html += `</div>`;
        } else {
            html += `
                <div class="card" style="text-align: center; padding: 40px;">
                    <div style="font-size: 48px; margin-bottom: 16px;">🧾</div>
                    <div style="font-size: 16px; color: var(--tg-theme-hint-color);">No receipts yet</div>
                    <div style="font-size: 14px; color: var(--tg-theme-hint-color); margin-top: 8px;">
                        Upload receipt photos in the Telegram group
                    </div>
                </div>
            `;
        }

        content.innerHTML = html;
    } catch (error) {
        content.innerHTML = `<div class="loading">Error loading receipts: ${error.message}</div>`;
    }
}

// Add Budget Modal
function showAddBudgetModal() {
    const modal = document.createElement('div');
    modal.className = 'modal active';
    modal.innerHTML = `
        <div class="modal-content">
            <div class="modal-title">Add Budget</div>
            <div class="form-group">
                <label class="form-label">Category</label>
                <select class="form-select" id="budget-category">
                    <option value="Dairy">Dairy</option>
                    <option value="Vegetables">Vegetables</option>
                    <option value="Fruits">Fruits</option>
                    <option value="Bakery">Bakery</option>
                    <option value="Grocery">Grocery</option>
                    <option value="Meat">Meat</option>
                    <option value="Beverages">Beverages</option>
                    <option value="Snacks">Snacks</option>
                    <option value="Personal Care">Personal Care</option>
                    <option value="Household">Household</option>
                    <option value="Other">Other</option>
                </select>
            </div>
            <div class="form-group">
                <label class="form-label">Monthly Budget (AED)</label>
                <input type="number" class="form-input" id="budget-amount" placeholder="500.00" step="0.01">
            </div>
            <div class="modal-buttons">
                <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
                <button class="btn" onclick="saveBudget()">Save</button>
            </div>
        </div>
    `;
    document.body.appendChild(modal);
}

function closeModal() {
    const modal = document.querySelector('.modal');
    if (modal) modal.remove();
}

async function saveBudget() {
    const category = document.getElementById('budget-category').value;
    const amount = parseFloat(document.getElementById('budget-amount').value);

    if (!amount || amount <= 0) {
        alert('Please enter a valid amount');
        return;
    }

    try {
        await apiCall('/budgets', 'POST', { category, amount });
        closeModal();
        renderBudgets();
    } catch (error) {
        alert('Error saving budget: ' + error.message);
    }
}

// Change period
function changePeriod(period) {
    state.selectedPeriod = period;
    renderSpending();
}

// Navigation
function navigateToPage(page) {
    state.currentPage = page;

    // Update page title
    const titles = {
        'overview': 'Overview',
        'spending': 'Spending',
        'budgets': 'Budgets',
        'receipts': 'Receipts'
    };
    document.getElementById('page-title').textContent = titles[page];

    // Update nav buttons
    document.querySelectorAll('.nav-item').forEach(btn => {
        if (btn.dataset.page === page) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });

    // Render page
    switch (page) {
        case 'overview':
            renderOverview();
            break;
        case 'spending':
            renderSpending();
            break;
        case 'budgets':
            renderBudgets();
            break;
        case 'receipts':
            renderReceipts();
            break;
    }
}

// Event Listeners
document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', () => {
        navigateToPage(btn.dataset.page);
    });
});

// Initial load
renderOverview();
