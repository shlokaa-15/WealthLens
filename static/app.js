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

// Send body to url as JSON and return the server's JSON reply.
// If the server says no, throw an Error carrying the server's message.
async function postJSON(url, body) {
    let response;
    try {
        response = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },  // The server only accepts JSON.
            body: JSON.stringify(body),
        });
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
