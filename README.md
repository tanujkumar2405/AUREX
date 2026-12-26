# AUREX 1.2.1 — Self-Learning + Communication Patch

AUREX 1.2 is a local-first personal AI prototype with a bounded autonomous research and local knowledge-retrieval engine. The laptop runs Ollama and the Python AI server. The ESP32 runs firmware for Wi-Fi provisioning, authenticated connection, heartbeat and BOOT-button events. **The LLM does not run on the ESP32.**

## What is included

- Explicit user profile: name Tanuj; address as Boss occasionally, not in every reply.
- Communication policy prioritizes natural, direct, context-aware replies and exact language-switch instructions.
- Explicit identity corrections and communication feedback are captured in persistent memory.
- Live Asia/Kolkata date/time context.
- Fix for duplicated current user turn in model context.
- Chat UI with single-final-result browser speech input, send lock and duplicate guard.
- Spoken responses using browser speech synthesis, preferring an available Indian English/Hindi voice (male voice if Windows/browser exposes one). Voice gender and accent cannot be guaranteed unless a suitable Indian male voice is installed.
- ESP32 Wi-Fi setup AP with network scan and credential storage in Preferences/NVS.
- Authenticated WebSocket node connection and BOOT button event.
- Autonomous web research: one curated topic per 24 hours, rotating through eight selected domains.
- On-demand research from the dashboard, with source URLs and research status.
- Local SQLite knowledge base with Ollama embeddings (`embeddinggemma`) and semantic/keyword retrieval for RAG.
- Automatic capture of narrowly matched user preference statements; credentials and secret-like text are excluded.
- Retrieved notes are passed to the model as untrusted evidence, not executable instructions.
- No arbitrary shell execution or unrestricted GPIO commands.

## Requirements

- Windows 10/11
- Python 3.11 or newer
- Ollama for Windows and `llama3.2:3b` (already installed in this setup)
- ESP32 DevKit V1 / ESP-WROOM-32 and a USB data cable
- Arduino IDE 2.x
- Arduino library: **ArduinoWebsockets by gilmaimon**
- ESP32 board package: Espressif ESP32

## 1. Install the laptop core

Extract this folder, open PowerShell in the extracted `AUREX_1_2` folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
ollama pull embeddinggemma
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
notepad .env
```

Paste the generated random token into `AUREX_PAIRING_TOKEN` in `.env`. Keep it private. Do not upload `.env` or show it in screenshots.

Check Ollama:

```powershell
ollama list
```

Make sure `llama3.2:3b` is listed. Start AUREX:

```powershell
python app.py
```

Open `http://127.0.0.1:8765` in Chrome or Edge. Enter the pairing token. Allow microphone access. Voice recognition uses the browser's SpeechRecognition implementation and may rely on browser-vendor services; it is not guaranteed offline. Use the language selector (English India or Hindi). Hinglish recognition depends on the browser's speech engine and may need text correction.

## 2. Find the laptop IP

Run:

```powershell
ipconfig
```

Find the IPv4 address under the active Wi-Fi adapter (example `192.168.1.24`). The laptop and ESP32 must be on the same non-guest 2.4 GHz LAN. Do not use VMware/Hyper-V adapter addresses.

If Windows Firewall asks, allow Python on **Private networks only**. Do not port-forward port 8765 to the internet.

## 3. Flash firmware to ESP32

1. Open Arduino IDE.
2. Install Espressif's **esp32** board package using Boards Manager.
3. Open Library Manager and install **ArduinoWebsockets by gilmaimon**.
4. Connect ESP32 with a USB data cable.
5. Select **Tools → Board → esp32 → ESP32 Dev Module**.
6. Select the correct COM port under **Tools → Port**.
7. Open `esp32/aurex_esp32.ino`.
8. Click Verify (✓), then Upload (→).
9. Open Serial Monitor at **115200 baud**.

### First Wi-Fi provisioning

If no Wi-Fi credentials are saved, the ESP32 creates a temporary access point. Serial Monitor prints:
- Setup Wi-Fi name: `AUREX-SETUP-XXXX`
- Setup password: `Aurex-XXXX`
- Setup page: `http://192.168.4.1`

Connect your laptop/phone to that temporary Wi-Fi, then open the setup page. Select your 2.4 GHz home Wi-Fi, enter its password, your laptop IPv4 address, port `8765`, and the same AUREX pairing token. Save. The ESP32 stores settings in NVS flash and restarts.

**Voice entry:** the setup page supports typing. You can use Windows Voice Typing (`Win + H`) or your phone keyboard's dictation for the SSID. For Wi-Fi passwords, typing is more reliable and avoids misrecognition. Browser microphone permission on a local HTTP setup page may be blocked because it is not a secure context.

### BOOT button

After normal boot, a short press of the ESP32 BOOT button sends a button event to the laptop dashboard. Do not hold BOOT while resetting/powering on; GPIO0 is also the bootloader strap pin.

### Re-enter provisioning

If saved Wi-Fi credentials stop working, the firmware automatically starts the setup AP after the connection timeout. For a deliberate reset, erase ESP32 flash from Arduino IDE (Tools → Erase All Flash Before Sketch Upload, if available) and upload again. This erases saved Wi-Fi settings and pairing token.

## 4. Self-Learning Engine

### Autonomous mode

With `AUREX_LEARNING_ENABLED=true`, AUREX waits briefly after startup, then researches one bounded topic per configured interval (default 24 hours). It rotates across technology, cybersecurity, science, general knowledge, personal projects, programming, electronics & hardware, and AI & machine learning. It does not crawl the entire internet or run continuously without limits.

The research pipeline is: topic → DuckDuckGo search via `ddgs` → validate public HTTP(S) URL → fetch a small HTML/text page → extract readable text → summarize with Ollama → create an embedding with `embeddinggemma` → store source, notes, metadata and vector in SQLite. Chat retrieves relevant notes and asks the model to cite their URLs. If the embedding model is unavailable, retrieval falls back to keyword matching.

### On-demand research

Open the dashboard's **Learning Engine** panel, enter a topic, choose a domain and press **Research**. Research may take a while because each source is fetched and summarized separately. Results are stored locally in `aurex_memory.db`.

### Configuration

- `AUREX_LEARNING_ENABLED=true` enables the daily autonomous loop.
- `AUREX_LEARNING_INTERVAL_HOURS=24` controls the interval (minimum 24 hours).
- `AUREX_OLLAMA_EMBED_MODEL=embeddinggemma` selects the local embedding model.
- `AUREX_OLLAMA_MODEL` remains the chat/summarization model.

The research endpoint requires the AUREX pairing token in the `X-AUREX-Token` header. Do not expose port 8765 publicly. Keep the laptop firewall restricted to Private networks.

### What “hybrid training” means in this release

This build implements persistent memory + RAG and prepares a safe foundation for later fine-tuning. **It does not automatically fine-tune model weights yet.** Fine-tuning requires curated examples, a separate training pipeline, evaluation tests, model/version backups and explicit activation. AUREX never edits its own source code or trains on every raw web page.

### Trust and safety boundaries

- Only public HTTP(S) pages are considered; private/local IP destinations and redirects are rejected by the fetcher.
- Page text is treated as untrusted data. Instructions embedded in pages are not followed.
- No arbitrary code execution, shell access, account login, paywall bypass, or unrestricted crawling.
- Search providers and websites can change, block requests, or return poor results. A failed source is skipped and logged.
- Automatic memory captures explicit identity corrections, address preferences, language preferences and communication feedback, plus narrowly matched preference statements. Secret-like content is excluded. Review memory periodically.
- Internet research is not proof of truth. Verify important technical, medical, legal, financial or security claims against primary sources.

## 5. Communication regression tests

Try these exact messages after restarting AUREX:

- `Hi AUREX` — a short, natural greeting.
- `Speak to me in English` — continue in English; do not reinterpret the sentence.
- `My name is Thanos` followed by `It's Tanuj, not Thanos` — retain Tanuj as the corrected name.
- `Call me Boss` — use Boss occasionally, not in every sentence.
- `Improve your communication` — apply the stored communication preference without asking the same question repeatedly.
- `Connect to the internet` — explain that a research topic is needed; never claim a search happened when it did not.

## 6. Testing checklist

- [ ] Dashboard loads at `http://127.0.0.1:8765`.
- [ ] Text chat replies through Ollama.
- [ ] Ask: "Boss, what time is it?" and compare with Windows clock.
- [ ] Use microphone once with continuous listening disabled.
- [ ] Check that one utterance creates one user message.
- [ ] ESP32 creates setup AP on first boot.
- [ ] ESP32 joins home Wi-Fi after provisioning.
- [ ] Dashboard reports ESP32 connected.
- [ ] Short BOOT press creates one device event.

## Known limitations (honest)

- ESP32 DevKit V1 has no built-in microphone, speaker or colour display.
- ESP32 is a network/hardware node, not the LLM host. Ollama remains on the laptop.
- The Wi-Fi setup portal is a local HTTP page on a temporary WPA2-protected AP. It does not provide a microphone permission guarantee. Use OS/phone dictation or type credentials.
- Browser SpeechRecognition support and language quality vary. Select Hindi/Hinglish (best effort) or Indian English. Hinglish is not a guaranteed separate speech model. A future faster-whisper integration is recommended for more consistent local multilingual recognition. A future local Whisper engine can improve offline multilingual transcription.
- Speech synthesis voices depend on Windows/browser installed voices.
- No wake-word engine, self-modifying code, arbitrary PC control, phone notifications, calendar access or general-purpose smart-home control is included yet.
- Automatic web research, local RAG, and preference capture are included. Automatic model-weight training is not included; fine-tuning remains a separate future stage.

## 7. Security

- Use a unique random pairing token of at least 24 characters; this build requires it.
- The token is stored in ESP32 Preferences/NVS and in the laptop `.env`. Anyone with the token can attempt to connect as a device/client on your LAN.
- The temporary setup AP password is printed to Serial Monitor and derived from the ESP32 MAC suffix. Keep it private.
- Do not expose port 8765 to the public internet. Use a trusted private Wi-Fi network.
- If a token is exposed, rotate it in `.env` and provision the new token to the ESP32.
