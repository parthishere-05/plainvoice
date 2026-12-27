const draft = document.querySelector("#draft");
const wordCount = document.querySelector("#word-count");
const reviewButton = document.querySelector("#review");
const aiReviewButton = document.querySelector("#ai-review");
const aiOutput = document.querySelector("#ai-output");
const aiConfigNote = document.querySelector("#ai-config-note");
let latestAIResult = null;
const buttonLabel = document.querySelector(".button-label");
const emptyState = document.querySelector("#empty-state");
const report = document.querySelector("#report");
const statusPill = document.querySelector("#status-pill");
let latestReport = null;

function countWords(value) {
  const matches = value.trim().match(/[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?/g);
  return matches ? matches.length : 0;
}

function updateCount() {
  const count = countWords(draft.value);
  wordCount.textContent = `${count.toLocaleString()} ${count === 1 ? "word" : "words"}`;
}

function invalidateReport() {
  latestReport = null;
  latestAIResult = null;
  aiOutput.classList.add("hidden");
  report.classList.add("hidden");
  emptyState.classList.remove("hidden");
  const hasDraft = Boolean(draft.value.trim());
  emptyState.querySelector("h3").textContent = hasDraft ? "Draft changed." : "Clarity over polish.";
  emptyState.querySelector("p").textContent = hasDraft
    ? "Run a new review to assess the current version of your draft."
    : "Run a review to see specific places worth a second look — and why.";
  document.querySelector("#result-title").textContent = hasDraft
    ? "Review your latest draft."
    : "Your review lives here.";
  statusPill.textContent = hasDraft ? "Not reviewed" : "Waiting";
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderReport(data) {
  latestReport = data;
  emptyState.classList.add("hidden");
  report.classList.remove("hidden");
  document.querySelector("#result-title").textContent = "A closer look.";
  statusPill.textContent = "Reviewed";
  const summary = data.summary;
  const metrics = document.querySelector("#metrics");
  metrics.replaceChildren();
  [["words", summary.words], ["paragraphs", summary.paragraphs], ["sentences", summary.sentences]].forEach(([label, value]) => {
    const card = element("div", "metric");
    card.append(element("strong", "", Number(value || 0).toLocaleString()), element("span", "", label));
    metrics.append(card);
  });

  const findings = document.querySelector("#findings");
  findings.replaceChildren();
  document.querySelector("#finding-count").textContent = `${data.issues.length} ${data.issues.length === 1 ? "finding" : "findings"}`;
  if (!data.issues.length) {
    findings.append(element("p", "small-muted", "No rule-based prompts were triggered. That is not a guarantee that every sentence is clear or accurate."));
  }
  data.issues.forEach((issue) => {
    const card = element("article", "finding");
    const top = element("div", "finding-top");
    top.append(element("span", "level", issue.level), element("h4", "", issue.label), element("span", "location", `Line ${issue.line}`));
    card.append(top, element("blockquote", "excerpt", issue.excerpt));
    card.append(element("p", "", issue.why_it_matters));
    card.append(element("p", "prompt", `Consider: ${issue.revision_prompt}`));
    findings.append(card);
  });
  const limitations = document.querySelector("#limitations");
  limitations.replaceChildren();
  data.limitations.forEach((item) => limitations.append(element("li", "", item)));
}

async function reviewDraft() {
  if (!draft.value.trim()) {
    draft.focus();
    statusPill.textContent = "Add text first";
    return;
  }
  const draftSnapshot = draft.value;
  reviewButton.disabled = true;
  buttonLabel.textContent = "Reviewing…";
  statusPill.textContent = "Working";
  try {
    const response = await fetch("/api/review", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: draftSnapshot})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Review failed.");
    if (draft.value !== draftSnapshot) {
      statusPill.textContent = "Draft changed";
      return;
    }
    renderReport(data);
  } catch (error) {
    if (draft.value === draftSnapshot) {
      latestReport = null;
      report.classList.add("hidden");
      statusPill.textContent = "Could not review";
      document.querySelector("#result-title").textContent = "Review unavailable.";
      emptyState.classList.remove("hidden");
      emptyState.querySelector("h3").textContent = "Something went wrong.";
      emptyState.querySelector("p").textContent = error.message;
    }
  } finally {
    reviewButton.disabled = false;
    buttonLabel.textContent = "Rule-based review";
  }
}

function appendTextList(target, values, emptyMessage) {
  target.replaceChildren();
  if (!values.length) { target.append(element("li", "", emptyMessage)); return; }
  values.forEach((value) => target.append(element("li", "", value)));
}

function renderAIResult(data) {
  latestAIResult = data;
  emptyState.classList.add("hidden");
  aiOutput.classList.remove("hidden");
  document.querySelector("#result-title").textContent = "An actionable edit.";
  statusPill.textContent = "AI reviewed";
  document.querySelector("#ai-assessment").textContent = data.overall_assessment;
  const priorities = document.querySelector("#ai-priorities");
  const priorityList = document.querySelector("#ai-priority-list");
  priorityList.replaceChildren();
  if (data.priority_actions.length) {
    data.priority_actions.forEach((item) => priorityList.append(element("li", "", item)));
    priorities.classList.remove("hidden");
  } else { priorities.classList.add("hidden"); }
  const findings = document.querySelector("#ai-findings");
  findings.replaceChildren();
  if (!data.findings.length) findings.append(element("p", "small-muted", "The AI reviewer did not identify a specific issue that needs changing. Check the revised draft and verify its facts."));
  data.findings.forEach((finding) => {
    const card = element("article", "ai-finding");
    const top = element("div", "ai-finding-top");
    top.append(element("span", "ai-severity", finding.severity), element("h4", "", finding.issue));
    card.append(top, element("blockquote", "", finding.excerpt));
    card.append(element("p", "", finding.why_it_matters));
    card.append(element("p", "", "Do this: " + finding.recommended_action));
    if (finding.example_edit) card.append(element("p", "ai-example", "Example edit: " + finding.example_edit));
    findings.append(card);
  });
  document.querySelector("#ai-revised-draft").value = data.revised_draft;
  appendTextList(document.querySelector("#ai-revision-notes"), data.revision_notes, "No structural changes were necessary.");
  appendTextList(document.querySelector("#ai-facts"), data.facts_to_verify, "No additional fact checks were flagged; you are still responsible for accuracy.");
}

async function refreshAIStatus() {
  try {
    const response = await fetch("/api/ai-status", {headers: {"Accept": "application/json"}});
    if (!response.ok) throw new Error("status unavailable");
    const data = await response.json();
    aiReviewButton.disabled = !data.configured;
    aiConfigNote.textContent = data.configured
      ? "AI editor connected. Drafts are sent to the configured AI provider for processing."
      : "AI editor is not configured on this server yet. Rule-based review remains available.";
  } catch {
    aiReviewButton.disabled = true;
    aiConfigNote.textContent = "Could not check AI editor availability. Rule-based review remains available.";
  }
}

async function runAIReview() {
  if (!draft.value.trim()) { draft.focus(); statusPill.textContent = "Add text first"; return; }
  const snapshot = draft.value;
  aiReviewButton.disabled = true;
  aiReviewButton.textContent = "Reviewing and editing…";
  statusPill.textContent = "AI working";
  aiConfigNote.textContent = "The AI editor is analyzing your draft. This may take several seconds.";
  try {
    const response = await fetch("/api/ai-review", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: snapshot})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "AI editing failed.");
    if (draft.value !== snapshot) {
      statusPill.textContent = "Draft changed";
      aiConfigNote.textContent = "The draft changed while the AI review was running. Run it again on the current version.";
      return;
    }
    renderAIResult(data);
    aiConfigNote.textContent = "AI review complete. Check every suggestion and verify every factual claim before using the revision.";
  } catch (error) {
    if (draft.value === snapshot) {
      aiOutput.classList.remove("hidden");
      document.querySelector("#ai-assessment").textContent = error.message;
      document.querySelector("#ai-priorities").classList.add("hidden");
      document.querySelector("#ai-findings").replaceChildren();
      document.querySelector("#ai-revised-draft").value = "";
      document.querySelector("#ai-revision-notes").replaceChildren();
      document.querySelector("#ai-facts").replaceChildren();
      statusPill.textContent = "AI unavailable";
      aiConfigNote.textContent = "The AI request did not complete. Your original draft has not been changed.";
    }
  } finally {
    aiReviewButton.textContent = "AI review + edit";
    refreshAIStatus();
  }
}

aiReviewButton.addEventListener("click", runAIReview);

document.querySelector("#copy-ai-revision").addEventListener("click", async () => {
  const value = document.querySelector("#ai-revised-draft").value;
  if (!value) return;
  try { await navigator.clipboard.writeText(value); document.querySelector("#copy-ai-revision").textContent = "Copied"; }
  catch { document.querySelector("#copy-ai-revision").textContent = "Copy unavailable"; }
});

document.querySelector("#apply-ai-revision").addEventListener("click", () => {
  const revised = document.querySelector("#ai-revised-draft").value;
  if (!revised.trim()) return;
  draft.value = revised;
  updateCount();
  invalidateReport();
  statusPill.textContent = "Revision applied";
  aiConfigNote.textContent = "The suggested revision is now in the editor. Review it carefully before using it.";
  draft.focus();
});

draft.addEventListener("input", () => {
  updateCount();
  invalidateReport();
});
reviewButton.addEventListener("click", reviewDraft);
document.querySelector("#clear").addEventListener("click", () => {
  draft.value = "";
  updateCount();
  latestReport = null;
  latestAIResult = null;
  aiOutput.classList.add("hidden");
  report.classList.add("hidden");
  emptyState.classList.remove("hidden");
  emptyState.querySelector("h3").textContent = "Clarity over polish.";
  emptyState.querySelector("p").textContent = "Run a review to see specific places worth a second look — and why.";
  document.querySelector("#result-title").textContent = "Your review lives here.";
  statusPill.textContent = "Waiting";
  draft.focus();
});
function loadSample() {
  draft.value = "I am passionate about innovation and making a meaningful impact. In today's fast-paced world, technology plays a crucial role in solving problems. I am a hardworking and detail-oriented team player.\n\nFurthermore, I am excited about the opportunity to leverage my skills. I built a small sensor system that sent an alert to my phone when a beam was interrupted.\n\nAdditionally, I completed 3 projects and improved response time by 25%.";
  updateCount();
  invalidateReport();
  draft.focus();
}
document.querySelector("#load-sample").addEventListener("click", loadSample);
document.querySelector("#load-sample-top").addEventListener("click", () => {
  loadSample();
  document.querySelector("#draft").scrollIntoView({behavior: "smooth", block: "center"});
});
draft.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    reviewDraft();
  }
});
document.querySelector("#copy-report").addEventListener("click", async () => {
  if (!latestReport) return;
  const lines = ["PLAINVOICE EDITORIAL REVIEW", `${latestReport.summary.words} words · ${latestReport.summary.findings} findings`, ""];
  latestReport.issues.forEach((issue, index) => {
    lines.push(`${index + 1}. ${issue.label} (line ${issue.line})`, issue.excerpt, issue.why_it_matters, `Consider: ${issue.revision_prompt}`, "");
  });
  lines.push("Limitations", ...latestReport.limitations.map(item => `- ${item}`));
  const button = document.querySelector("#copy-report");
  try {
    await navigator.clipboard.writeText(lines.join("\n"));
    button.textContent = "Copied";
    document.querySelector("#copy-help").textContent = "Review copied to your clipboard.";
    setTimeout(() => { button.textContent = "Copy review"; }, 1600);
  } catch {
    button.textContent = "Copy unavailable";
    document.querySelector("#copy-help").textContent = "Clipboard access was blocked. You can still select and copy the findings manually.";
  }
});
updateCount();
refreshAIStatus();
