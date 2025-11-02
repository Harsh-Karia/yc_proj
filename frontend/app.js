document.addEventListener("DOMContentLoaded", () => {
    // --- CONFIG ---
    // Automatically detect if we're running locally or on Vercel
    const isLocal = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    const API_BASE_URL = isLocal ? "http://localhost:8000/api" : "/api";

    console.log(`Running in ${isLocal ? 'LOCAL' : 'PRODUCTION'} mode`);
    console.log(`API URL: ${API_BASE_URL}`);

    // OPTIONAL: Get your Canvas/GCal ICS link and paste it here
    // Leave as empty string if you don't want to sync Canvas
    const DEMO_CALENDAR_ICS_URL = "";

    // --- STATE ---
    let state = { tasks: [] };
    let isFetching = false;
    let hasSynced = false;

    // --- ELEMENTS ---
    const textInput = document.getElementById("text-input");
    const sendButton = document.getElementById("send-button");
    const clarifyList = document.getElementById("clarifyList");
    const todayList = document.getElementById("todayList");
    const tomorrowList = document.getElementById("tomorrowList");
    const inboxList = document.getElementById("inboxList");
    const syncAllButton = document.getElementById("syncAllButton");
    const clarifySection = document.getElementById("clarifySection");

    // --- Initial UI State (Disabled until synced) ---
    textInput.disabled = true;
    sendButton.disabled = true;

    // --- SEND LOGIC ---
    function handleSend() {
        if (!hasSynced) {
            alert("Please tap 'Sync All' first!");
            return;
        }
        const text = textInput.value.trim();
        if (text) {
            // Check if this is an email command
            if (text.toLowerCase().includes("email") && (text.toLowerCase().includes(" to ") || text.toLowerCase().includes(" about "))) {
                textInput.value = "";
                textInput.placeholder = "Drafting email...";
                textInput.disabled = true;
                sendButton.disabled = true;
                handleEmailCommand(text);
            } else {
                textInput.value = "";
                textInput.placeholder = "Processing...";
                textInput.disabled = true;
                sendButton.disabled = true;
                sendToAgent(text);
            }
        }
    }
    sendButton.addEventListener("click", handleSend);
    textInput.addEventListener("keypress", (e) => {
        if (e.key === "Enter") handleSend();
    });

    // --- API CALLS ---
    async function sendToAgent(text) {
        console.log("Sending to agent:", text);
        const AGENT_ENDPOINT = `${API_BASE_URL}/parse_and_plan`;
        try {
            const res = await fetch(AGENT_ENDPOINT, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text: text })
            });
            if (!res.ok) throw new Error(`Agent returned status ${res.status}`);
           
            console.log("Agent flow triggered. Refreshing state...");
            textInput.placeholder = "Done! Refreshing...";
            await new Promise(r => setTimeout(r, 2000)); // Wait for agent to process
            await fetchState();
            textInput.placeholder = "Type or use your keyboard mic...";
        } catch (err) {
            console.error("Error calling agent:", err);
            textInput.placeholder = "Error: Agent failed. Try again.";
        }
        textInput.disabled = false;
        sendButton.disabled = false;
    }

    async function fetchState() {
        if (isFetching) return;
        isFetching = true;
        console.log("Fetching state...");
        try {
            const res = await fetch(`${API_BASE_URL}/demo_state`);
            if (!res.ok) throw new Error(`Failed to fetch state: ${res.status}`);
            state = await res.json();
            console.log("State received:", state);
            render();
        } catch (err) {
            console.error("Error fetching state:", err);
            textInput.placeholder = "Error: Could not load tasks.";
        }
        isFetching = false;
    }

    async function deleteTask(taskId) {
        console.log(`Deleting task: ${taskId}`);
        state.tasks = state.tasks.filter(t => t.id !== taskId);
        render(); // Optimistic update

        try {
            await fetch(`${API_BASE_URL}/delete_task`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ taskId: taskId })
            });
        } catch (err) {
            console.error("Error deleting task:", err);
            fetchState(); // Re-sync if delete fails
        }
    }

    function isValidEmail(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }

    async function sendClarification(taskID, question, answer) {
        if (question.includes("email") && !isValidEmail(answer)) {
            alert("Please enter a valid email address.");
            return;
        }
        console.log(`Clarifying task ${taskID} with answer: ${answer}`);
        try {
            await fetch(`${API_BASE_URL}/clarify`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ taskID, question, answer })
            });
            // Poll for state to update
            await new Promise(r => setTimeout(r, 2000));
            await fetchState();
        } catch (err) {
            console.error("Error sending clarification:", err);
        }
    }
   
    // --- SYNC ALL BUTTON ---
    async function runFullSync() {
        console.log("Running full sync...");
        textInput.placeholder = "Syncing all sources...";
        syncAllButton.disabled = true;
        syncAllButton.innerText = "Syncing...";
        textInput.disabled = true;
        sendButton.disabled = true;

        try {
            await fetch(`${API_BASE_URL}/sync_all`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ url: DEMO_CALENDAR_ICS_URL })
            });
           
            await new Promise(r => setTimeout(r, 8000));
            await fetchState();
           
            textInput.placeholder = "Sync complete! You can now add tasks.";
            hasSynced = true;
        } catch (err) {
            textInput.placeholder = "Error: Full sync failed.";
        }
       
        syncAllButton.disabled = false;
        syncAllButton.innerText = "Sync All";
        textInput.disabled = false;
        sendButton.disabled = false;
    }
   
    syncAllButton.addEventListener("click", (e) => {
        e.preventDefault();
        runFullSync();
    });

    // --- RENDER FUNCTIONS ---
    function render() {
        todayList.innerHTML = "";
        tomorrowList.innerHTML = "";
        inboxList.innerHTML = "";
        clarifyList.innerHTML = "";

        const tasksToClarify = state.tasks.filter(t => t.needsClarification);
        if (tasksToClarify.length > 0) {
            clarifySection.style.display = "block";
            tasksToClarify.forEach(renderClarifyItem);
        } else {
            clarifySection.style.display = "none";
        }

        const otherTasks = state.tasks.filter(t => !t.needsClarification);
        let tasksRendered = 0;

        otherTasks.sort((a, b) => {
            if (a.dueDate && b.dueDate) {
                return new Date(a.dueDate) - new Date(b.dueDate);
            }
            if (a.dueDate) return -1;
            if (b.dueDate) return 1;
            return 0;
        });

        otherTasks.forEach(task => {
            const el = renderTaskItem(task);
            if (task.planDay === "today") {
                todayList.appendChild(el);
                tasksRendered++;
            } else if (task.planDay === "tomorrow") {
                tomorrowList.appendChild(el);
                tasksRendered++;
            } else {
                inboxList.appendChild(el);
                tasksRendered++;
            }
        });

        if (tasksRendered === 0 && tasksToClarify.length === 0) {
            if (hasSynced) {
                inboxList.innerHTML = "<li>All clear! Use the text bar to add tasks.</li>";
            } else {
                inboxList.innerHTML = "<li>Tap 'Sync All' to load your life.</li>";
            }
        }
    }

    function renderTaskItem(task) {
        const li = document.createElement("li");
        li.className = "task-item";
       
        let dueHTML = "";
        if (task.dueDate) {
            const startTime = new Date(task.dueDate);
            const duration = task.duration || 60;
            const endTime = new Date(startTime.getTime() + duration * 60000);

            const timeFormat = { hour: 'numeric', minute: '2-digit' };
            const dateFormat = { month: 'short', day: 'numeric' };

            const startDateStr = startTime.toLocaleDateString(undefined, dateFormat);
            const startTimeStr = startTime.toLocaleTimeString(undefined, timeFormat);
            const endTimeStr = endTime.toLocaleTimeString(undefined, timeFormat);

            dueHTML = `<div class="due">${startDateStr}, ${startTimeStr} - ${endTimeStr}</div>`;
        }
       
        li.innerHTML = `
            <div class="task-content">
                <div class="title">${task.title}</div>
                ${dueHTML}
            </div>
            <button class="done-button">✓</button>
        `;
       
        li.querySelector(".done-button").addEventListener("click", () => {
            deleteTask(task.id);
        });
       
        return li;
    }

    function renderClarifyItem(task) {
        const itemDiv = document.createElement("div");
        itemDiv.className = "clarify-item";
       
        const question = task.pendingQuestions[0] || "Needs information";
        const inputId = `clarify-input-${task.id}`;

        itemDiv.innerHTML = `
            <p><strong>${task.title}</strong></p>
            <p>${question}</p>
            <div>
                <input type="text" id="${inputId}" class="clarify-input" placeholder="Type an email...">
                <button class="clarify-save">Save</button>
            </div>
        `;

        itemDiv.querySelector(".clarify-save").addEventListener("click", () => {
            const answer = document.getElementById(inputId).value.trim();
            if (answer) {
                sendClarification(task.id, question, answer);
            }
        });
        clarifyList.appendChild(itemDiv);
    }

    // --- EMAIL AGENT ---
    async function handleEmailCommand(text) {
        console.log("Email command detected:", text);

        // Parse the command: "email <person> about <topic>"
        const emailMatch = text.match(/email\s+(.+?)\s+about\s+(.+)/i);

        if (!emailMatch) {
            alert("Please use format: 'email [person] about [topic]'");
            textInput.disabled = false;
            sendButton.disabled = false;
            textInput.placeholder = "Type or use your keyboard mic...";
            return;
        }

        const toName = emailMatch[1].trim();
        const purpose = emailMatch[2].trim();

        try {
            const response = await fetch(`${API_BASE_URL}/draft_email`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ to_name: toName, purpose: purpose, tone: "auto" })
            });

            const data = await response.json();

            if (!data.ok) {
                alert(data.message);
                textInput.disabled = false;
                sendButton.disabled = false;
                textInput.placeholder = "Type or use your keyboard mic...";
                return;
            }

            // Show email preview modal
            showEmailPreview(data);

        } catch (error) {
            console.error("Error drafting email:", error);
            alert("Failed to draft email. Please try again.");
            textInput.disabled = false;
            sendButton.disabled = false;
            textInput.placeholder = "Type or use your keyboard mic...";
        }
    }

    function showEmailPreview(emailData) {
        // Create modal
        const modal = document.createElement("div");
        modal.className = "email-modal";
        modal.innerHTML = `
            <div class="email-modal-content">
                <div class="email-modal-header">
                    <h2>Review Email</h2>
                    <button class="email-modal-close">&times;</button>
                </div>
                <div class="email-modal-body">
                    <div class="email-field">
                        <label><strong>To:</strong></label>
                        <div>${emailData.to_name} (${emailData.to_email})</div>
                    </div>
                    <div class="email-field">
                        <label><strong>Subject:</strong></label>
                        <input type="text" id="email-subject" value="${emailData.subject}">
                    </div>
                    <div class="email-field">
                        <label><strong>Message:</strong></label>
                        <textarea id="email-body" rows="10">${emailData.body}</textarea>
                    </div>
                    <div class="email-context">
                        <small><strong>Context:</strong> Used ${emailData.context_used} emails. ${emailData.context_summary}</small>
                    </div>
                </div>
                <div class="email-modal-footer">
                    <button class="email-btn-cancel">Cancel</button>
                    <button class="email-btn-send">Send Email</button>
                </div>
            </div>
        `;

        document.body.appendChild(modal);

        // Handle close
        modal.querySelector(".email-modal-close").addEventListener("click", () => {
            document.body.removeChild(modal);
            textInput.disabled = false;
            sendButton.disabled = false;
            textInput.placeholder = "Type or use your keyboard mic...";
        });

        modal.querySelector(".email-btn-cancel").addEventListener("click", () => {
            document.body.removeChild(modal);
            textInput.disabled = false;
            sendButton.disabled = false;
            textInput.placeholder = "Type or use your keyboard mic...";
        });

        // Handle send
        modal.querySelector(".email-btn-send").addEventListener("click", async () => {
            const subject = document.getElementById("email-subject").value;
            const body = document.getElementById("email-body").value;

            modal.querySelector(".email-btn-send").disabled = true;
            modal.querySelector(".email-btn-send").innerText = "Sending...";

            try {
                const response = await fetch(`${API_BASE_URL}/send_email`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        to_email: emailData.to_email,
                        subject: subject,
                        body: body
                    })
                });

                const result = await response.json();

                if (result.ok) {
                    alert("Email sent successfully!");
                    document.body.removeChild(modal);
                } else {
                    alert("Failed to send email: " + result.message);
                    modal.querySelector(".email-btn-send").disabled = false;
                    modal.querySelector(".email-btn-send").innerText = "Send Email";
                }

            } catch (error) {
                console.error("Error sending email:", error);
                alert("Failed to send email. Please try again.");
                modal.querySelector(".email-btn-send").disabled = false;
                modal.querySelector(".email-btn-send").innerText = "Send Email";
            }

            textInput.disabled = false;
            sendButton.disabled = false;
            textInput.placeholder = "Type or use your keyboard mic...";
        });
    }

    // --- INIT ---
    fetchState();
});