const $ = (id) => document.getElementById(id);
let ws = null;
let recognition = null;
let manuallyStopped = false;
let reconnectTimer = null;
let sending = false;
let lastSubmitted = "";
let lastSubmittedAt = 0;
let continuousWanted = false;

const token = (sessionStorage.getItem("aurex_token") || prompt("Enter your AUREX pairing token") || "").trim();
if (token) sessionStorage.setItem("aurex_token", token);

function add(text, who) {
  const el = document.createElement("div");
  el.className = "bubble " + who;
  el.textContent = text;
  $("log").appendChild(el);
  $("log").scrollTop = $("log").scrollHeight;
}

function chooseIndianMaleVoice(lang) {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  const indian = voices.filter(v => /^en-IN|^hi-IN/i.test(v.lang));
  const maleHints = /male|ravi|prabhat|madhur|hemant|arjun/i;
  return indian.find(v => maleHints.test(v.name)) ||
    indian.find(v => /^en-IN/i.test(v.lang)) ||
    indian.find(v => /^hi-IN/i.test(v.lang)) ||
    voices.find(v => v.lang.toLowerCase().startsWith(lang.slice(0,2).toLowerCase())) || null;
}

function speak(text) {
  if (!$("speak").checked || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  const lang = $("language").value;
  const voice = chooseIndianMaleVoice(lang);
  utterance.lang = voice?.lang || lang;
  if (voice) utterance.voice = voice;
  utterance.rate = 0.94;
  utterance.pitch = 0.92;
  utterance.volume = 1;
  utterance.onerror = () => {
    $("voiceStatus").textContent = "Speech output failed. Check Windows installed voices.";
  };
  window.speechSynthesis.speak(utterance);
}

function connect() {
  if (!token) {
    $("state").textContent = "TOKEN REQUIRED";
    $("subhead").textContent = "Refresh and enter the pairing token from your private .env file.";
    return;
  }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/assistant?token=${encodeURIComponent(token)}`);
  ws.onopen = () => {
    $("state").textContent = "ONLINE";
    $("core").textContent = "Connected";
    $("headline").textContent = "AUREX is online.";
  };
  ws.onclose = (event) => {
    sending = false;
    $("send").disabled = false;
    $("state").textContent = event.code === 1008 ? "AUTH FAILED" : "OFFLINE";
    $("core").textContent = "Disconnected";
    if (event.code !== 1008) reconnectTimer = setTimeout(connect, 3000);
  };
  ws.onerror = () => { $("subhead").textContent = "Connection issue. Check the AUREX server."; };
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "assistant") {
      if (data.kind === "reply") {
        sending = false;
        $("send").disabled = false;
        if (continuousWanted) {
          window.setTimeout(() => {
            if (continuousWanted && !recognition) startVoiceOnce();
          }, 500);
        }
      }
      add(data.text, "bot");
      if (data.kind !== "greeting") speak(data.text);
      $("subhead").textContent = "Conversation active.";
    } else if (data.type === "device_event") {
      add("Device event: " + data.text, "system");
      $("subhead").textContent = "ESP32 button event received.";
      startVoiceOnce();
    }
  };
}

function send() {
  const text = $("message").value.trim();
  if (!text || !ws || ws.readyState !== WebSocket.OPEN || sending) return;
  const now = Date.now();
  if (text === lastSubmitted && now - lastSubmittedAt < 1800) return;
  sending = true;
  lastSubmitted = text;
  lastSubmittedAt = now;
  const id = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(now) + Math.random();
  add(text, "user");
  ws.send(JSON.stringify({type: "chat", id, text}));
  $("message").value = "";
  $("send").disabled = true;
  // The protocol is sequential; unlock after a response or a safety timeout.
  window.setTimeout(() => { sending = false; $("send").disabled = false; }, 120000);
}
$("send").addEventListener("click", send);
$("message").addEventListener("keydown", (event) => {
  if (event.key === "Enter") { event.preventDefault(); send(); }
});

function stopRecognition() {
  manuallyStopped = true;
  continuousWanted = false;
  if (recognition) {
    const old = recognition;
    recognition = null;
    try { old.abort(); } catch (_) {}
  }
  $("mic").classList.remove("active");
  $("voiceStatus").textContent = "Voice input stopped.";
}

function startVoiceOnce() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    $("voiceStatus").textContent = "Speech recognition unavailable. Use Chrome/Edge or type your message.";
    return;
  }
  if (recognition) return;

  manuallyStopped = false;
  const instance = new SpeechRecognition();
  recognition = instance;
  instance.lang = $("language").value;
  instance.continuous = false;
  instance.interimResults = true;
  instance.maxAlternatives = 3;
  const finalParts = new Map();
  let ended = false;

  instance.onstart = () => {
    $("mic").classList.add("active");
    $("voiceStatus").textContent = "Listening… poori baat boliye. I will send it when you pause.";
  };
  instance.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      const transcript = (result[0]?.transcript || "").trim();
      if (!transcript) continue;
      if (result.isFinal) finalParts.set(i, transcript);
      else interim += transcript;
    }
    const committed = [...finalParts.entries()].sort((a,b) => a[0]-b[0]).map(x => x[1]).join(" ").trim();
    $("message").value = [committed, interim].filter(Boolean).join(" ");
    $("voiceStatus").textContent = interim ? "Hearing you… (not sent yet)" : "Speech captured. Complete your sentence before pausing.";
  };
  instance.onerror = (event) => {
    const ignorable = ["aborted", "no-speech"].includes(event.error);
    $("voiceStatus").textContent = ignorable
      ? (event.error === "no-speech" ? "No speech detected. Press the mic and try again." : "Listening stopped.")
      : "Microphone issue: " + event.error + ". Check browser and Windows microphone permissions.";
  };
  instance.onend = () => {
    if (ended) return;
    ended = true;
    $("mic").classList.remove("active");
    if (recognition === instance) recognition = null;
    if (manuallyStopped) return;
    const cleaned = [...finalParts.entries()].sort((a,b) => a[0]-b[0]).map(x => x[1]).join(" ").replace(/\\s+/g, " ").trim();
    if (cleaned && !sending) {
      $("message").value = cleaned;
      $("voiceStatus").textContent = "Sending one complete message…";
      send();
    } else if (!cleaned) {
      $("message").value = "";
      if (continuousWanted) {
        $("voiceStatus").textContent = "No clear speech detected. Listening again…";
        window.setTimeout(() => {
          if (continuousWanted && !recognition && !sending) startVoiceOnce();
        }, 1200);
      } else {
        $("voiceStatus").textContent = "No clear speech detected. Try again or type your message.";
      }
    }
  };
  try { instance.start(); }
  catch (error) {
    if (recognition === instance) recognition = null;
    $("mic").classList.remove("active");
    $("voiceStatus").textContent = "Could not start microphone: " + error.name;
  }
}
$("mic").addEventListener("click", () => {
  if (recognition) { stopRecognition(); return; }
  continuousWanted = false;
  startVoiceOnce();
});
$("continuous").addEventListener("change", (event) => {
  continuousWanted = event.target.checked;
  if (continuousWanted) startVoiceOnce();
  else stopRecognition();
});
if ("speechSynthesis" in window) window.speechSynthesis.onvoiceschanged = () => {};

async function refreshStatus() {
  try {
    const response = await fetch("/api/status", {cache: "no-store"});
    const data = await response.json();
    $("esp").textContent = data.devices.length ? data.devices.join(", ") : "Not connected";
    $("clock").textContent = new Date(data.time).toLocaleTimeString("en-IN", {timeZone: "Asia/Kolkata"});
  } catch (_) {}
}
setInterval(refreshStatus, 4000);
refreshStatus();
connect();


const learnButton = $("learnButton");
if (learnButton) learnButton.addEventListener("click", async () => {
  const query = $("learnTopic").value.trim();
  if (!query) { $("learnStatus").textContent = "Enter a topic first."; return; }
  learnButton.disabled = true; $("learnStatus").textContent = "Researching sources and building knowledge…";
  try {
    const response = await fetch("/api/learn", {method:"POST", headers:{"Content-Type":"application/json","X-AUREX-Token":token}, body:JSON.stringify({query,domain:$("learnDomain").value})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Research request failed");
    $("learnStatus").textContent = `Saved ${data.saved} source(s). Skipped ${data.skipped}. ${data.errors.length ? "Some sources failed." : "Research complete."}`;
    if (data.sources?.length) add("I have added research notes on " + query + ". Sources: " + data.sources.map(x=>x.title+" — "+x.url).join(" | "), "system");
    $("learnTopic").value = "";
  } catch (e) { $("learnStatus").textContent = "Research error: " + e.message; }
  finally { learnButton.disabled = false; }
});
