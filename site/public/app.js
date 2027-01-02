"use strict";

const byId = id => document.getElementById(id);
const views = [
  ["housing.png", "Enclosure", "125.8 × 95.8 × 27.1 mm",
    "The orange cover lifts off to reach the replaceable protocol module.",
    byId("product").alt],
  ["housing-exploded.png", "Exploded view", "Five layers",
    "The blue block shows the space reserved for the emulator module. The lid holds the main board at its four corners.",
    "Exploded view of the orange cover, grey lid, blue module envelope, green circuit board and black base."],
  ["main-board-top.png", "Main board", "120 × 90 mm",
    "USB-C connects to the controller. The two headers on the right lead to the target board.",
    "The main PCB with a daughterboard slot, signal buffers and two headers."],
  ["icepi-adapter-top.png", "FPGA adapter", "Icepi Zero",
    "The Icepi Zero would plug into this adapter and use its own USB cable for programming.",
    "KiCad render of the adapter for an Icepi Zero FPGA board."]
];

function picker(selector, onSelect) {
  const buttons = document.querySelectorAll(selector + " button");
  buttons.forEach((button, index) => {
    button.onclick = () => {
      buttons.forEach(other => other.setAttribute("aria-pressed", other === button));
      onSelect(index);
    };
  });
}

let selected = 0, viewer, loading = false, supported = true;

function setCaption(index) {
  selected = index;
  const [file, title, measure, caption, alt] = views[index];
  byId("product").src = "/" + file;
  byId("product").alt = alt;
  byId("figure").textContent = "FIG. 0" + (index + 1);
  byId("view-title").textContent = title;
  byId("measure").textContent = measure;
  byId("view-caption").textContent = caption;
}

function renderView(index) {
  setCaption(index);
  const interactive = Boolean(viewer && index < 2);
  byId("static-label").hidden = interactive;
  byId("medium").textContent = interactive ? "3D · Drag to rotate" : "CAD render";
  if (viewer) viewer(index);
  if (index < 2 && !viewer && supported) {
    byId("medium").textContent = "Loading 3D…";
    if (!loading) loadViewer();
  }
}

function fallback() {
  supported = false;
  viewer = null;
  byId("assembly").hidden = byId("model-tools").hidden = true;
  byId("explore").textContent = "See all views ↑";
  byId("explode").querySelector("sup").hidden = true;
  renderView(selected);
}

async function loadViewer() {
  loading = true;
  try {
    const {createViewer} = await import("/viewer.js");
    viewer = await createViewer(byId("assembly"), fallback, index => {
      if (selected === index) return;
      setCaption(index);
      document.querySelectorAll(".views button").forEach((b, i) => b.setAttribute("aria-pressed", i === index));
    });
    renderView(selected);
  } catch {
    fallback();
  }
}

picker(".views", renderView);
function openExploded() {
  if (location.hash === "#exploded" && selected !== 1) byId("explode").click();
}
window.addEventListener("hashchange", openExploded);
openExploded();
byId("explore").addEventListener("click", () => {
  byId("explode").click();
  byId("explode").focus({preventScroll:true});
});

const jobs = [
  ["Sensor", "Read a sensor register",
    "Send a register address, then let the sensor take over the data line to return the reading.",
    ["SCL →", "SDA ↔"]],
  ["Flash chip", "Check a flash chip’s identity",
    "Select the chip and clock out an identification command. Read the manufacturer and device IDs on the return line.",
    ["CS →", "SCLK →", "MOSI →", "MISO ←"]],
  ["Controller", "Listen to a boot log",
    "Capture a controller’s startup messages over its serial port, then send a command back on the other line.",
    ["TX →", "RX ←"]],
  ["Debug port", "Identify a microcontroller",
    "Clock a request into the debug port and turn the data line around to read its ID. Real-target compatibility is still under development.",
    ["SWCLK →", "SWDIO ↔"]],
  ["Scan chain", "Check a scan chain",
    "Select the IDCODE instruction and clock the device identifiers back through the chain.",
    ["TCK →", "TMS →", "TDI →", "TDO ←"]]
];

function describe(index) {
  const [target, title, example, wires] = jobs[index];
  byId("target").textContent = target;
  byId("job").textContent = title;
  byId("example").textContent = example;
  byId("wires").replaceChildren(...wires.map(text => {
    const row = document.createElement("div");
    const label = document.createElement("span");
    label.textContent = text;
    row.className = text.endsWith("→") ? "out" : "in";
    row.append(label);
    return row;
  }));
}
picker(".bus-tabs", describe);
describe(0);

function revealPrivacy() {
  if (location.hash === "#data") byId("data").open = true;
}
document.querySelector("#privacy a").addEventListener("click", () => { byId("data").open = true; });
window.addEventListener("hashchange", revealPrivacy);
revealPrivacy();

const form = byId("signup");
const submit = form.querySelector("button");
const email = byId("email");
const notice = byId("notice");
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  // The request carries the address as it is now, so hold it still until the response is handled.
  submit.disabled = email.readOnly = true;
  form.setAttribute("aria-busy", "true");
  notice.textContent = "Saving your email…";
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), 15000);
  try {
    const response = await fetch("/api/signup", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({email: email.value}),
      signal: timeout.signal,
    });
    const result = await response.json();
    if (response.ok && result.ok === true) {
      form.reset();
      form.hidden = true;
      notice.className = "success";
      notice.textContent = "You’re on the list. We’ll email you when workbench-io is available.";
      notice.focus({preventScroll: true});
    } else {
      notice.textContent = result.message || "We couldn’t save your email. Please try again.";
    }
  } catch {
    notice.textContent = "We couldn’t confirm your signup. Check your connection and try again.";
  } finally {
    clearTimeout(timer);
    form.removeAttribute("aria-busy");
    submit.disabled = email.readOnly = form.hidden;
  }
});
submit.disabled = false;
