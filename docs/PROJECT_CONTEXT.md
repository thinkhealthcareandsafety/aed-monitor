# AED Monitor: full project context (for another AI, Cursor, or a new developer)

Read this file first. It explains what the product is, how it works end to end, what exists in the code, what the hardware is, what works today, what is broken or unfinished, and how the owner likes to work. Last updated 2026-11-20 (software version 4.6.0). Keep it updated in the same commit as any change that makes it wrong.

Never put passwords, tokens, API keys, phone numbers, tailnet names or IP addresses into this repository. `aedmon_config.json` and `data/` are git-ignored on purpose.

---

## 1. What the product is

A small box that watches an AED cabinet and tells people when the AED is not ready.

- The AED is a **Defibtech Lifeline (DDU-100)**. It shows its health with the **ASI status LED** on top and with beeps.
- A **Raspberry Pi** with a camera watches that LED. A microphone listens for the AED's warning chirps. A web dashboard shows the state. Alerts go out by Telegram, WhatsApp, email, webhook.
- Planned: a door sensor, an emergency call button (hold to press, calls the company's own team over VoIP), pads and battery expiry reminders (done), a central system for many cabinets (not built).
- Owner: Sumit, Think Health Care and Safety (India). The owner is a beginner and runs every command on the Pi or laptop by hand, so instructions must be short and exact (see section 12).

### How the Defibtech AED signals "needs attention" (from Defibtech engineering, 2026-11)
- Whenever it needs attention it gives one indication every 5 s until the condition is cleared. An indication is a red **double blink** of the ASI LED (the top LED only; the front lights are not part of it).
- Every 30 minutes a **chirp window** of about 60 s runs: 6 chirps 10 s apart, with red double blinks between them. After the window the double blinks continue every 5 s for 30 minutes. A full cycle is about 31 minutes.
- The signal does not say whether the pads, the battery or a self-test caused it.
- Healthy ("Ready") is a short green flash about every 5 s (measured on the real unit).
- Measured chirp: rises from about 2100 to 2760 Hz in 0.1 to 0.15 s.

---

## 2. Repository map

GitHub: `thinkhealthcareandsafety/aed-monitor` (private), branch `main`. Work is committed straight to `main`. A stop hook in the Claude Code session demands that every change is committed and pushed.

| Path | What it is |
|---|---|
| `aedmon.py` (about 3,550 lines) | The whole monitor and the web server (Python standard library, plus Pillow, optional numpy). Version in `VERSION`. |
| `dashboard.html` | Dashboard markup only. Loads `ui/app.css` and 10 scripts from `ui/js/`. |
| `ui/app.css`, `ui/js/*.js` | Dashboard styles and modules (core, overview, charts, camera, trends, system, events, snapshots, settings, boot). Classic scripts sharing one global scope, `"use strict"` in each. Served by the `/ui/` route (only `.css` and `.js`, path whitelist). |
| `aed_setup.py` | Wi-Fi setup mode (hotspot `AED-Setup`) for a Pi with no network. |
| `beepcal.py` | Calibration tool: records the AED chirp and proposes detector settings. `--device`, `--write`, `--file`. |
| `beepwatch.py` | Live microphone watch: a line every 10 s, every sound event with a BEEP / not-a-beep verdict and the reason, gaps and rhythm check; `--report` and `--min-rms` to re-judge saved events. Built on branch `dashboard-industry-ready`, merged into `main` in 4.6.0. |
| `beepreport.py` | Reads the beep log, groups beeps into bursts, estimates missed beeps. |
| `camtest.py` | Standalone live camera test with a control panel (MJPEG over HTTP). |
| `install-pi.sh` | One-time Pi setup: packages, systemd drop-ins from `pi-files/`, CPU limit by core count, Wi-Fi watchdog, monitor service, setup mode. Options `--power-guard`, `--hardware-watchdog`, `--no-apt`, `--dry-run`. |
| `backup.sh`, `restore.sh` | Backup of everything not in GitHub (settings, database, snapshots, Wi-Fi, boot config) and restore on a new Pi. `install-pi.sh --daily-backup` adds a nightly timer. |
| `provision/`, `tests/test_firstboot.sh` | Automatic new-Pi kit: `kit/user-data` + `kit/network-config` (cloud-init), `kit/aed-kit/aed-firstboot.sh` (names the Pi `aed-<serial6>`, downloads the program with a read-only deploy key, runs `install-pi.sh`, joins Tailscale, strips secrets, writes `STATUS.txt`, reboots), `aed-provision.json`, Windows helper `aed-kit.ps1`. Logic tested (31 checks); full flow and the PowerShell script not yet run on hardware. |
| `secure-access.sh` | `on` / `off` / `status`: serve the dashboard only through Tailscale HTTPS (sets `web.host` to `127.0.0.1`). |
| `pi-files/` | Pi-only system files (service drop-ins `priority.conf`, `network-first.conf`, journald, Wi-Fi watchdog service and timer, hardware watchdog config). |
| `aedmon_config.example.json` | Setting names without secrets. |
| `README.md`, `COMMANDS.md` | User docs. `COMMANDS.md` lists every command and where it runs. |
| `docs/GETTING_STARTED.md` (and `.pdf`) | Step by step for a new teammate: access, Tailscale, SSH login, dashboard, daily commands, fixes. Passwords are deliberately NOT in it. |
| `docs/HANDOVER.md` (and `.pdf`) | Plain-language handover for the software team: goal, what exists, what is missing, tasks to connect 100+ cabinets |
| `CHANGELOG.md`, `docs/` | Changelog; decisions, roadmap, hardware, Defibtech signals, central-system design, security, and this file. Wiring pictures in `docs/img/`. |

Git-ignored runtime files: `aedmon_config.json` (settings and secrets, mode 0600), `data/` (SQLite database `aedmon.db`, `snapshots/`, logs, `dashboard.json`, `dashboard.state`, `expiry_state.json`), `run.log`.

---

## 3. Hardware

### Current (bench)
| Part | State |
|---|---|
| Raspberry Pi **3B+** (1 GB), Raspberry Pi OS, host name `aedpi` | Running. The old **Pi Zero W** is retired; both were called `aedpi` and the 3B+ came up with the Zero W's settings, data and Tailscale identity (probably the same SD card). Only one Pi may be switched on with that Tailscale identity. |
| Camera: Raspberry Pi camera, **OV5647** (5 MP) | The Zero W cable has the narrow 22-pin end and did not fit; the standard 15-pin to 15-pin ribbon is now fitted (owner report, 2026-11-24). |
| Microphone: **INMP441** I2S MEMS (two units, one connected, soldered) | **Working.** Overlay `dtoverlay=googlevoicehat-soundcard` and `dtparam=i2s=on` in `/boot/firmware/config.txt`. Card `sndrpigooglevoi`. Setting `audio.device = plughw:CARD=sndrpigooglevoi,DEV=0`. Left channel only (L/R tied to GND), so the right channel is always 0. |
| USB microphone (C-Media) | Works, unplugged; fallback. Card numbers change, so always address cards by name. |
| Push button R13-507 | Wired to GPIO27 and GND (test pending, no software yet). |

### Wiring on the 40-pin header (physical pin numbers)
- Pin 1 is the bottom row, left end (SD-card end); even pins are the top row (outer edge).
- INMP441: VDD pin 1 (3.3 V only), GND pin 34, L/R to GND, SCK pin 12 (GPIO18), WS pin 35 (GPIO19), SD pin 38 (GPIO20). The speaker amplifier later shares pins 12 and 35 and uses pin 40 (GPIO21) for its data.
- Door sensor (built, 4.4.0): normally-closed magnetic reed contact between pin 11 (GPIO17) and pin 9 (GND). Closed = door shut = reads 0.
- Call button: pin 13 (GPIO27) and pin 14 (GND).
- Speaker amplifier (planned): MAX98357A with a 4 to 8 ohm speaker of about 3 W.
- Diagrams: `docs/img/` (`cabinet_layout.png`, `inmp441_wiring_pi3bplus.png`, `door_sensor_wiring.png`, `button_wiring.png`, `max98357a_wiring_pi3bplus.png`).

### Decisions already taken (details in `docs/decisions.md`)
No 4G module for now (2G boards rejected; if added later a 4G Cat-1 module, data and SMS only). Camera stays fixed (no pan-tilt); a Camera Module 3 Wide is a possible upgrade. The call button never dials an emergency number (999, 112, 108, 994 are refused); it calls the company's own team over VoIP (baresip).

---

## 4. How the monitor works (inside `aedmon.py`)

Main class `Monitor` (about line 1133). It runs several threads and a 1 Hz tick loop.

### 4.1 Camera and flash detection
1. `rpicam-vid` streams frames (`yuv` format, 640x480, 25 fps, flipped 180 degrees, EV -1). The ASI flash lasts only about 50 ms, hence 25 fps.
2. A region of interest `detection.roi` (box around the LED) is analysed per frame by `pixel_colour()`: a pixel is red or green if its colour strength is at least `min_sat` and its brightness at least `min_bright`. A flash is a jump of at least `flash_delta` with at least `min_frac` of the box lit.
3. Flashes are collected in `self.flashes` as (time, colour). `period_of()` measures the interval between indications; two flashes under 1.5 s apart (a double blink) count as one.
4. `_evaluate()` turns that into a status (see 4.3). A new status must hold for `confirm_seconds` (20 s) before it changes.
5. Auto-find (`FINDING`) searches the picture for the flashing window; `auto_refind` searches again if the light is lost.

### 4.2 Sound and beep detection
A thread runs `arecord -q -D <audio.device> -f S16_LE -r 8000 -c 1 -t raw`. With numpy: 50 ms windows, hop 25 ms, FFT band energy between `freq_min` and `freq_max`, compared with a learned noise background.
- A chirp candidate needs: spectral peak ratio >= 0.7 x `snr`, loudness >= `loud_x` x noise floor, **and loudness >= `min_rms`** (absolute minimum, added 2026-11-18 because the very quiet INMP441 produced false beeps of loudness 4 to 16).
- `_log_beep` accepts it only if length <= `max_len`, the pitch rises by at least `sweep` Hz, and over at least 3 frames the pitch rises steadily (rejects clicks).
- `BeepRhythm` and `SoundRing` re-scan the recent audio where the beat says a beep is due ("rhythm") or look back for earlier beeps of a series ("backfill"). Stored in table `beeplog` with a `kind`: `strict`, `rhythm`, `backfill`.
- `beeps_in(now, 120)` counts beeps in 2 minutes; `audio.beeps_for_alert` (default 2) of them gives status `BEEPING`.
- `chirp_windows()` groups beeps (gap above 300 s starts a new window). State exposes `audio.window` = `{count, of: 6, ago, windows}`. `_chirp_check()` raises the notice `nochirp` when the light says Attention but no chirp window came for 40 minutes.

### 4.3 Statuses (`STATUS` dict, level in brackets)
`STARTING` (info), `FINDING` (info), `NO_ROI` (warning), `READY` (ok), `ATTENTION` (critical), `SERVICE` (critical), `IN_USE` (critical), `DARK` (critical), `IRREGULAR` (warning), `UNCLEAR` (warning), `OVEREXPOSED` (warning), `BEEPING` (critical), `CAMERA_ERROR` (critical). Priority order is in `_evaluate()`: camera error, no ROI, steady red = SERVICE, two or more red flashes = ATTENTION, beeps = BEEPING, steady green = IN_USE, overexposed, green flashes = READY or IRREGULAR, and so on.

### 4.4 Notices (banners, separate from statuses)
`set_notice(key, level, title, detail, alert=True)` / `clear_notice(key)`. Examples: `camstuck`, `mic`, `slow`, `view`, `nochirp`, expiry notices. A notice raised with `alert=True` is also sent through the alert channels.

### 4.5 Expiry calendar
`site.pads_expiry` and `site.battery_expiry` (YYYY-MM-DD) are entered by hand (the AED never reports them). `expiry_info()` gives days left and a level. `_expiry_check()` runs hourly and sends reminders at 90, 60, 30, 14, 7 days and on the day (state in `data/expiry_state.json`). Shown on the Overview "Pads & battery" check card.

### 4.6 Alerts (`class Alerter`)
Queue plus a worker thread with retries (5, 30, 120, 600 s). Channels: Telegram bot, WhatsApp (the code calls the CallMeBot API; the owner has also looked at the Anantya AI WhatsApp service, so confirm which provider is live before changing this), email (SMTP), webhook (JSON POST), plus a dead-man's switch `alerts.ping_url` called every 5 minutes (healthchecks.io style). Rules: `min_level`, `repeat_hours`, `send_recovery`, `heartbeat_hour` (daily "still running"), `max_per_hour` flood limit. Results are kept in `Alerter.results` (shown on the Events page, "Alert delivery").

### 4.7 Storage (`class Store`, SQLite `data/aedmon.db`)
Tables: `events` (status changes and notices, with snapshot file name), `minutes` (per-minute status counts for trends), `sysmin` (per-minute CPU, memory, temperature, Wi-Fi, fps), `beeplog` (time, duration, frequency, loudness, ratio, gap, kind). A snapshot JPEG is saved on every status change in `data/snapshots/`. Retention: `storage.retention_days` (90), `storage.max_snapshots` (300).

### 4.8 System health (`SysProbe`, `health_checks()`)
CPU, load, memory, temperature, throttling flags (`vcgencmd get_throttled`), disk, Wi-Fi signal, service states, clock sync, camera and process stats. 12 device-health tiles on the Overview page and a System page.

### 4.9 Updates (`class Updater`)
`git pull` based, with "check", "apply" and "undo". After an update the new version must run fine for 90 s or it is rolled back.

### 4.10 Reliability
`aed-monitor.service` is `Type=notify` with `WatchdogSec=90` (software watchdog), `Restart=always`, `Nice=10`, `CPUQuota` set by `install-pi.sh` from the core count (1 core 70%, 4 cores 250%). `network-first.conf` waits up to 3 minutes for Wi-Fi, Ethernet or 4G, then 30 s more, so a restart takes 1 to 2 minutes (`systemctl restart` blocks that long). A Wi-Fi watchdog timer exists. A hardware watchdog is not yet enabled.

---

## 5. Web server, API and login

Standard-library `ThreadingHTTPServer` inside `aedmon.py` (`make_handler`). HTTP Basic auth: **any user name plus the dashboard password** (`web.password`, generated randomly on first start). `AuthGuard` locks an address for 5 minutes after 10 wrong passwords. All POST requests need the header `X-AED: 1` (CSRF protection). Responses carry a strict Content-Security-Policy (`script-src 'self'`, no inline scripts), `X-Content-Type-Options: nosniff`, no framing.

**On-demand dashboard:** with `web.on_demand = true` (the default) the web server is off until `python3 aedmon.py --dashboard [N|always|off]` runs (default 30 minutes). `WebControl` opens and closes the server; `data/dashboard.json` is the command file, `data/dashboard.state` the answer.

**Secure access:** `./secure-access.sh on` makes the server listen only on `127.0.0.1` and publishes it through `tailscale serve --https=443`, so the dashboard is reachable only at `https://<pi-name>.<tailnet>.ts.net/` from devices on the tailnet. `off` restores plain HTTP on the whole network. `--dashboard` prints the https address when this is on.

GET: `/`, `/ui/*`, `/api/state`, `/api/config` (secrets shown as `__set__`), `/api/meta` (status table, setting ranges, defaults), `/api/events`, `/api/beeps`, `/api/beeps.csv`, `/api/history`, `/api/trends`, `/api/system`, `/api/diagnostics`, `/api/snapshots`, `/snapshot.jpg`, `/stream.mjpg`, `/api/update/info`, `/healthz`.
POST: `/api/config`, `/api/roi`, `/api/find`, `/api/zoom`, `/api/rebase`, `/api/restart`, `/api/dashboard/off`, `/api/dashboard/keep`, `/api/test-alert`, `/api/update/*`.

---

## 6. Dashboard (UI)

Eight pages (4.7.0, operations-console layout): Overview, **Cabinets** (fleet list, one row today), Events, **Calls** (call list and call log; the button itself is not connected yet), Trends, Snapshots, System, Settings. Chrome: a cabinet switcher and fleet counts (Ready, Attention, Offline) in the top bar, a grouped left menu that collapses to icons (bottom bar with a "More" sheet on phones), camera tools as a toolbar. Files added: `ui/js/cabinets.js`, `ui/js/calls.js`. (4.4.0 to 4.6.0 added a Camera status card, a summary strip, report export as print/PDF and CSV, and a "What to expect next" card with a forecast of the next flash, chirp and daily check). Left navigation (tabs row on phones), top bar with logo, cabinet name and location, Live or Offline pill, the session timer ("Dashboard switches off in N min", "Keep on"), theme control (auto, dark, light). Overview: status hero with "Verified N s ago" and 24 h and 7 d readiness, notices, four check cards (status light, beeps, pads and battery, cabinet), setup checklist (hidden when complete), device-health tiles with sparklines, tools, live camera with box editor and a 60 s strip, cabinet details, events. Settings has sub-sections (Cabinet, Camera, Detection, Sound, Alert rules, Alert channels, Dashboard and storage, Software, Display).

Quality bar met on 2026-11-14 and again on 2026-11-24 (new console layout): WCAG 2.x AA checked with axe-core across all pages, light and dark, desktop, tablet and phone: **0 violations**. Status is never shown by colour alone. Every page has loading, error ("Try again") and offline states (`pageLoading`, `pageOK`, `pageFail` in `ui/js/core.js`). Theme tokens are CSS variables (`--ok`, `--warning`, `--critical`, `--info`, plus AA-safe strong and text variants). The browser check is saved as `tests/ui_check.js` (its header says how to run it against `--demo`). The `call` settings (`call.enabled`, `call.ring_seconds`, `call.list`) are cleaned by `callmgr.py` on every save: emergency and short numbers are dropped.

---

## 7. Configuration

Settings live in `aedmon_config.json` (merged over `DEFAULT_CONFIG` in `aedmon.py`, validated against `RANGES`). Groups: `site` (name, location, AED model, serial, installed, last service, contact, pads and battery expiry), `camera`, `detection`, `audio`, `alerts` (telegram, whatsapp, email, webhook), `web`, `storage`. Secrets (`token`, `apikey`, `password`) are masked in the API and never committed.

Current Pi settings worth knowing (not secrets): `audio.enabled` true, `audio.device` `plughw:CARD=sndrpigooglevoi,DEV=0`, `audio.min_rms` 30 before calibration (the calibrated value was not reported; check `aedmon_config.json`), `web.host` `127.0.0.1` (secure access on), `web.on_demand` true.

---

## 8. Operations (on the Pi)

- Dashboard on: `cd ~/aed-monitor && python3 aedmon.py --dashboard 60`.
- Update: `cd ~/aed-monitor && git pull && sudo systemctl restart aed-monitor`.
- Status: `systemctl is-active aed-monitor`; logs: `journalctl -u aed-monitor --since "-60min" --no-pager`.
- Microphone test (the monitor must be stopped first, it holds the device):
  `sudo systemctl stop aed-monitor; arecord -D hw:CARD=sndrpigooglevoi,DEV=0 -f S32_LE -r 48000 -c 2 -d 3 /tmp/t.wav`, check the peak of the left channel (millions or more = working), then `sudo systemctl start aed-monitor`.
- Pin check: `pinctrl get 12,19,20,21` (I2S pins should show `PCM_*`).
- Backup (before moving a Pi): copy `aedmon_config.json`, a consistent copy of `data/aedmon.db` (sqlite backup), `data/snapshots/`, the Wi-Fi `.nmconnection` file.
- Backup: `./backup.sh` (file in `~/aed-backups`; copy it off the Pi); restore: `./restore.sh <file>.tgz`.
- New Pi: `./install-pi.sh --i2s-mic --daily-backup` (in the foreground; if the SSH window drops, run it again, it is safe to repeat), then reboot (I2S), restore, Tailscale, `./secure-access.sh on`.
- Full command list: `COMMANDS.md`.

---

## 9. Current status (2026-11-20)

Working: monitor running on the 3B+ (booted from a USB pen drive after the SD card died; this Pi is `aedpi-1` in Tailscale because the old `aedpi` entry still exists and should be removed in the Tailscale admin page), door sensor (reed switch, 4.4.0 code merged into 4.6.0), dashboard reachable over Tailscale HTTPS, INMP441 microphone recording and detecting sound, alerts reaching WhatsApp, expiry tracking, new Defibtech handling (double blink, chirp window), docs on GitHub.

Broken or unfinished:
1. **Camera**: done. The 15-pin ribbon cable is fitted (owner report, 2026-11-24). Details of the LED box and Auto-find were not reported to the AI session; check the dashboard if unsure.
2. **Beep detector calibration for the INMP441: done** (owner report, 2026-11-24). Background: with the quiet microphone, false beeps of loudness 4 to 16 were logged; `audio.min_rms` was set to 30 as a stopgap and commit `ce3e186` added the absolute minimum to the numpy path. The final settings written by `beepcal.py --write` were not reported to the AI session.
3. **Button**: wired, `pinctrl` test not yet reported, no software.
4. **Door sensor: built in 4.4.0** (reed switch on GPIO17 and GND; `pinctrl` polling, debounce, events, left-open warning, Cabinet card, Settings section; switch tested on the bench, enable with `door.enabled`). **Speaker and amplifier, false-alarm button, maintenance log**: not built. **Call feature**: software built in 4.8.0 (`callmgr.py`, `baresip_ctl.py`, `callflow.py`, the button in `aedmon.py`, the Calls page); bench-tested to ringing and answering with a free Linphone account; sound in calls, microphone sharing, baresip as a service and a provider for real phone numbers are still open, see `docs/calls.md`.
5. **Storage failure on 2026-11-19:** the SD card of the 3B+ died (no boot on a 3B+ or a Zero W; only its boot partition could be read). The Pi was rebuilt on a USB pen drive (Pi 3B+ can boot from USB; Raspberry Pi OS Lite 32-bit, Debian 13). The settings and history were not backed up off the Pi, which is why `backup.sh` and `restore.sh` now exist. For the cabinet use a high-endurance SD card or a USB SSD, and keep backups on the laptop.
6. A notice may repeat in the log every 2 s (the `mic` notice flapped between set and cleared). Worth fixing.
6. `loud_x` and `min_rms` logic for different microphones needs a per-microphone calibration step documented.

---

## 10. Roadmap and open questions

See `docs/roadmap.md`. In short: soak test (2 weeks), hardware reliability (hardware watchdog, endurance SD card, heat), central fleet system (heartbeats over HTTPS with per-device keys, PostgreSQL or SQLite, fleet page, offline alert, expiry and maintenance, users and roles, audit log, staged updates; design in `docs/central-system.md`), call button and call list, door sensor code, alert escalation, automated tests in the repo, installation guide, privacy and legal review (India and Malaysia).

Open questions for the owner: who answers the emergency-button calls, which WhatsApp provider is live, where the data for the central system is hosted, and whether the AED is currently chirping (it only chirps while its light says it needs attention).

---

## 11. Security summary

In place: password login with constant-time check and a lock-out, CSRF header, CSP with no inline scripts, whitelist for static files, escaped output, secrets masked, config mode 0600, service as a normal user with `NoNewPrivileges`, Tailscale plus HTTPS script. To add: signed updates and two-factor login on GitHub, separate user accounts and audit log, Pi hardening (default password, SSH keys only, firewall), encrypted secrets, camera privacy policy. See `docs/security.md`.

---

## 12. How to work with the owner (rules)

- The owner is a beginner. **Give one step at a time and wait for the reply.** Always say **where a command runs**: on the Pi (prompt `sumit@aedpi`) or in Windows PowerShell (`PS C:\Users\THINK CENTRE>`). Pasted output often shows the wrong window; check the prompt.
- Keep answers short and practical. Do not create files, PDFs or Word documents unless asked.
- **Never commit secrets** (passwords, keys, tokens, phone numbers).
- **Never run `sudo poweroff` or `halt` on a Pi remotely**; use `sudo reboot`. (Shutting down is only fine when the owner is standing at the Pi and says so.)
- Use single-line commands; long multi-line pastes get mangled by the terminal pager.
- When asked "what if", answer honestly, recommend one option, offer to build it.
- Never test anything with 112, 999, 108 or 994. The call button must never dial an emergency number.
- The AI session that builds this runs in the cloud and **cannot reach the Pi**; it can only edit the repository. Everything on the Pi is done by the owner running commands the AI gives.
- Commit and push every change with a clear message; update `CHANGELOG.md` and the docs in the same commit.
- Do not invent facts about hardware or specs; say when something is unverified. Past mistakes to avoid: reverting a calibration without confirming which one the owner meant; trusting a photo to count header pins (ask for a clearer photo or a test instead).
