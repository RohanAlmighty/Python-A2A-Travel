// Chat page for the Host Agent. Talks A2A: it posts to /message:stream and reads status updates.

const SVG = "http://www.w3.org/2000/svg";
const START_HINT = "Ask about flights, bookings, or a travel problem…";
const GREETINGS = [
  (name) => `Where to, ${name}?`,
  () => "Ready for your next trip?",
  () => "Need a hand with a booking?",
  (name) => `What can I sort out, ${name}?`,
];
const GREETING_MS = 4000;
// The reply passes through the Host in milliseconds, so keep that state on screen long enough to see.
const RETURN_MS = 900;
// On mobile the diagram covers the chat, so keep it up long enough to show that an agent is waiting for an answer.
const WAITING_MS = 1500;
const mobileView = matchMedia("(max-width: 820px)"); // Same width as the mobile layout in style.css.
const SUGGESTIONS = [
  "What bookings do I have?",
  "Find flights from Delhi to Tokyo",
  "Show me past cases about lost bags",
];
const ICONS = {
  user: "M4 21c0-4 3.6-6 8-6s8 2 8 6M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
  host: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M16.2 7.8l-2.1 6.3-6.3 2.1 2.1-6.3z",
  booking: "M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z",
  support: "M8.5 8h7a3.5 3.5 0 0 1 3.5 3.5v3a3.5 3.5 0 0 1-3.5 3.5h-7a3.5 3.5 0 0 1-3.5-3.5v-3a3.5 3.5 0 0 1 3.5-3.5zM10 15.2c1.2.8 2.8.8 4 0M9.5 11.8v1.2M14.5 11.8v1.2M12 8V5M13.2 3.8a1.2 1.2 0 1 1-2.4 0 1.2 1.2 0 0 1 2.4 0M5 11H3.8a1 1 0 0 0-1 1v2a1 1 0 0 0 1 1H5M19 11h1.2a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H19M20.2 15v1.5c0 2.8-2 4.5-5.2 4.5h-1.5",
  other: "M5 8h14v11H5zM12 8V4M9 13v1M15 13v1",
};
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const $ = (id) => document.getElementById(id);
const cards = JSON.parse($("cards").textContent); // { host, agents } as A2A Agent Cards.
const agentNames = cards.agents.map((card) => card.name);
const models = JSON.parse($("models").textContent);

/* ---------- Agent map ---------- */

const nodes = new Map();
const edges = new Map();

function svg(tag, attributes, parent) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  parent.append(element);
  return element;
}

function addEdge(key, [x1, y1], [x2, y2]) {
  const middle = (y1 + y2) / 2;
  const d = `M${x1} ${y1}C${x1} ${middle} ${x2} ${middle} ${x2} ${y2}`;
  edges.set(key, svg("path", { class: "edge", d }, $("map")));
}

// Labels sit below a node, or beside it when a line leaves from its bottom edge.
function addNode(key, label, icon, [x, y], beside = false) {
  const group = svg("g", {
    class: "node", transform: `translate(${x} ${y})`,
    tabindex: 0, role: "button", "aria-label": `${label} details`, "aria-haspopup": "dialog", "aria-expanded": "false",
  }, $("map"));
  // An outside press closes the card before the click arrives, so remember what was open.
  let wasOpen = false;
  group.onpointerdown = () => { wasOpen = openCardKey === key; };
  group.onclick = () => { if (wasOpen) $("card").hidePopover(); else openCard(key); };
  group.onkeydown = (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    openCard(key);
  };
  svg("circle", { class: "halo", r: 38 }, group);
  svg("circle", { class: "ring", r: 28 }, group);
  svg("circle", { class: "ring", r: 28 }, group);
  const orb = svg("g", { class: "orb" }, group);
  svg("circle", { class: "disc", r: 28 }, orb);
  svg("path", { class: "icon", d: ICONS[icon], transform: "translate(-12 -12)" }, orb);
  const [labelAt, statusAt] = beside ? [{ x: 44, y: -2 }, { x: 44, y: 16 }] : [{ y: 54 }, { y: 71 }];
  const side = beside ? "beside" : "";
  svg("text", { class: `label ${side}`, ...labelAt }, group).textContent = label;
  const status = svg("text", { class: `status ${side}`, ...statusAt }, group);
  nodes.set(key, { group, status });
}

function agentIcon(name) {
  if (/booking/i.test(name)) return "booking";
  return /support/i.test(name) ? "support" : "other";
}

// Configured models, not reported by the agents. Support searches past cases before every resolution.
function agentModels(name) {
  return agentIcon(name) === "support" ? `${models.chat} + ${models.embedding}` : models.chat;
}

function shortLabel(name) {
  if (/booking/i.test(name)) return "Bookings";
  return name.replace(/\s+Agent$/i, "");
}

function drawMap() {
  const user = [200, 40];
  const host = [200, 175];
  const places = agentNames.map((_, i) => [(400 * (i + 0.5)) / agentNames.length, 315]);
  addEdge("user", user, host);
  agentNames.forEach((name, i) => addEdge(name, host, places[i]));
  if (places.length >= 2) addEdge("hop", places[0], places[1]);
  svg("text", { class: "map-protocol", x: 200, y: 262 }, $("map")).textContent = "A2A 1.0";
  addNode("user", "You", "user", user, true);
  addNode("host", "Host", "host", host, true);
  agentNames.forEach((name, i) => addNode(name, shortLabel(name), agentIcon(name), places[i]));
}

function setNode(key, state = "", status = "") {
  const node = nodes.get(key);
  if (!node) return;
  node.group.setAttribute("class", `node ${state}`);
  node.status.textContent = status;
}

function setEdge(key, state = "") {
  // The traveler stays connected to the Host. Agent lines only show while a request uses them.
  edges.get(key)?.setAttribute("class", `edge ${key === "user" ? "session" : ""} ${state}`);
}

// Lines fade out after a delay, so a returning dot can finish travelling along them first.
const edgeTimers = new Map();

function setEdgeLater(key, delay = 650) {
  clearTimeout(edgeTimers.get(key));
  edgeTimers.set(key, setTimeout(() => setEdge(key), delay));
}

function hopBackwards(fromAgent, toAgent) {
  return agentNames.indexOf(fromAgent) > agentNames.indexOf(toAgent);
}

function resetMap() {
  edgeTimers.forEach((timer) => clearTimeout(timer));
  edgeTimers.clear();
  nodes.forEach((_, key) => setNode(key));
  edges.forEach((_, key) => setEdge(key));
  setNode("user", "current");
}

// Send a glowing dot along a line. Purely visual, so nothing waits for it.
function travel(key, backwards = false) {
  const path = edges.get(key);
  if (!path || reducedMotion.matches) return;
  const length = path.getTotalLength();
  const spark = svg("circle", { class: "spark", r: 5 }, $("map"));
  const start = performance.now();
  requestAnimationFrame(function move(now) {
    const progress = Math.min(Math.max((now - start) / 650, 0), 1);
    const eased = progress * progress * (3 - 2 * progress);
    const point = path.getPointAtLength(length * (backwards ? 1 - eased : eased));
    spark.setAttribute("cx", point.x);
    spark.setAttribute("cy", point.y);
    if (progress < 1) requestAnimationFrame(move);
    else spark.remove();
  });
}

/* ---------- Agent cards ---------- */

let openCardKey = null;

function make(tag, className, text = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function isLocal(hostname) {
  return hostname === "localhost" || hostname === "127.0.0.1";
}

// When the app is hosted, the specialists run on private addresses that visitors cannot open.
function isReachable(url) {
  return !isLocal(new URL(url).hostname) || isLocal(location.hostname);
}

// What the card shows for a node: the signed-in traveler, or an Agent Card.
function cardDetails(key) {
  if (key === "user") {
    return { title: user.name, about: "Signed-in demo traveler.", facts: [["Email", user.email]], skills: [] };
  }
  const card = key === "host" ? cards.host : cards.agents.find(({ name }) => name === key);
  const { url, protocolBinding, protocolVersion } = card.supportedInterfaces[0];
  const reachable = isReachable(url);
  return {
    title: card.name,
    about: card.description,
    facts: [
      ...(reachable ? [["Address", url]] : []),
      ["Protocol", `A2A ${protocolVersion}, ${protocolBinding}`],
      ...(key === "host" ? [] : [["Framework", "LangGraph"]]),
      ["Streaming", card.capabilities?.streaming ? "Yes" : "No"],
      ["Version", card.version],
      // From models.json, because Agent Cards do not list models.
      ["Model", key === "host" ? models.routing : agentModels(key)],
    ],
    skills: card.skills ?? [],
    source: reachable ? `${url.replace(/\/$/, "")}/.well-known/agent-card.json` : null,
  };
}

function fillCard(key) {
  const { title, about, facts, skills, source } = cardDetails(key);
  const heading = make("h2", "", title);
  heading.id = "card-title";
  const list = make("dl", "");
  for (const [term, value] of facts) list.append(make("dt", "", term), make("dd", "", value));
  $("card").replaceChildren(heading, make("p", "about", about), list);
  if (skills.length) {
    const items = make("ul", "");
    for (const skill of skills) {
      const item = make("li", "");
      item.append(make("strong", "", skill.name), make("p", "", skill.description));
      items.append(item);
    }
    $("card").append(make("h3", "", "Skills"), items);
  }
  if (source) {
    const link = make("a", "", "View Agent Card JSON");
    link.href = source;
    link.target = "_blank";
    link.rel = "noopener";
    $("card").append(link);
  }
}

// Place the card beside its node, or below it on narrow screens, and grow it from the node.
function placeCard(group) {
  const card = $("card");
  const area = group.getBoundingClientRect();
  const disc = group.querySelector(".disc").getBoundingClientRect();
  const [x, y] = [disc.left + disc.width / 2, disc.top + disc.height / 2];
  const [width, height] = [card.offsetWidth, card.offsetHeight];
  const fitsBeside = area.right + 14 + width <= innerWidth - 12;
  const clamp = (value, size, limit) => Math.max(12, Math.min(value, limit - size - 12));
  const left = clamp(fitsBeside ? area.right + 14 : x - width / 2, width, innerWidth);
  const top = clamp(fitsBeside ? y - height / 2 : area.bottom + 10, height, innerHeight);
  card.style.left = `${left}px`;
  card.style.top = `${top}px`;
  card.style.transformOrigin = `${x - left}px ${y - top}px`;
}

function openCard(key) {
  $("card").hidePopover();
  fillCard(key);
  $("card").showPopover();
  $("card").scrollTop = 0;
  placeCard(nodes.get(key).group);
  openCardKey = key;
  nodes.get(key).group.setAttribute("aria-expanded", "true");
  $("card").focus({ preventScroll: true });
}

$("card").addEventListener("beforetoggle", (event) => {
  if (event.newState !== "closed") return;
  nodes.get(openCardKey)?.group.setAttribute("aria-expanded", "false");
  openCardKey = null;
});
for (const type of ["resize", "scroll"]) addEventListener(type, () => $("card").hidePopover());

/* ---------- Steps ---------- */

let currentStep = null;

function showElapsed() {
  if (!currentStep) return;
  const seconds = (performance.now() - currentStep.start) / 1000;
  currentStep.item.querySelector(".time").textContent = `${seconds.toFixed(1)}s`;
}
setInterval(showElapsed, 100);

function finishStep() {
  showElapsed();
  currentStep?.item.classList.remove("current");
  currentStep = null;
}

function addStep(label, state = "", model = "") {
  finishStep();
  const item = document.createElement("li");
  item.className = state;
  for (const [className, text] of [["label", label], ["time", ""], ["model", model]]) {
    const part = document.createElement("span");
    part.className = className;
    part.textContent = text;
    item.append(part);
  }
  $("steps").append(item);
  item.scrollIntoView({ block: "nearest" });
  if (state.split(" ").includes("current")) currentStep = { item, start: performance.now() };
}

/* ---------- Chat ---------- */

// Render the small Markdown subset the agents use. Text nodes only, so replies cannot inject HTML.
function renderReply(text, target) {
  for (const raw of text.split("\n")) {
    const line = document.createElement("div");
    line.className = "line";
    const bullet = raw.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
    if (bullet) {
      line.classList.add("item");
      line.style.marginLeft = `${Math.min(bullet[1].length, 8) * 0.4}em`;
      line.append(/\d/.test(bullet[2]) ? `${bullet[2]} ` : "• ");
    }
    for (const part of (bullet ? bullet[3] : raw).split(/(\*\*[^*]+\*\*|`[^`]+`)/)) {
      const tag = part.startsWith("**") && part.length > 4 ? "strong" : part.startsWith("`") && part.length > 2 ? "code" : null;
      if (!tag) { line.append(part); continue; }
      const element = document.createElement(tag);
      element.textContent = tag === "strong" ? part.slice(2, -2).replaceAll("`", "") : part.slice(1, -1);
      line.append(element);
    }
    target.append(line);
  }
}

function scrollDown() {
  $("messages").scrollTo({ top: $("messages").scrollHeight, behavior: reducedMotion.matches ? "auto" : "smooth" });
}

function addMessage(kind, text, who) {
  const message = document.createElement("div");
  message.className = `msg ${kind}`;
  if (who) {
    const label = document.createElement("div");
    label.className = "who";
    label.textContent = who;
    message.append(label);
  }
  const body = document.createElement("div");
  body.className = "body";
  if (kind === "user") body.textContent = text;
  else renderReply(text, body);
  message.append(body);
  $("messages").append(message);
  scrollDown();
  return message;
}

function addConfirm(message) {
  const row = document.createElement("div");
  row.className = "confirm";
  for (const answer of ["Yes", "No"]) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = answer.toLowerCase();
    button.textContent = answer;
    button.onclick = () => send(answer);
    row.append(button);
  }
  message.append(row);
  scrollDown();
}

function showThinking(text) {
  let line = document.querySelector(".thinking");
  if (!text) { line?.remove(); return; }
  if (!line) {
    line = document.createElement("div");
    line.className = "thinking";
    $("messages").append(line);
  }
  line.textContent = text;
  scrollDown();
}

/* ---------- A2A ---------- */

let user = null; // Signed-in account { name, email } from /auth/me or a successful sign-in.
let chat = null; // { contextId, taskId, waiting, busy, abort } for the open conversation.

// Raised when the Host rejects the session cookie, for example after it expires during a chat.
class SessionEndedError extends Error {}

async function* streamMessage(text, conversation) {
  const message = { messageId: newId(), role: "ROLE_USER", parts: [{ text }], contextId: conversation.contextId };
  if (conversation.taskId) message.taskId = conversation.taskId;
  // The Host takes the traveler from the session cookie, so the request does not name one.
  const response = await fetch("/message:stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", "A2A-Version": "1.0" },
    body: JSON.stringify({ message }),
    signal: conversation.abort.signal,
  });
  if (response.status === 401) throw new SessionEndedError();
  if (!response.ok) throw new Error(`The Host returned HTTP ${response.status}.`);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop();
    for (const line of lines) if (line.startsWith("data:")) yield JSON.parse(line.slice(5));
  }
}

function newId() {
  return crypto.randomUUID();
}

function showProgress({ step, agent, skill, from_agent: fromAgent }) {
  if (step === "routing") {
    showThinking("Routing…");
    setNode("user");
    setNode("host", "current working", "Choosing an agent");
    addStep("Choosing an agent", "current", models.routing);
  } else if (step === "sent") {
    showThinking(`${shortLabel(agent)} is working…`);
    setNode("user");
    setNode("host", "", "Waiting for reply");
    setNode(agent, "current working", "Working");
    setEdge(agent, "active");
    travel(agent);
    addStep(`${shortLabel(agent)}: ${skill.replaceAll("_", " ")}`, "current", agentModels(agent));
  } else if (step === "hop_sent") {
    showThinking(`${shortLabel(fromAgent)} is asking ${shortLabel(agent)}…`);
    setNode(fromAgent, "", "Waiting for reply");
    setNode(agent, "current working", "Working");
    setEdge("hop", "active");
    travel("hop", hopBackwards(fromAgent, agent));
    addStep(`${shortLabel(fromAgent)} → ${shortLabel(agent)}: ${skill.replaceAll("_", " ")}`, "current sub", agentModels(agent));
  } else if (step === "hop_received") {
    showThinking(`${shortLabel(fromAgent)} is working…`);
    setNode(agent, "done", "Done");
    setNode(fromAgent, "current working", "Working");
    setEdge("hop", "returning");
    travel("hop", !hopBackwards(fromAgent, agent));
    setEdgeLater("hop");
    finishStep();
  } else if (step === "received") {
    showThinking("Returning reply…");
    setNode("host", "current", "Returning reply");
    setNode(agent, "done", "Done");
    setEdge(agent, "returning");
    travel(agent, true);
    finishStep();
  }
}

function showResult(state, text, agent, conversation, wasWaiting) {
  const waiting = state === "TASK_STATE_INPUT_REQUIRED";
  const failed = state !== "TASK_STATE_COMPLETED" && !waiting;
  finishStep();
  setNode("host");
  if (!failed) travel("user", true);
  setEdge("user");
  if (waiting) {
    setNode(agent, "waiting", "Waiting for you");
    setEdge(agent, "waiting");
    setNode("user", "current waiting", "Your turn");
    setEdge("user", "waiting");
    addStep("Waiting for your answer", "waiting");
  } else if (failed) {
    setNode(agent ?? "host", "failed", "Failed");
    if (agent) setEdge(agent);
    setNode("user", "current", "Your turn");
    addStep("Request failed", "failed");
  } else {
    if (!agent) setNode("host", "done", "Answered");
    else setEdge(agent);
    setNode("user", "current", "Your turn");
    addStep("Reply delivered");
  }
  const message = addMessage(failed ? "agent error" : "agent", text, agent ? shortLabel(agent) : "Host");
  // After a failed confirmation the Host still waits for the answer, so offer the buttons again.
  conversation.waiting = waiting || (failed && wasWaiting);
  if (conversation.waiting) addConfirm(message);
  $("input").placeholder = conversation.waiting ? "Reply yes or no…" : "Ask a follow-up…";
}

async function send(text) {
  const conversation = chat;
  if (!text.trim() || conversation.busy) return;
  const wasWaiting = conversation.waiting;
  conversation.busy = true;
  $("workspace").classList.add("busy");
  $("composer").lastElementChild.disabled = true;
  document.querySelector(".welcome")?.remove();
  $("workspace").classList.remove("idle");
  document.querySelectorAll(".confirm").forEach((row) => row.remove());
  resetMap();
  $("steps").replaceChildren();
  addMessage("user", text);
  showThinking("Sending…");
  setEdge("user", "active");
  travel("user");

  let agent = null;
  let result = null;
  let returnedAt = null;
  try {
    for await (const event of streamMessage(text, conversation)) {
      const update = event.statusUpdate;
      if (chat !== conversation) return;
      if (event.task) conversation.taskId = event.task.id;
      if (!update) continue;
      if (update.metadata?.step) {
        if (update.metadata.step === "sent" || update.metadata.step === "received") {
          agent = update.metadata.agent ?? agent;
        }
        showProgress(update.metadata);
        if (update.metadata.step === "received") returnedAt = performance.now();
      } else if (update.status.message) {
        result = { state: update.status.state, text: update.status.message.parts.map((p) => p.text ?? "").join("\n") };
      }
    }
    if (!result) throw new Error("The Host closed the connection without a reply.");
  } catch (error) {
    if (chat !== conversation) return;
    if (error instanceof SessionEndedError) {
      endSession("Your session ended. Sign in again.");
      return;
    }
    result = { state: "TASK_STATE_FAILED", text: `Could not get a reply. ${error.message}` };
  }
  if (returnedAt !== null) {
    const remaining = RETURN_MS - (performance.now() - returnedAt);
    await new Promise((resolve) => setTimeout(resolve, remaining));
  }
  if (chat !== conversation) return;
  showThinking("");
  showResult(result.state, result.text, agent, conversation, wasWaiting);
  if (result.state !== "TASK_STATE_INPUT_REQUIRED") conversation.taskId = null;
  else if (mobileView.matches) {
    await new Promise((resolve) => setTimeout(resolve, WAITING_MS));
    if (chat !== conversation) return;
  }
  conversation.busy = false;
  $("workspace").classList.remove("busy");
  $("composer").lastElementChild.disabled = false;
  $("input").focus();
}

// Fade through the greetings until the first message replaces the welcome screen.
function rotateGreeting(title) {
  const name = firstName(user);
  const line = document.createElement("span");
  line.textContent = GREETINGS[0](name);
  // Screen readers get one fixed heading, so the changing text is not announced again and again.
  line.setAttribute("aria-hidden", "true");
  title.setAttribute("aria-label", line.textContent);
  title.append(line);
  if (reducedMotion.matches) return;
  let index = 0;
  const timer = setInterval(async () => {
    if (!title.isConnected) { clearInterval(timer); return; }
    const fade = { duration: 450, easing: "ease", fill: "forwards" };
    const leaving = line.animate({ opacity: [1, 0], transform: ["none", "translateY(-14px)"] }, fade);
    await leaving.finished;
    index = (index + 1) % GREETINGS.length;
    line.textContent = GREETINGS[index](name);
    line.animate({ opacity: [0, 1], transform: ["translateY(14px)", "none"] }, { ...fade, fill: "none" });
    leaving.cancel();
  }, GREETING_MS);
}

function startChat() {
  chat?.abort.abort();
  chat = { contextId: newId(), taskId: null, waiting: false, busy: false, abort: new AbortController() };
  currentStep = null;
  $("workspace").classList.add("idle");
  $("workspace").classList.remove("busy");
  resetMap();
  $("steps").replaceChildren();
  $("composer").lastElementChild.disabled = false;
  $("input").value = "";
  $("input").placeholder = START_HINT;

  const welcome = document.createElement("div");
  welcome.className = "welcome";
  const title = document.createElement("h2");
  rotateGreeting(title);
  const hint = document.createElement("p");
  hint.textContent = "Ask a question and watch the agents work.";
  const chips = document.createElement("div");
  chips.className = "chips";
  for (const suggestion of SUGGESTIONS) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = suggestion;
    chip.onclick = () => send(suggestion);
    chips.append(chip);
  }
  welcome.append(title, hint, chips);
  $("messages").replaceChildren(welcome);
  $("input").focus();
}

/* ---------- On-screen keyboard ---------- */

// Browsers do not report the keyboard, so compare the visible height with the tallest seen at this width.
// iOS puts the keyboard over the page and Android shrinks the page. Setting the height covers both.
const viewport = window.visualViewport;
let fullSize = { width: 0, height: 0 };

function fitKeyboard() {
  if (viewport.scale > 1.01) return; // Pinch zoom also shrinks the visible area.
  if (viewport.width !== fullSize.width) fullSize = { width: viewport.width, height: 0 };
  fullSize.height = Math.max(fullSize.height, viewport.height, innerHeight);
  const typing = document.activeElement?.matches("input");
  const open = mobileView.matches && typing && fullSize.height - viewport.height > 150;
  const root = document.documentElement;
  root.classList.toggle("keyboard", open);
  if (!open) { root.style.removeProperty("--app-height"); return; }
  root.style.setProperty("--app-height", `${viewport.height}px`);
  scrollTo(0, 0);
  document.activeElement.scrollIntoView({ block: "nearest" });
}
viewport?.addEventListener("resize", fitKeyboard);
if (viewport) fitKeyboard();

/* ---------- Logo ---------- */

// A logo's animation restarts each time it is shown again, so tie every logo to the page clock to keep them in step.
function syncLogo(logo) {
  for (const animation of logo.getAnimations({ subtree: true })) animation.startTime = 0;
}
document.querySelectorAll(".logo").forEach(syncLogo);
document.addEventListener("animationstart", ({ target }) => {
  const logo = target.closest(".logo");
  if (logo) syncLogo(logo);
});

/* ---------- Sign-in and theme ---------- */

function firstName({ name }) {
  return name.split(" ")[0];
}

function showScreen() {
  $("login").hidden = Boolean(user);
  $("workspace").hidden = $("account").hidden = !user;
}

const AUTH_PANELS = ["continue-panel", "signin-form", "signup-form"];
let pendingAccount = null; // Account from /auth/me, waiting on the continue screen.

// Show one panel of the sign-in card and hide the others.
function showPanel(id) {
  for (const panel of AUTH_PANELS) $(panel).hidden = panel !== id;
  document.querySelector(".login-card").classList.remove("checking");
}

function setAuthHeading(title, hint) {
  $("auth-title").textContent = title;
  $("auth-hint").textContent = hint;
}

// Slide a message open, or closed when it is empty. The old text stays while it closes, so it does not vanish early.
function setError(line, message) {
  if (message) line.textContent = message;
  line.parentElement.classList.toggle("open", Boolean(message));
}

function setFormError(form, message) {
  setError(form.querySelector(".form-error"), message);
}

function setFieldError(input, message) {
  setError($(`${input.id}-error`), message);
  if (message) input.setAttribute("aria-invalid", "true");
  else input.removeAttribute("aria-invalid");
}

function shake(element) {
  element.classList.remove("shake");
  void element.offsetWidth; // Restarts the animation when the same error happens twice.
  element.classList.add("shake");
}

function rejectField(input, message) {
  setFieldError(input, message);
  shake(input.parentElement);
}

// Same rules as the server, checked first so most mistakes show without a request.
function fieldProblem(input) {
  const value = input.name === "password" ? input.value : input.value.trim();
  if (!value) return `Enter your ${input.labels[0].textContent.toLowerCase()}.`;
  if (input.name === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value)) return "Enter a valid email, like you@example.com.";
  if (input.minLength > 0 && value.length < input.minLength) return `Use at least ${input.minLength} characters.`;
  return "";
}

function checkForm(form) {
  const invalid = [...form.querySelectorAll("input")].filter((input) => {
    const problem = fieldProblem(input);
    if (problem) rejectField(input, problem);
    else setFieldError(input, "");
    return problem;
  });
  invalid[0]?.focus();
  return invalid.length === 0;
}

function setPasswordVisible(button, visible) {
  button.parentElement.querySelector("input").type = visible ? "text" : "password";
  button.setAttribute("aria-pressed", String(visible));
  button.setAttribute("aria-label", visible ? "Hide password" : "Show password");
}

// Clear errors and hide the password again. Passwords never stay in a form that is not on screen.
function resetForm(form) {
  form.elements.password.value = "";
  setPasswordVisible(form.querySelector(".reveal"), false);
  setFormError(form, "");
  form.querySelectorAll("input").forEach((input) => setFieldError(input, ""));
}

// On touch screens focus would open the keyboard before the traveler has seen the page.
function focusOnDesktop(input) {
  if (!matchMedia("(pointer: coarse)").matches) input.focus();
}

function showSignIn(message = "") {
  pendingAccount = null;
  const form = $("signin-form");
  resetForm(form);
  setFormError(form, message);
  showPanel("signin-form");
  setAuthHeading("Welcome back", "Sign in to plan and manage your trips.");
  focusOnDesktop(form.elements.email);
}

function showSignUp() {
  const form = $("signup-form");
  form.reset();
  resetForm(form);
  showPanel("signup-form");
  setAuthHeading("Create your account", "You need an invite code to join.");
  focusOnDesktop(form.elements.name);
}

// A valid session cookie skips the form: the traveler confirms the account first.
function showContinue(account) {
  pendingAccount = account;
  $("continue-name").textContent = `Continue as ${firstName(account)}`;
  $("continue-email").textContent = account.email;
  showPanel("continue-panel");
  setAuthHeading("Welcome back", "Pick up where you left off.");
  $("continue-button").focus();
}

function enterWorkspace(account) {
  user = account;
  pendingAccount = null;
  $("user-name").textContent = user.name;
  showScreen();
  startChat();
}

// Ends the session on this page: stops the chat and shows the sign-in form.
function endSession(message = "") {
  chat?.abort.abort();
  chat = null;
  user = null;
  $("messages").replaceChildren();
  showScreen();
  showSignIn(message);
}

async function postJson(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, data };
}

// Send a sign-in or sign-up form and enter the chat when the server accepts it.
async function submitAuth(form, path, body) {
  if (!checkForm(form)) return;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  setFormError(form, "");
  try {
    const { ok, status, data } = await postJson(path, body);
    if (!ok) {
      const message = data.error ?? "Something went wrong. Try again.";
      // Show the error on the field that caused it, when the status says which one.
      const field = { 403: form.elements.invite_code, 409: form.elements.email }[status];
      if (field) {
        rejectField(field, message);
        field.focus();
      } else {
        setFormError(form, message);
        shake(form.querySelector(".form-error"));
      }
      return;
    }
    resetForm(form);
    enterWorkspace(data);
  } catch {
    setFormError(form, "Could not reach the server. Try again.");
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

async function signOut() {
  await postJson("/auth/logout", {}).catch(() => {});
  endSession();
}

async function restoreSession() {
  const response = await fetch("/auth/me").catch(() => null);
  if (response?.ok) showContinue(await response.json());
  else showSignIn();
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme").setAttribute("aria-checked", String(theme === "dark"));
}

$("theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", theme);
  setTheme(theme);
});

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  if (chat.busy) return;
  const text = $("input").value;
  $("input").value = "";
  send(text);
});
$("new-chat").addEventListener("click", startChat);
$("sign-out").addEventListener("click", signOut);

$("signin-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const { email, password } = form.elements;
  submitAuth(form, "/auth/login", { email: email.value, password: password.value });
});
$("signup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const { name, email, password, invite_code: inviteCode } = form.elements;
  submitAuth(form, "/auth/signup", {
    name: name.value,
    email: email.value,
    password: password.value,
    invite_code: inviteCode.value,
  });
});
for (const input of document.querySelectorAll(".auth-form input")) {
  input.addEventListener("input", () => {
    setFieldError(input, "");
    setFormError(input.form, "");
  });
}
for (const button of document.querySelectorAll(".reveal")) {
  button.addEventListener("click", () => setPasswordVisible(button, button.getAttribute("aria-pressed") !== "true"));
}
$("to-signup").addEventListener("click", showSignUp);
$("to-signin").addEventListener("click", () => showSignIn());
$("continue-button").addEventListener("click", () => enterWorkspace(pendingAccount));
$("use-other").addEventListener("click", async () => {
  await postJson("/auth/logout", {}).catch(() => {});
  showSignIn();
});

setTheme(document.documentElement.dataset.theme);
drawMap();
restoreSession();
