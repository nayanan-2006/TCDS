const PHASES = [
  { id: "tokens", label: "Lexical Analysis" },
  { id: "ast", label: "Syntax Analysis" },
  { id: "semantic", label: "Semantic Analysis" },
  { id: "tac", label: "Three Address Code" },
  { id: "optimized", label: "Optimized TAC" },
  { id: "target", label: "Target Code" },
  { id: "vm", label: "Virtual Machine Output" }
];
const EMPTY_PHASES = {
  tokens: "Compile a program to view the token listing.",
  ast: "Compile a program to view the abstract syntax tree.",
  semantic: "Compile a program to view semantic notes and the symbol table.",
  tac: "Compile a program to view three-address code.",
  optimized: "Compile a program to view optimized three-address code.",
  target: "Compile a program to view stack-machine instructions.",
  vm: "Compile a program, then press Run to execute it."
};

const DIRS = ["NORTH", "SOUTH", "EAST", "WEST"];
const COLOURS = ["RED", "YELLOW", "GREEN"];

const state = {
  sampleId: "V2",
  activePhase: "tokens",
  compiled: null,
  ran: false,
  stale: false,
  eventIndex: 0,
  timer: null
};

const els = {};

document.addEventListener("DOMContentLoaded", init);

function init() {
  els.sampleSelect = document.getElementById("sampleSelect");
  els.sourceEditor = document.getElementById("sourceEditor");
  els.lineNumbers = document.getElementById("lineNumbers");
  els.inputValues = document.getElementById("inputValues");
  els.compileBtn = document.getElementById("compileBtn");
  els.runBtn = document.getElementById("runBtn");
  els.clearBtn = document.getElementById("clearBtn");
  els.downloadBtn = document.getElementById("downloadBtn");
  els.statusBadge = document.getElementById("statusBadge");
  els.parityLabel = document.getElementById("parityLabel");
  els.phaseOutput = document.getElementById("phaseOutput");
  els.staleNote = document.getElementById("staleNote");
  els.consoleLog = document.getElementById("consoleLog");
  els.simStatus = document.getElementById("simStatus");
  els.prevBtn = document.getElementById("prevBtn");
  els.nextBtn = document.getElementById("nextBtn");
  els.playBtn = document.getElementById("playBtn");
  els.resetBtn = document.getElementById("resetBtn");
  els.phaseRail = document.getElementById("phaseRail");
  els.tabs = document.getElementById("phaseTabs");

  PHASES.forEach((phase) => {
    const tab = document.createElement("button");
    tab.type = "button";
    tab.className = "tab-btn";
    tab.dataset.phase = phase.id;
    tab.textContent = phase.label;
    tab.addEventListener("click", () => selectPhase(phase.id));
    els.tabs.appendChild(tab);

    const rail = document.createElement("button");
    rail.type = "button";
    rail.dataset.phase = phase.id;
    rail.textContent = shortPhase(phase.id);
    rail.addEventListener("click", () => selectPhase(phase.id));
    els.phaseRail.appendChild(rail);
  });

  Object.values(SAMPLES).forEach((sample) => {
    const option = document.createElement("option");
    option.value = sample.id;
    option.textContent = sample.label;
    els.sampleSelect.appendChild(option);
  });

  els.sampleSelect.addEventListener("change", () => loadSample(els.sampleSelect.value));
  els.sourceEditor.addEventListener("input", onSourceEdited);
  els.sourceEditor.addEventListener("scroll", syncLineScroll);
  els.compileBtn.addEventListener("click", () => requestCompile(false));
  els.runBtn.addEventListener("click", () => requestCompile(true));
  els.clearBtn.addEventListener("click", clearEditor);
  els.downloadBtn.addEventListener("click", downloadSource);
  els.prevBtn.addEventListener("click", () => stepEvent(-1));
  els.nextBtn.addEventListener("click", () => stepEvent(1));
  els.playBtn.addEventListener("click", togglePlay);
  els.resetBtn.addEventListener("click", resetSimulator);

  loadSample("V2", { silent: true });
  log("info", "Dashboard ready. Sample programs are loaded locally and compile through the Flask backend.");
  setStatus("Ready", "");
  renderPhase();
  resetLamps();
}

function shortPhase(id) {
  return {
    tokens: "1 Lex",
    ast: "2 AST",
    semantic: "3 Semantic",
    tac: "4 TAC",
    optimized: "5 Opt TAC",
    target: "6 Target",
    vm: "7 VM"
  }[id];
}

function loadSample(id, options = {}) {
  const sample = SAMPLES[id];
  if (!sample) return;
  stopPlay();
  state.sampleId = id;
  state.compiled = null;
  state.ran = false;
  state.stale = false;
  state.eventIndex = 0;
  els.sampleSelect.value = id;
  els.sourceEditor.value = sample.source;
  els.inputValues.value = id === "READ_INPUT" ? "12" : "";
  updateLineNumbers();
  resetLamps();
  setSimStatus("Idle. Compile a sample, then Run to step through sample signal events.");
  setStatus("Ready", "");
  els.parityLabel.textContent = "Parity: —";
  selectPhase("tokens");
  updateRail();
  if (!options.silent) {
    log("info", `Loaded sample ${sample.label}.`);
  }
}

function onSourceEdited() {
  updateLineNumbers();
  const sample = SAMPLES[state.sampleId];
  const edited = !sample || els.sourceEditor.value !== sample.source;
  if (state.compiled && edited) {
    state.stale = true;
    els.staleNote.hidden = false;
    log("warn", "Source changed after the last compilation. Compile again.");
  }
}

function updateLineNumbers() {
  const count = Math.max(1, els.sourceEditor.value.split("\n").length);
  els.lineNumbers.textContent = Array.from({ length: count }, (_, i) => i + 1).join("\n");
  syncLineScroll();
}

function syncLineScroll() {
  els.lineNumbers.scrollTop = els.sourceEditor.scrollTop;
}

async function requestCompile(run) {
  stopPlay();
  const source = els.sourceEditor.value;
  if (!source.trim()) {
    log("warn", "The editor is empty. Load a sample program first.");
    setStatus("Empty", "warn");
    return;
  }

  const inputs = els.inputValues.value.trim() ? els.inputValues.value.trim().split(/\s+/) : [];
  setBusy(true);
  log("info", run ? "Run requested." : "Compile requested.");

  let result;
  try {
    result = await TCDSL_API.compile({
      source,
      sampleId: state.sampleId,
      inputs,
      run
    });
  } catch (error) {
    setBusy(false);
    log("err", error.message || "The compiler request failed.");
    setStatus("Request failed", "fail");
    return;
  }

  setBusy(false);

  state.compiled = result;
  state.ran = Boolean(run && result.ok);
  state.stale = false;
  state.eventIndex = 0;
  els.staleNote.hidden = true;
  els.parityLabel.textContent = `Parity: ${result.parity}`;

  log(result.ok ? "ok" : "warn", result.summary);
  result.warnings.forEach((message) => log("warn", message));
  result.errors.forEach((message) => log("err", message));

  if (result.ok && run) {
    result.phases.vm
      .split("\n")
      .filter((line) => line.startsWith("[") || /^-?\d/.test(line))
      .forEach((line) => log("exec", line));
    setStatus("Run complete", "ok");
  } else if (result.ok) {
    log("ok", "Compile listings are ready. Press Run to execute the program.");
    setStatus("Compiled", "ok");
  } else {
    const label = {
      lexical: "Lexical error",
      syntax: "Syntax error",
      semantic: "Semantic error",
      runtime: "Runtime error"
    }[result.stoppedAt] || "Error";
    setStatus(label, "fail");
  }

  resetLamps();
  if (state.ran && result.events.length) {
    setSimStatus(`Event 1 / ${result.events.length}. Use Next or Auto Play. Lamps show only events replayed so far.`);
    applyEventsThrough(0);
    describeCurrentEvent();
  } else if (!result.events.length) {
    setSimStatus(result.ok
      ? "This program has no light or wait events."
      : "No signal events. Compilation stopped at the reported diagnostic.");
  } else {
    setSimStatus("Signal events are stored. Press Run to play them. Compile does not execute the program.");
  }

  if (run) selectPhase("vm");
  else selectPhase(firstPhase(result));
  updateRail();
}

function firstPhase(result) {
  if (result.stoppedAt === "lexical") return "tokens";
  if (result.stoppedAt === "syntax") return "ast";
  if (result.stoppedAt === "semantic") return "semantic";
  return "tokens";
}

function selectPhase(id) {
  state.activePhase = id;
  document.querySelectorAll(".tab-btn").forEach((button) => {
    button.classList.toggle("active", button.dataset.phase === id);
  });
  renderPhase();
}

function renderPhase() {
  const result = state.compiled;
  if (!result) {
    els.phaseOutput.textContent = EMPTY_PHASES[state.activePhase];
    return;
  }
  if (state.activePhase === "vm" && result.ok && !state.ran) {
    els.phaseOutput.textContent =
      "Virtual machine not executed.\n\nPress Run to execute this program.";
    return;
  }
  els.phaseOutput.textContent = result.phases[state.activePhase] || "";
}

function updateRail() {
  const result = state.compiled;
  const order = ["tokens", "ast", "semantic", "tac", "optimized", "target", "vm"];
  const stopIndex = {
    lexical: 0,
    syntax: 1,
    semantic: 2,
    runtime: 6,
    none: 7
  }[result ? result.stoppedAt : "none"];

  els.phaseRail.querySelectorAll("button").forEach((button) => {
    const index = order.indexOf(button.dataset.phase);
    button.classList.remove("done", "pending", "stopped", "skip");
    if (!result) return;
    if (button.dataset.phase === "vm" && result.ok && !state.ran) {
      button.classList.add("pending");
      return;
    }
    if (index < stopIndex) button.classList.add("done");
    else if (index === stopIndex && result.stoppedAt !== "none") button.classList.add("stopped");
    else if (index > stopIndex) button.classList.add("skip");
    else button.classList.add("done");
  });
}

function setStatus(text, kind) {
  els.statusBadge.textContent = text;
  els.statusBadge.className = `badge${kind ? ` ${kind}` : ""}`;
}

function setBusy(busy) {
  els.compileBtn.disabled = busy;
  els.runBtn.disabled = busy;
}

function log(kind, message) {
  const line = document.createElement("div");
  line.className = `console-line ${kind}`;
  const time = document.createElement("span");
  time.className = "tag";
  time.textContent = new Date().toLocaleTimeString();
  line.append(time, document.createTextNode(message));
  els.consoleLog.appendChild(line);
  els.consoleLog.scrollTop = els.consoleLog.scrollHeight;
}

function clearEditor() {
  stopPlay();
  els.sourceEditor.value = "";
  state.compiled = null;
  state.ran = false;
  state.stale = false;
  state.eventIndex = 0;
  els.staleNote.hidden = true;
  updateLineNumbers();
  resetLamps();
  setSimStatus("Editor cleared.");
  setStatus("Ready", "");
  els.parityLabel.textContent = "Parity: —";
  renderPhase();
  updateRail();
  log("info", "Editor cleared.");
}

function downloadSource() {
  const blob = new Blob([els.sourceEditor.value], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${(state.sampleId || "program").toLowerCase()}_program.tcl`;
  link.click();
  URL.revokeObjectURL(url);
  log("info", `Downloaded ${link.download}.`);
}

function resetLamps() {
  DIRS.forEach((dir) => setLamp(dir, "RED"));
}

function setLamp(direction, colour) {
  const housing = document.querySelector(`[data-direction="${direction}"]`);
  if (!housing) return;
  COLOURS.forEach((name) => {
    housing.querySelector(`[data-colour="${name}"]`).classList.toggle("on", name === colour);
  });
}

function applyEventsThrough(index) {
  resetLamps();
  const events = state.compiled?.events || [];
  for (let i = 0; i <= index && i < events.length; i += 1) {
    const event = events[i];
    if (event.kind === "light") setLamp(event.direction, event.colour);
  }
}

function describeCurrentEvent() {
  const events = state.compiled?.events || [];
  if (!events.length) return;
  const event = events[state.eventIndex];
  const text = event.kind === "light"
    ? `[LIGHT] ${event.direction} -> ${event.colour}`
    : `[WAIT] ${event.duration} (shown only; the page does not delay for this duration)`;
  setSimStatus(`Event ${state.eventIndex + 1} / ${events.length}: ${text}`);
}

function setSimStatus(text) {
  els.simStatus.textContent = text;
}

function stepEvent(delta) {
  const events = state.compiled?.events || [];
  if (!state.ran || !events.length) {
    log("info", "Run a sample that contains light or wait commands before stepping the simulator.");
    return;
  }
  state.eventIndex = Math.min(events.length - 1, Math.max(0, state.eventIndex + delta));
  applyEventsThrough(state.eventIndex);
  describeCurrentEvent();
}

function togglePlay() {
  if (state.timer) {
    stopPlay();
    return;
  }
  const events = state.compiled?.events || [];
  if (!state.ran || events.length < 2) {
    log("info", "Auto Play needs a completed sample run with more than one signal event. Try sample V2.");
    return;
  }
  els.playBtn.textContent = "Pause";
  state.timer = window.setInterval(() => {
    if (state.eventIndex >= events.length - 1) {
      stopPlay();
      return;
    }
    state.eventIndex += 1;
    applyEventsThrough(state.eventIndex);
    describeCurrentEvent();
  }, 900);
}

function stopPlay() {
  if (state.timer) {
    window.clearInterval(state.timer);
    state.timer = null;
  }
  if (els.playBtn) els.playBtn.textContent = "Auto Play";
}

function resetSimulator() {
  stopPlay();
  state.eventIndex = 0;
  const events = state.compiled?.events || [];
  if (state.ran && events.length) {
    applyEventsThrough(0);
    describeCurrentEvent();
  } else {
    resetLamps();
    setSimStatus("Simulator reset. All four approaches show RED.");
  }
}
