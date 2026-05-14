/*
 *  Веб-трекер расходов — клиентский скрипт.
 *
 *  Отвечает за:
 *    • отправку форм на backend через fetch;
 *    • обновление KPI и таблицы последних расходов;
 *    • построение графиков на Chart.js (категории, месяцы, бюджет vs факт);
 *    • обработку импорта .xlsx.
 */

// --- Хелперы -------------------------------------------------------

const fmt = (n) => (n ?? 0).toLocaleString("ru-RU", {
    maximumFractionDigits: 0,
}) + " ₽";

function setStatus(id, text, type = "ok") {
    const el = document.getElementById(id);
    el.textContent = text;
    el.className = "status " + type;
}

async function api(path, options = {}) {
    const res = await fetch(path, options);
    if (!res.ok) {
        const err = await res.text();
        throw new Error(err || res.statusText);
    }
    return res.json();
}

// --- Графики (ссылки нужны, чтобы пересоздавать при обновлении) ---

let chartCategories = null;
let chartMonths = null;

// Палитра для pie-диаграммы
const CHART_COLORS = [
    "#3457d5", "#16a34a", "#f59e0b", "#dc2626",
    "#0ea5e9", "#8b5cf6", "#ec4899", "#14b8a6",
    "#eab308", "#64748b",
];

// --- Обновления всей аналитики ------------------------------------

async function refreshKpi() {
    const total = await api("/analytics/total_expenses");
    const avg   = await api("/analytics/average_expense");
    document.getElementById("kpi-total").textContent = fmt(total.total_expenses);
    document.getElementById("kpi-avg").textContent   = fmt(avg.average_expense);
}

async function refreshCategories() {
    const data = await api("/analytics/total_by_category");
    const labels = data.map(r => r.category);
    const values = data.map(r => r.total_amount);

    const ctx = document.getElementById("chart-categories");
    if (chartCategories) chartCategories.destroy();
    chartCategories = new Chart(ctx, {
        type: "doughnut",
        data: {
            labels,
            datasets: [{
                data: values,
                backgroundColor: labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]),
                borderWidth: 1,
            }],
        },
        options: {
            plugins: {
                legend: { position: "bottom" },
                tooltip: {
                    callbacks: {
                        label: (c) => `${c.label}: ${fmt(c.parsed)}`,
                    },
                },
            },
        },
    });
}

async function refreshMonths() {
    const data = await api("/analytics/total_by_month");
    const labels = data.map(r => r.month);
    const values = data.map(r => r.total_amount);

    const ctx = document.getElementById("chart-months");
    if (chartMonths) chartMonths.destroy();
    chartMonths = new Chart(ctx, {
        type: "line",
        data: {
            labels,
            datasets: [{
                label: "Сумма расходов, ₽",
                data: values,
                borderColor: "#3457d5",
                backgroundColor: "rgba(52, 87, 213, 0.15)",
                tension: 0.25,
                fill: true,
                pointRadius: 3,
            }],
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                y: { ticks: { callback: (v) => fmt(v) } },
            },
        },
    });
}

async function refreshTop() {
    const data = await api("/analytics/top_expenses?limit=5");
    const list = document.getElementById("top-list");
    list.innerHTML = "";
    data.forEach(r => {
        const li = document.createElement("li");
        const d  = new Date(r.date).toLocaleDateString("ru-RU");
        li.innerHTML = `<span class="amount">${fmt(r.amount)}</span> — ` +
                       `${r.category}${r.description ? ` (${r.description})` : ""} ` +
                       `<span class="muted">· ${d}</span>`;
        list.appendChild(li);
    });
}

async function refreshBudgets() {
    const data = await api("/analytics/budget_status");
    const wrap = document.getElementById("budget-table-wrap");
    document.getElementById("budget-period").textContent =
        data.period ? `· ${data.period}` : "";

    if (!data.rows || data.rows.length === 0) {
        wrap.innerHTML = `<p class="hint">Нет данных. Добавьте расходы и/или бюджеты.</p>`;
        return;
    }

    let html = `<table class="budget-table"><thead>
        <tr><th>Категория</th><th>Факт</th><th>Лимит</th><th>Статус</th></tr>
    </thead><tbody>`;
    data.rows.forEach(r => {
        const ratio = r.limit_amount ? Math.min(100, (r.spent / r.limit_amount) * 100) : 0;
        const barColor = r.status === "exceeded" ? "#dc2626"
                       : r.status === "warning"  ? "#f59e0b"
                       : "#16a34a";
        html += `<tr>
            <td>${r.category}
                <div class="bar"><span style="width:${ratio}%; background:${barColor};"></span></div>
            </td>
            <td>${fmt(r.spent)}</td>
            <td>${r.limit_amount ? fmt(r.limit_amount) : "—"}</td>
            <td><span class="badge ${r.status}">${statusLabel(r.status)}</span></td>
        </tr>`;
    });
    html += "</tbody></table>";
    wrap.innerHTML = html;
}

function statusLabel(s) {
    switch (s) {
        case "ok":        return "в норме";
        case "warning":   return "близко к лимиту";
        case "exceeded":  return "превышение!";
        case "no_budget": return "без лимита";
        default:          return s;
    }
}

async function refreshList() {
    const data = await api("/expenses/?limit=20");
    const tbody = document.getElementById("expenses-tbody");
    tbody.innerHTML = "";
    data.forEach(r => {
        const tr = document.createElement("tr");
        const d  = new Date(r.date).toLocaleDateString("ru-RU");
        tr.innerHTML = `
            <td>${d}</td>
            <td>${r.category}</td>
            <td>${fmt(r.amount)}</td>
            <td>${r.description ?? ""}</td>
            <td><button class="danger" data-id="${r.id}">✕</button></td>
        `;
        tbody.appendChild(tr);
    });
    // Кнопки удаления
    tbody.querySelectorAll("button.danger").forEach(btn => {
        btn.addEventListener("click", async () => {
            const id = btn.getAttribute("data-id");
            await fetch(`/expenses/${id}`, { method: "DELETE" });
            await refreshAll();
        });
    });
}

async function refreshAll() {
    try {
        await Promise.all([
            refreshKpi(),
            refreshCategories(),
            refreshMonths(),
            refreshTop(),
            refreshBudgets(),
            refreshList(),
        ]);
    } catch (e) {
        console.error(e);
    }
}

// --- Обработчики форм ---------------------------------------------

document.getElementById("expense-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const body = {
        amount: parseFloat(document.getElementById("amount").value),
        category: document.getElementById("category").value.trim(),
        description: document.getElementById("description").value.trim() || null,
    };
    const d = document.getElementById("date").value;
    if (d) body.date = new Date(d).toISOString();

    try {
        await api("/expenses", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        setStatus("expense-status", "Расход добавлен", "ok");
        ev.target.reset();
        await refreshAll();
    } catch (e) {
        setStatus("expense-status", "Ошибка: " + e.message, "error");
    }
});

document.getElementById("import-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const file = document.getElementById("excel-file").files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
        const res = await api("/expenses/import_excel", { method: "POST", body: fd });
        const type = res.skipped > 0 ? "warning" : "ok";
        setStatus("import-status",
            `Добавлено: ${res.inserted}. Пропущено: ${res.skipped}.` +
            (res.errors.length ? " Первые ошибки: " + res.errors.slice(0, 3).join("; ") : ""),
            type);
        await refreshAll();
    } catch (e) {
        setStatus("import-status", "Ошибка: " + e.message, "error");
    }
});

document.getElementById("budget-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const body = {
        category: document.getElementById("b-category").value.trim(),
        period:   document.getElementById("b-period").value,
        limit_amount: parseFloat(document.getElementById("b-limit").value),
    };
    try {
        await api("/budgets", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        setStatus("budget-status", "Бюджет сохранён", "ok");
        ev.target.reset();
        await refreshAll();
    } catch (e) {
        setStatus("budget-status", "Ошибка: " + e.message, "error");
    }
});

// Очистить все расходы (кнопка в карточке «Последние расходы»)
document.getElementById("clear-all-btn").addEventListener("click", async () => {
    // Двойное подтверждение: случайно это сделать практически невозможно.
    if (!confirm("Удалить ВСЕ расходы без возможности восстановления?")) return;
    if (!confirm("Точно? Это действие необратимо.")) return;
    try {
        const res = await api("/expenses", { method: "DELETE" });
        alert(`Удалено записей: ${res.deleted}`);
        await refreshAll();
    } catch (e) {
        alert("Ошибка: " + e.message);
    }
});

// --- Автозагрузка при открытии страницы ---------------------------
document.addEventListener("DOMContentLoaded", refreshAll);
