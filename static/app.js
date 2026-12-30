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

// Create a new account, then fill its username into the log-in box.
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


// ---------- simulate and show results ----------

// Send the plan to the server, then show what came back.
async function handleSimulate(event) {
    event.preventDefault();
    clearMessage();
    // Grey out the button while the server works, so it is not pressed twice.
    const button = event.target.querySelector("button[type=submit]");
    button.disabled = true;
    button.textContent = "Simulating...";
    try {
        const reply = await postJSON("/api/simulate", readPlan());
        showResults(reply);
    } catch (error) {
        showMessage(error.message, "danger");
    } finally {
        button.disabled = false;
        button.textContent = "Simulate";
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

    document.getElementById("chart").src = "data:image/png;base64," + reply.chart;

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
    document.getElementById("results").classList.remove("d-none");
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


// ---------- start ----------

// Connect each form or button on this page to its handler.
// app.js is loaded with "defer", so the page is fully built by the time this runs.
const loginForm = document.getElementById("login-form");
if (loginForm) {
    loginForm.addEventListener("submit", handleLogin);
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
