// WealthLens browser code. Plain JavaScript, no libraries.
// One file serves every page: each part only runs if its form or button is on the page.


// ---------- helpers ----------

// Show a message in the box at the top of the page. kind is "danger" (red) or "success" (green).
function showMessage(text, kind) {
    const box = document.getElementById("message");
    box.textContent = text;  // textContent, not innerHTML, so text can never become HTML.
    box.className = "alert alert-" + kind;
}

// Hide the message box again.
function clearMessage() {
    document.getElementById("message").className = "alert d-none";
}

// Ask the server at url and return its JSON reply. options are passed on to fetch.
// If the server says no, throw an Error carrying the server's message.
async function requestJSON(url, options) {
    let response;
    try {
        response = await fetch(url, options);
    } catch (error) {
        throw new Error("Could not reach the server. Is it running?");
    }

    // 401 means "not logged in". On the login page it means a wrong password instead.
    if (response.status === 401 && window.location.pathname !== "/login") {
        window.location.href = "/login";
        throw new Error("Please log in first.");
    }

    let data;
    try {
        data = await response.json();
    } catch (error) {
        // A crash page is HTML, not JSON, so give a plain message instead.
        throw new Error("The server had a problem. Please try again.");
    }

    if (!response.ok) {
        throw new Error(data.error || "Something went wrong.");
    }
    return data;
}

// Send body to url as JSON in a POST and return the reply.
function postJSON(url, body) {
    return requestJSON(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },  // The server only accepts JSON.
        body: JSON.stringify(body),
    });
}

// Read url with a GET and return the reply.
function getJSON(url) {
    return requestJSON(url, { method: "GET" });
}

// Show a number as Indian rupees with lakh/crore commas, e.g. 1234567 -> "₹12,34,567".
const rupeeFormat = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
});
function rupees(value) {
    return rupeeFormat.format(value);
}

// Put text into the element with this id.
function setText(id, text) {
    document.getElementById(id).textContent = text;
}


// ---------- log in, register, log out ----------

// Log in with the username and password, then go to the dashboard.
async function handleLogin(event) {
    event.preventDefault();  // Stop the browser sending the form the old way.
    clearMessage();
    try {
        await postJSON("/api/login", {
            username: document.getElementById("login-username").value,
            password: document.getElementById("login-password").value,
        });
        window.location.href = "/";
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Switch between the Log in and Register tabs on the auth page.
function switchAuthTab(tabName) {
    const showRegister = tabName === "register";
    const loginTab = document.getElementById("tab-login-btn");
    const registerTab = document.getElementById("tab-register-btn");
    const loginPanel = document.getElementById("panel-login");
    const registerPanel = document.getElementById("panel-register");
    if (!loginTab || !registerTab || !loginPanel || !registerPanel) {
        return;
    }

    loginTab.classList.toggle("active", !showRegister);
    registerTab.classList.toggle("active", showRegister);
    loginTab.setAttribute("aria-selected", String(!showRegister));
    registerTab.setAttribute("aria-selected", String(showRegister));
    loginPanel.classList.toggle("d-none", showRegister);
    registerPanel.classList.toggle("d-none", !showRegister);
}

// Toggle password input visibility and swap the eye icon.
function handlePasswordToggle(event) {
    const button = event.currentTarget;
    const input = document.getElementById(button.dataset.togglePassword);
    if (!input) {
        return;
    }
    const isHidden = input.type === "password";
    input.type = isHidden ? "text" : "password";
    const eye = button.querySelector(".icon-eye");
    const eyeSlash = button.querySelector(".icon-eye-slash");
    if (eye && eyeSlash) {
        eye.classList.toggle("d-none", isHidden);
        eyeSlash.classList.toggle("d-none", !isHidden);
    }
    const label = isHidden ? "Hide password" : "Show password";
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
}

// Create a new account, then switch to Log in and fill its username.
async function handleRegister(event) {
    event.preventDefault();
    clearMessage();
    const username = document.getElementById("register-username").value;
    try {
        await postJSON("/api/register", {
            username: username,
            email: document.getElementById("register-email").value,
            password: document.getElementById("register-password").value,
        });
        event.target.reset();  // Empty the register form, so the password does not stay on screen.
        updatePasswordStrength("");
        switchAuthTab("login");
        document.getElementById("login-username").value = username;
        document.getElementById("login-password").focus();
        showMessage("Account created. Enter your password to log in.", "success");
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Log out, then go back to the login page.
async function handleLogout() {
    try {
        await postJSON("/api/logout", {});
        window.location.href = "/login";
    } catch (error) {
        showMessage(error.message, "danger");
    }
}


// ---------- the plan form ----------

// Every fund the user can pick, filled in by loadSchemes.
let schemes = [];

// Get the list of funds from the server, then show one empty fund row.
async function loadSchemes() {
    try {
        const reply = await getJSON("/api/schemes");
        schemes = reply.schemes;
        addFundRow();
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Add one fund row (a dropdown and a %) to the form. Both values are optional.
function addFundRow(schemeId, percentage) {
    const template = document.getElementById("fund-row-template");
    const row = template.content.firstElementChild.cloneNode(true);

    const select = row.querySelector(".fund-select");
    for (const scheme of schemes) {
        const option = document.createElement("option");
        option.value = scheme.id;
        option.textContent = scheme.name + " (" + scheme.category + ")";
        select.appendChild(option);
    }
    if (schemeId !== undefined) {
        select.value = schemeId;
    } else {
        // Default to the first fund not already picked in another row.
        const usedIds = new Set(
            Array.from(document.querySelectorAll(".fund-select")).map((el) => Number(el.value))
        );
        const unused = schemes.find((scheme) => !usedIds.has(scheme.id));
        if (unused) {
            select.value = unused.id;
        }
    }

    const pctInput = row.querySelector(".fund-pct");
    // The first row starts at 100%, so a one-fund plan works straight away.
    if (percentage !== undefined) {
        pctInput.value = percentage;
    } else if (document.querySelectorAll(".fund-row").length === 0) {
        pctInput.value = 100;
    }
    pctInput.addEventListener("input", updateTotal);

    row.querySelector(".remove-fund-btn").addEventListener("click", function () {
        row.remove();
        updateTotal();
    });

    document.getElementById("fund-rows").appendChild(row);
    updateTotal();
}

// Add up the % boxes and show the total, green at 100 and red otherwise.
function updateTotal() {
    let total = 0;
    for (const input of document.querySelectorAll(".fund-pct")) {
        total += Number(input.value);  // An empty box counts as 0.
    }
    total = Math.round(total * 100) / 100;  // 33.33 + 33.33 + 33.34 should show 100, not 99.99999.

    const totalBox = document.getElementById("allocation-total");
    totalBox.textContent = total;
    totalBox.className = total === 100 ? "text-success" : "text-danger";
}

// Read the form into the plan object the server expects. Percentages stay as 12.5, not 0.125.
function readPlan() {
    const allocations = [];
    for (const row of document.querySelectorAll(".fund-row")) {
        allocations.push({
            scheme_id: Number(row.querySelector(".fund-select").value),
            percentage: Number(row.querySelector(".fund-pct").value),
        });
    }
    return {
        name: document.getElementById("name").value,  // Only Save needs it; the others ignore it.
        monthly_sip: Number(document.getElementById("monthly_sip").value),
        step_up_pct: Number(document.getElementById("step_up_pct").value),
        horizon_years: Number(document.getElementById("horizon_years").value),
        target_goal: Number(document.getElementById("target_goal").value),
        inflation_pct: Number(document.getElementById("inflation_pct").value),
        allocations: allocations,
    };
}

// Put a plan back into the form: the opposite of readPlan. Used by Undo.
function fillForm(plan) {
    document.getElementById("name").value = plan.name;
    document.getElementById("monthly_sip").value = plan.monthly_sip;
    document.getElementById("step_up_pct").value = plan.step_up_pct;
    document.getElementById("horizon_years").value = plan.horizon_years;
    document.getElementById("target_goal").value = plan.target_goal;
    document.getElementById("inflation_pct").value = plan.inflation_pct;

    document.getElementById("fund-rows").replaceChildren();  // Remove the old fund rows first.
    for (const item of plan.allocations) {
        addFundRow(item.scheme_id, item.percentage);
    }
}


// ---------- quick SIP presets ----------

const SIP_PRESETS = {
    starter: {
        monthly_sip: 5000,
        step_up_pct: 5,
        horizon_years: 10,
        target_goal: 1500000,
        inflation_pct: 6,
    },
    balanced: {
        monthly_sip: 15000,
        step_up_pct: 10,
        horizon_years: 15,
        target_goal: 7500000,
        inflation_pct: 6,
    },
    aggressive: {
        monthly_sip: 25000,
        step_up_pct: 12,
        horizon_years: 20,
        target_goal: 20000000,
        inflation_pct: 6,
    },
};

// Apply a named quick SIP preset to the plan inputs and mark its pill active.
function applyPreset(presetKey) {
    const preset = SIP_PRESETS[presetKey];
    if (!preset) {
        return;
    }
    document.getElementById("monthly_sip").value = preset.monthly_sip;
    document.getElementById("step_up_pct").value = preset.step_up_pct;
    document.getElementById("horizon_years").value = preset.horizon_years;
    document.getElementById("target_goal").value = preset.target_goal;
    document.getElementById("inflation_pct").value = preset.inflation_pct;

    for (const btn of document.querySelectorAll("[data-preset]")) {
        btn.classList.toggle("active", btn.dataset.preset === presetKey);
    }
}

// Clear active preset highlight when the user manually tweaks a plan field.
function clearActivePreset() {
    for (const btn of document.querySelectorAll("[data-preset]")) {
        btn.classList.remove("active");
    }
}


// ---------- password strength meter ----------

// Evaluate a password into weak / fair / strong and update the 3-bar meter.
function updatePasswordStrength(password) {
    const meter = document.getElementById("password-strength");
    const label = document.getElementById("password-strength-label");
    if (!meter || !label) {
        return;
    }
    if (!password) {
        meter.classList.add("d-none");
        meter.classList.remove("is-weak", "is-fair", "is-strong");
        return;
    }

    let score = 0;
    if (password.length >= 8) score += 1;
    if (password.length >= 12) score += 1;
    if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1;
    if (/\d/.test(password)) score += 1;
    if (/[^A-Za-z0-9]/.test(password)) score += 1;

    meter.classList.remove("d-none", "is-weak", "is-fair", "is-strong");
    if (score >= 4 && password.length >= 8) {
        meter.classList.add("is-strong");
        label.textContent = "Strong";
    } else if (score >= 2 && password.length >= 8) {
        meter.classList.add("is-fair");
        label.textContent = "Fair";
    } else {
        meter.classList.add("is-weak");
        label.textContent = "Weak";
    }
}


// ---------- simulate and show results ----------

// Send the plan to the server, then show what came back.
async function handleSimulate(event) {
    event.preventDefault();
    clearMessage();
    // Grey out the button and show a spinner while the server works.
    const button = document.getElementById("simulate-btn") || event.target.querySelector("button[type=submit]");
    const spinner = document.getElementById("simulate-spinner");
    const label = document.getElementById("simulate-btn-label");
    button.disabled = true;
    if (spinner) spinner.classList.remove("d-none");
    if (label) {
        label.textContent = "Simulating...";
    } else {
        button.textContent = "Simulating...";
    }
    try {
        const reply = await postJSON("/api/simulate", readPlan());
        showResults(reply);
    } catch (error) {
        showMessage(error.message, "danger");
    } finally {
        button.disabled = false;
        if (spinner) spinner.classList.add("d-none");
        if (label) {
            label.textContent = "Simulate";
        } else {
            button.textContent = "Simulate";
        }
    }
}

// Describe when the goal is reached. goal_month is null when it is not reached at the expected return.
function goalText(goalMonth) {
    if (goalMonth === null) {
        return "Not reached";
    }
    const years = (goalMonth / 12).toFixed(1);
    return "Month " + goalMonth + " (" + years + " yrs)";
}

// Cache the last simulation reply so Plotly charts re-theme smoothly on dark/light toggle.
let lastChartReply = null;

// Render all 4 interactive Plotly charts matching the current theme.
function renderCharts(reply) {
    if (!reply || typeof Plotly === "undefined") {
        return;
    }
    const growthEl = document.getElementById("chart-growth");
    const inflationEl = document.getElementById("chart-inflation");
    const histEl = document.getElementById("chart-histogram");
    const allocEl = document.getElementById("chart-allocation");
    if (!growthEl || !inflationEl || !histEl || !allocEl) {
        return;
    }

    const isDark = document.documentElement.getAttribute("data-bs-theme") === "dark";
    const textColor = isDark ? "#cbd5e1" : "#475569";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(15, 23, 42, 0.08)";
    const lineBlue = isDark ? "#60a5fa" : "#2563eb";
    const lineEmerald = isDark ? "#34d399" : "#059669";
    const lineAmber = isDark ? "#fb923c" : "#ea580c";
    const bandFill = isDark ? "rgba(96, 165, 250, 0.18)" : "rgba(37, 99, 235, 0.14)";
    const hoverBg = isDark ? "#1e293b" : "#0f172a";

    const baseLayout = {
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: { color: textColor, size: 11, family: "system-ui, -apple-system, sans-serif" },
        margin: { t: 18, r: 16, b: 44, l: 54 },
        hoverlabel: { bgcolor: hoverBg, bordercolor: hoverBg, font: { color: "#f8fafc", size: 12 } },
        legend: { orientation: "h", y: 1.14, x: 0, bgcolor: "rgba(0,0,0,0)", font: { size: 11 } },
    };
    const plotConfig = {
        responsive: true,
        displaylogo: false,
        modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"],
    };

    const LAKH = 100000;
    const result = reply.result;
    const yearly = result.yearly;
    const years = yearly.map((row) => row.year);
    const invested = yearly.map((row) => row.invested / LAKH);
    const median = yearly.map((row) => row.nominal_median / LAKH);
    const real = yearly.map((row) => row.real_median / LAKH);
    const p10 = yearly.map((row) => row.p10 / LAKH);
    const p90 = yearly.map((row) => row.p90 / LAKH);

    // 1. Growth over time (p10-p90 shaded band + median + invested)
    Plotly.react(growthEl, [
        {
            x: years, y: p90, type: "scatter", mode: "lines",
            line: { width: 0 }, hoverinfo: "skip", showlegend: false, name: "p90",
        },
        {
            x: years, y: p10, type: "scatter", mode: "lines",
            fill: "tonexty", fillcolor: bandFill, line: { width: 0 },
            name: "p10–p90 range",
            hovertemplate: "Year %{x}<br>10th pct: ₹%{y:.2f}L<extra></extra>",
        },
        {
            x: years, y: median, type: "scatter", mode: "lines+markers",
            line: { color: lineBlue, width: 2.5 }, marker: { size: 5 },
            name: "Median",
            hovertemplate: "Year %{x}<br>Median: ₹%{y:.2f}L<extra></extra>",
        },
        {
            x: years, y: invested, type: "scatter", mode: "lines",
            line: { color: lineAmber, width: 2, dash: "dash" },
            name: "Invested",
            hovertemplate: "Year %{x}<br>Invested: ₹%{y:.2f}L<extra></extra>",
        },
    ], Object.assign({}, baseLayout, {
        hovermode: "x unified",
        xaxis: { title: "Year", gridcolor: gridColor, zeroline: false },
        yaxis: { title: "₹ Lakh", gridcolor: gridColor, zeroline: false },
    }), plotConfig);

    // 2. Inflation impact (nominal vs real)
    Plotly.react(inflationEl, [
        {
            x: years, y: median, type: "scatter", mode: "lines+markers",
            line: { color: lineBlue, width: 2.5 }, marker: { size: 5 },
            name: "Median corpus",
            hovertemplate: "Year %{x}<br>Nominal: ₹%{y:.2f}L<extra></extra>",
        },
        {
            x: years, y: real, type: "scatter", mode: "lines+markers",
            line: { color: lineEmerald, width: 2.5 }, marker: { size: 5 },
            name: "Today's money",
            hovertemplate: "Year %{x}<br>Real: ₹%{y:.2f}L<extra></extra>",
        },
    ], Object.assign({}, baseLayout, {
        hovermode: "x unified",
        xaxis: { title: "Year", gridcolor: gridColor, zeroline: false },
        yaxis: { title: "₹ Lakh", gridcolor: gridColor, zeroline: false },
    }), plotConfig);

    // 3. Final corpus histogram with p10, Median, p90 marker lines
    const chartData = reply.chart_data || {};
    const finalLakhs = (chartData.final_corpus || []).map((v) => v / LAKH);
    const markers = [
        { label: "p10", val: result.p10_corpus / LAKH, color: lineAmber },
        { label: "Median", val: result.nominal_median / LAKH, color: lineEmerald },
        { label: "p90", val: result.p90_corpus / LAKH, color: lineBlue },
    ];
    Plotly.react(histEl, [{
        x: finalLakhs, type: "histogram", nbinsx: 28,
        marker: { color: lineBlue, opacity: 0.8, line: { color: isDark ? "#0f172a" : "#ffffff", width: 0.8 } },
        hovertemplate: "Corpus: ₹%{x:.1f}L<br>Paths: %{y}<extra></extra>",
        name: "Simulated paths",
    }], Object.assign({}, baseLayout, {
        margin: { t: 28, r: 16, b: 44, l: 50 },
        xaxis: { title: "Final corpus (₹ Lakh)", gridcolor: gridColor, zeroline: false },
        yaxis: { title: "Paths", gridcolor: gridColor, zeroline: false },
        shapes: markers.map((m) => ({
            type: "line", x0: m.val, x1: m.val, y0: 0, y1: 1, yref: "paper",
            line: { color: m.color, width: 1.8, dash: "dash" },
        })),
        annotations: markers.map((m, idx) => ({
            x: m.val, y: 1.02 + (idx === 1 ? 0.06 : 0), yref: "paper",
            text: m.label + " ₹" + m.val.toFixed(1) + "L",
            showarrow: false, font: { size: 10, color: m.color },
        })),
    }), plotConfig);

    // 4. Fund allocation horizontal bar chart
    const allocs = (chartData.allocations || []).slice().reverse();
    Plotly.react(allocEl, [{
        y: allocs.map((a) => a.name),
        x: allocs.map((a) => a.percentage),
        type: "bar", orientation: "h",
        marker: {
            color: allocs.map((_, i) => i % 2 === 0 ? lineBlue : lineEmerald),
            borderRadius: 6,
        },
        text: allocs.map((a) => a.percentage.toFixed(1) + "%"),
        textposition: "outside",
        hovertemplate: "%{y}: %{x:.1f}%<extra></extra>",
    }], Object.assign({}, baseLayout, {
        margin: { t: 16, r: 44, b: 44, l: 120 },
        xaxis: { title: "Share of SIP (%)", range: [0, 118], gridcolor: gridColor, zeroline: false },
        yaxis: { automargin: true, tickfont: { size: 11 } },
        showlegend: false,
    }), plotConfig);
}

// Fill the result cards, chart and year-by-year table from the server's reply.
function showResults(reply) {
    const result = reply.result;
    const summary = reply.summary;

    setText("res-invested", rupees(result.total_invested));
    setText("res-median", rupees(result.nominal_median));
    setText("res-real", rupees(result.real_median));
    setText("res-range", rupees(result.p10_corpus) + " to " + rupees(result.p90_corpus));
    setText("res-success", result.success_rate.toFixed(1) + "%");
    setText("res-goal-month", goalText(result.goal_month));

    setText("res-mean", rupees(summary.mean));
    setText("res-std", rupees(summary.std_dev));
    setText("res-worst", rupees(summary.worst));
    setText("res-best", rupees(summary.best));

    lastChartReply = reply;

    // Rebuild the table from scratch, one row per year.
    const body = document.getElementById("yearly-body");
    body.replaceChildren();
    for (const year of result.yearly) {
        const tr = document.createElement("tr");
        const cells = [
            year.year,
            rupees(year.invested),
            rupees(year.nominal_median),
            rupees(year.real_median),
            rupees(year.p10),
            rupees(year.p90),
        ];
        cells.forEach(function (text, index) {
            const td = document.createElement("td");
            td.textContent = text;
            if (index > 0) {
                td.className = "text-end";  // Money lines up on the right.
            }
            tr.appendChild(td);
        });
        body.appendChild(tr);
    }

    document.getElementById("results-empty").classList.add("d-none");
    const resultsEl = document.getElementById("results");
    resultsEl.classList.remove("d-none", "results-reveal");
    void resultsEl.offsetWidth;  // Restart the CSS reveal animation on repeat runs.
    resultsEl.classList.add("results-reveal");

    // Render Plotly after #results is visible so responsive widths calculate accurately.
    renderCharts(reply);
}


// ---------- undo, save, export ----------

// Go back to the plan simulated before this one. The server keeps the undo stack.
async function handleUndo() {
    clearMessage();
    try {
        const reply = await postJSON("/api/undo", {});
        fillForm(reply.plan);
        showResults(reply);
        showMessage("Went back to your previous plan.", "success");
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Save the plan (with its first run) to the database, then refresh the saved list.
async function handleSave() {
    clearMessage();
    const plan = readPlan();
    try {
        await postJSON("/api/save", plan);
        showMessage('Saved "' + plan.name.trim() + '".', "success");
        loadPortfolios();
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Ask the server to write a .txt report. The server picks the file name and tells us.
async function handleExport() {
    clearMessage();
    try {
        const reply = await postJSON("/api/export", readPlan());
        showMessage("Report saved as " + reply.filename + ".", "success");
    } catch (error) {
        showMessage(error.message, "danger");
    }
}


// ---------- saved portfolios, compare, merge ----------

// Get the saved portfolios, sorted as the two dropdowns say, and show them in the table.
async function loadPortfolios() {
    const query = new URLSearchParams({
        sort: document.getElementById("sort-field").value,
        order: document.getElementById("sort-order").value,
    });
    try {
        const reply = await getJSON("/api/portfolios?" + query);
        showPortfolios(reply.portfolios);
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Rebuild the saved-portfolios table, one row (with a tick box) per portfolio.
function showPortfolios(portfolios) {
    const body = document.getElementById("portfolio-body");
    body.replaceChildren();
    for (const item of portfolios) {
        const tr = document.createElement("tr");

        const tickCell = document.createElement("td");
        const tick = document.createElement("input");
        tick.type = "checkbox";
        tick.className = "form-check-input pick-box";
        tick.value = item.portfolio_id;
        tick.setAttribute("aria-label", "Pick " + item.name);
        tickCell.appendChild(tick);
        tr.appendChild(tickCell);

        // A portfolio always has a run, but show "-" just in case one is missing.
        const median = item.nominal_median === null ? "-" : rupees(item.nominal_median);
        const success = item.success_rate === null ? "-" : item.success_rate.toFixed(1) + "%";
        const cells = [
            [item.name, ""],
            [rupees(item.monthly_sip), "text-end"],
            [item.horizon_years, "text-end"],
            [median, "text-end"],
            [success, "text-end"],
            [new Date(item.created_at).toLocaleDateString("en-IN"), ""],
        ];
        for (const [text, className] of cells) {
            const td = document.createElement("td");
            td.textContent = text;
            td.className = className;
            tr.appendChild(td);
        }
        body.appendChild(tr);
    }

    // Show the "nothing saved yet" note only when the list is empty.
    document.getElementById("portfolios-empty").classList.toggle("d-none", portfolios.length > 0);
}

// Return the ids of the ticked portfolios, or null (with a message) if it is not exactly two.
function pickedIds() {
    const ids = [];
    for (const tick of document.querySelectorAll(".pick-box:checked")) {
        ids.push(Number(tick.value));
    }
    if (ids.length !== 2) {
        showMessage("Please tick exactly two portfolios.", "danger");
        return null;
    }
    return ids;
}

// Run two saved portfolios again and show them side by side.
async function handleCompare() {
    clearMessage();
    const ids = pickedIds();
    if (ids === null) {
        return;
    }
    try {
        const reply = await postJSON("/api/compare", { ids: ids });
        showComparison(reply.portfolios);
    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// Fill the comparison table: one row per figure, one column per portfolio.
function showComparison(items) {
    setText("compare-name-0", items[0].portfolio.name);
    setText("compare-name-1", items[1].portfolio.name);

    // Each line is a label and a function that reads that figure from one portfolio.
    const lines = [
        ["Monthly SIP", (item) => rupees(item.portfolio.monthly_sip)],
        ["Step-up", (item) => item.portfolio.step_up_pct + "%"],
        ["Horizon", (item) => item.portfolio.horizon_years + " years"],
        ["Target goal", (item) => rupees(item.portfolio.target_goal)],
        ["Inflation", (item) => item.portfolio.inflation_pct + "%"],
        ["Funds", (item) => item.portfolio.allocations
            .map((row) => row.name + " " + row.percentage + "%").join(", ")],
        ["Total invested", (item) => rupees(item.result.total_invested)],
        ["Median corpus", (item) => rupees(item.result.nominal_median)],
        ["In today's money", (item) => rupees(item.result.real_median)],
        ["10th percentile", (item) => rupees(item.result.p10_corpus)],
        ["90th percentile", (item) => rupees(item.result.p90_corpus)],
        ["Chance of goal", (item) => item.result.success_rate.toFixed(1) + "%"],
        ["Goal reached", (item) => goalText(item.result.goal_month)],
        ["Std dev", (item) => rupees(item.summary.std_dev)],
        ["Worst", (item) => rupees(item.summary.worst)],
        ["Best", (item) => rupees(item.summary.best)],
    ];

    const body = document.getElementById("compare-body");
    body.replaceChildren();
    for (const [label, read] of lines) {
        const tr = document.createElement("tr");
        const th = document.createElement("th");
        th.textContent = label;
        tr.appendChild(th);
        for (const item of items) {
            const td = document.createElement("td");
            td.className = "text-end";
            td.textContent = read(item);
            tr.appendChild(td);
        }
        body.appendChild(tr);
    }

    const area = document.getElementById("compare-area");
    area.classList.remove("d-none");
    area.scrollIntoView({ behavior: "smooth" });
}

// Add two saved portfolios together and show the combined plan in the main results area.
async function handleMerge() {
    clearMessage();
    const ids = pickedIds();
    if (ids === null) {
        return;
    }
    try {
        const reply = await postJSON("/api/merge", { ids: ids });
        showResults(reply);
        const funds = reply.allocations.map((row) => row.name + " " + row.percentage + "%").join(", ");
        showMessage("Merged plan: " + rupees(reply.monthly_sip) + " a month into " + funds + ".", "success");
        window.scrollTo({ top: 0, behavior: "smooth" });  // The results and message are at the top.
    } catch (error) {
        showMessage(error.message, "danger");
    }
}


// ---------- theme toggle (light / dark) ----------

const THEME_STORAGE_KEY = "wealthlens-theme";

// Apply the given theme ("light" or "dark") and update the toggle button icon.
function applyTheme(theme) {
    const chosen = theme === "dark" ? "dark" : "light";
    const isDark = chosen === "dark";
    document.documentElement.setAttribute("data-bs-theme", chosen);
    const moonIcon = document.getElementById("theme-icon-moon");
    const sunIcon = document.getElementById("theme-icon-sun");
    if (moonIcon && sunIcon) {
        moonIcon.classList.toggle("d-none", isDark);
        sunIcon.classList.toggle("d-none", !isDark);
    }
    const toggleBtn = document.getElementById("theme-toggle-btn");
    if (toggleBtn) {
        const label = isDark ? "Switch to light mode" : "Switch to dark mode";
        toggleBtn.setAttribute("aria-label", label);
        toggleBtn.setAttribute("title", label);
    }
    if (lastChartReply) {
        renderCharts(lastChartReply);
    }
}

// Switch between light and dark themes and remember the choice in localStorage.
function handleThemeToggle() {
    const current = document.documentElement.getAttribute("data-bs-theme");
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
        localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch (error) {
        // Ignore storage errors in strict private browsing modes.
    }
}

// Restore saved theme immediately when app.js runs.
(function initTheme() {
    let saved = "light";
    try {
        saved = localStorage.getItem(THEME_STORAGE_KEY) || "light";
    } catch (error) {
        saved = "light";
    }
    applyTheme(saved);
})();


// ---------- start ----------

// Connect each form or button on this page to its handler.
// app.js is loaded with "defer", so the page is fully built by the time this runs.
const themeToggleBtn = document.getElementById("theme-toggle-btn");
if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", handleThemeToggle);
}

for (const tabTrigger of document.querySelectorAll("[data-auth-tab]")) {
    tabTrigger.addEventListener("click", function () {
        clearMessage();
        switchAuthTab(tabTrigger.dataset.authTab);
    });
}

for (const toggleButton of document.querySelectorAll("[data-toggle-password]")) {
    toggleButton.addEventListener("click", handlePasswordToggle);
}

const loginForm = document.getElementById("login-form");
if (loginForm) {
    loginForm.addEventListener("submit", handleLogin);
}

const registerPasswordInput = document.getElementById("register-password");
if (registerPasswordInput) {
    registerPasswordInput.addEventListener("input", function () {
        updatePasswordStrength(registerPasswordInput.value);
    });
}

const registerForm = document.getElementById("register-form");
if (registerForm) {
    registerForm.addEventListener("submit", handleRegister);
}

const logoutButton = document.getElementById("logout-btn");
if (logoutButton) {
    logoutButton.addEventListener("click", handleLogout);
}

const planForm = document.getElementById("plan-form");
if (planForm) {
    planForm.addEventListener("submit", handleSimulate);
    for (const presetBtn of document.querySelectorAll("[data-preset]")) {
        presetBtn.addEventListener("click", function () {
            applyPreset(presetBtn.dataset.preset);
        });
    }
    for (const fieldId of ["monthly_sip", "step_up_pct", "horizon_years", "target_goal", "inflation_pct"]) {
        const field = document.getElementById(fieldId);
        if (field) {
            field.addEventListener("input", clearActivePreset);
        }
    }
    // No arguments: the new row starts empty (or at 100% if it is the first).
    document.getElementById("add-fund-btn").addEventListener("click", function () {
        addFundRow();
    });
    document.getElementById("undo-btn").addEventListener("click", handleUndo);
    document.getElementById("save-btn").addEventListener("click", handleSave);
    document.getElementById("export-btn").addEventListener("click", handleExport);
    document.getElementById("compare-btn").addEventListener("click", handleCompare);
    document.getElementById("merge-btn").addEventListener("click", handleMerge);
    // Changing either dropdown asks the server for the list again, sorted the new way.
    document.getElementById("sort-field").addEventListener("change", loadPortfolios);
    document.getElementById("sort-order").addEventListener("change", loadPortfolios);
    loadSchemes();
    loadPortfolios();
}
