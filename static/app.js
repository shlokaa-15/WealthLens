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
        monthly_sip: Number(document.getElementById("monthly_sip").value),
        step_up_pct: Number(document.getElementById("step_up_pct").value),
        horizon_years: Number(document.getElementById("horizon_years").value),
        target_goal: Number(document.getElementById("target_goal").value),
        inflation_pct: Number(document.getElementById("inflation_pct").value),
        allocations: allocations,
    };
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

// Fill the result cards, chart and year-by-year table from the server's reply.
function showResults(reply) {
    const result = reply.result;
    const summary = reply.summary;

    setText("res-invested", rupees(result.total_invested));
    setText("res-median", rupees(result.nominal_median));
    setText("res-real", rupees(result.real_median));
    setText("res-range", rupees(result.p10_corpus) + " to " + rupees(result.p90_corpus));
    setText("res-success", result.success_rate.toFixed(1) + "%");
    // goal_month is null when the goal is not reached at the expected return.
    if (result.goal_month === null) {
        setText("res-goal-month", "Not reached");
    } else {
        const years = (result.goal_month / 12).toFixed(1);
        setText("res-goal-month", "Month " + result.goal_month + " (" + years + " yrs)");
    }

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
    loadSchemes();
}
