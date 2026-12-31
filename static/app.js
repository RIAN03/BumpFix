const form = document.querySelector("#upgrade-form");
const submitButton = document.querySelector("#submit-button");
const statusBadge = document.querySelector("#status-badge");
const activityLog = document.querySelector("#activity-log");
const elapsedTime = document.querySelector("#elapsed-time");
const resultPanel = document.querySelector("#result-panel");
const workflowSteps = [...document.querySelectorAll(".workflow-step")];

let timerId;
let requestStartedAt;

function addActivity(message, kind = "info") {
  const entry = document.createElement("div");
  entry.className = "activity-entry";
  entry.dataset.kind = kind;

  const dot = document.createElement("span");
  dot.className = "activity-dot";
  dot.setAttribute("aria-hidden", "true");

  const text = document.createElement("p");
  text.textContent = message;

  const time = document.createElement("time");
  time.dateTime = new Date().toISOString();
  time.textContent = new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date());

  entry.append(dot, text, time);
  activityLog.append(entry);
  entry.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function setStatus(label, state) {
  statusBadge.textContent = label;
  statusBadge.dataset.state = state;
}

function setStep(stepName, state, label) {
  const step = workflowSteps.find((item) => item.dataset.step === stepName);
  if (!step) return;

  step.dataset.state = state;
  step.querySelector(".step-state").textContent = label;
}

function resetSteps() {
  workflowSteps.forEach((step) => {
    step.dataset.state = "waiting";
    step.querySelector(".step-state").textContent = "Waiting";
  });
}

function startTimer() {
  requestStartedAt = Date.now();
  elapsedTime.textContent = "Elapsed 0:00";
  timerId = window.setInterval(() => {
    const seconds = Math.floor((Date.now() - requestStartedAt) / 1000);
    const minutes = Math.floor(seconds / 60);
    elapsedTime.textContent = `Elapsed ${minutes}:${String(seconds % 60).padStart(2, "0")}`;
  }, 1000);
}

function stopTimer() {
  window.clearInterval(timerId);
  timerId = undefined;
}

function showResult(message, kind, pullRequestUrl) {
  resultPanel.replaceChildren();
  resultPanel.className = `result-panel result-${kind}`;
  resultPanel.hidden = false;

  const text = document.createElement("p");
  text.textContent = message;
  resultPanel.append(text);

  if (pullRequestUrl) {
    try {
      const url = new URL(pullRequestUrl);
      if (url.protocol === "https:" && url.hostname === "github.com") {
        const link = document.createElement("a");
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "Open pull request";
        resultPanel.append(link);
      }
    } catch {
      // Ignore an invalid URL from the API response; keep the result text visible.
    }
  }
}

async function getErrorMessage(response) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail.map((item) => item.msg || "Invalid input").join("; ");
    }
    return "The server rejected the request.";
  }

  return "The server returned an unexpected error. Check the backend logs for details.";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;

  const formData = new FormData(form);
  const requestBody = {
    repo_url: String(formData.get("repo_url")).trim(),
    package_name: String(formData.get("package_name")).trim(),
    base_branch: String(formData.get("base_branch")).trim(),
  };

  submitButton.disabled = true;
  submitButton.querySelector(".button-label").textContent = "Workflow running…";
  resultPanel.hidden = true;
  resetSteps();
  setStatus("Running", "running");
  startTimer();
  addActivity(`Submitted upgrade request for ${requestBody.package_name}.`);
  addActivity("Waiting for the backend. Its detailed logs are not streamed to this page.");

  try {
    const response = await fetch("/inputs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
    });

    if (!response.ok) {
      const message = await getErrorMessage(response);
      const isTestFailure =
        response.status === 422 &&
        message.toLowerCase().includes("tests still fail");

      setStatus(isTestFailure ? "Tests failed" : "Request failed", "error");
      if (isTestFailure) {
        setStep("repair", "error", "Tests failed");
        setStep("pull-request", "skipped", "Not created");
      }
      addActivity(`Backend returned HTTP ${response.status}: ${message}`, "error");
      showResult(message, "error");
      return;
    }

    const result = await response.json();
    const upgradedVersion = result.upgraded_version
      ? ` ${result.upgraded_version}`
      : "";

    setStatus("Completed", "success");
    workflowSteps.forEach((step) => setStep(step.dataset.step, "success", "Complete"));
    addActivity(`Workflow completed. Upgraded${upgradedVersion}.`, "success");
    if (result.pull_request_url) {
      addActivity("Pull request created successfully.", "success");
    }
    showResult(
      result.pull_request_url
        ? `Upgrade completed${upgradedVersion}. Review the pull request before merging.`
        : `Workflow completed${upgradedVersion}.`,
      "success",
      result.pull_request_url,
    );
  } catch (error) {
    const message =
      error instanceof TypeError
        ? "Could not reach /inputs. Confirm the page is served by the BumpFix backend and that the server is running."
        : "The request could not be completed. Check the backend logs for details.";
    setStatus("Connection error", "error");
    addActivity(message, "error");
    showResult(message, "error");
  } finally {
    stopTimer();
    submitButton.disabled = false;
    submitButton.querySelector(".button-label").textContent = "Start upgrade";
  }
});