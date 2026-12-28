// Chat page for the Host Agent. Talks A2A: it posts to /message:stream and reads status updates.

const SVG = "http://www.w3.org/2000/svg";
// Demo travelers from the seed data. Signing in only picks one of them; there is no authentication.
const USERS = [
  { name: "Aarav Mehta", email: "aarav.mehta@example.com" },
  { name: "Maya Lin", email: "maya.lin@example.com" },
];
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
  support: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4.9 4.9l4.3 4.3M14.8 14.8l4.3 4.3M14.8 9.2l4.3-4.3M4.9 19.1l4.3-4.3",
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

let user = null; // Signed-in traveler from USERS.
let chat = null; // { contextId, taskId, waiting, busy, abort } for the open conversation.

async function* streamMessage(text, conversation) {
  const message = { messageId: newId(), role: "ROLE_USER", parts: [{ text }], contextId: conversation.contextId };
  if (conversation.taskId) message.taskId = conversation.taskId;
  const response = await fetch("/message:stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", "A2A-Version": "1.0" },
    body: JSON.stringify({ message, metadata: { traveler_email: user.email } }),
    signal: conversation.abort.signal,
  });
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

/* ---------- Sign-in and theme ---------- */

function firstName({ name }) {
  return name.split(" ")[0];
}

function initials({ name }) {
  return name.split(" ").map((part) => part[0]).join("");
}

function showScreen() {
  $("login").hidden = Boolean(user);
  $("workspace").hidden = $("account").hidden = !user;
}

function signIn(selected) {
  user = selected;
  $("avatar").textContent = initials(user);
  $("user-name").textContent = user.name;
  showScreen();
  startChat();
}

function signOut() {
  chat?.abort.abort();
  chat = null;
  user = null;
  $("messages").replaceChildren();
  showScreen();
  $("users").firstElementChild.focus();
}

function drawUsers() {
  for (const option of USERS) {
    const button = document.createElement("button");
    button.type = "button";
    const avatar = document.createElement("span");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = initials(option);
    button.append(avatar, `Continue as ${firstName(option)}`);
    button.onclick = () => signIn(option);
    $("users").append(button);
  }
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
setTheme(document.documentElement.dataset.theme);
drawMap();
drawUsers();
