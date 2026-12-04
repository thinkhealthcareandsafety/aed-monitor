# AED Cabinet Monitor: Handover Guide for the Software Team

Think Health Care and Safety. Written 2026-11-20. Software version 4.6.0.

This guide is for the software team that will take our working prototype and make it **ready for 100 or more AED cabinets**. It uses simple words on purpose. It tells you what we want, what we have already built, what is not finished, and what we ask you to build next. For small technical details, the other files in `docs/` go deeper (see section 14).

---

## 1. In one minute

- An AED (a heart defibrillator) in a cabinet is useless if its battery is flat or its pads are out of date, and nobody notices.
- We built a small box (a Raspberry Pi with a camera and a microphone) that sits in the cabinet. It **watches the AED's status light, listens to its warning beeps, and tells people** by WhatsApp, Telegram, email or webhook when something is wrong. It also **reminds people before the pads and battery expire**.
- One box works well on its own and has a web page (a dashboard) to show its state.
- **What we do not have yet is the part that joins many boxes together.** Today every box is a separate island. For 100+ cabinets we need one central place where every box reports, where all cabinets are shown on one screen, and where a silent box raises an alarm.
- **That central part is your job.** The box software (the "edge") is mostly done and should be kept as it is, with small changes so it can talk to the centre.

---

## 2. The goal

**Make AED cabinets safe to rely on, at scale.** We want:
1. **Know within minutes** when an AED needs attention, with very few false alarms.
2. **Tell the right people**, on more than one channel, and prove the system itself is alive.
3. **Track pads and battery expiry** and maintenance, so nothing runs out unnoticed.
4. **One screen for all cabinets** (and a clear page for each one), for each company separately.
5. **Easy to install and support** hundreds of cabinets: a new cabinet should be live in under 30 minutes.
6. Later: a **hold-to-press button** that calls the company's own response team.

**What it is not:** it does not replace routine AED checks or the emergency number, it is not a medical device, and it never calls an emergency number by itself.

---

## 3. How one cabinet works today

```
 AED (status light + beeps)
     |  camera sees the light        microphone hears the beeps      door switch
     +-------------+------------------------+--------------------------+
                   |
        Raspberry Pi 3B+  running  aedmon.py   (Python)
         - decides the status (Ready, Needs attention, ...)
         - keeps a small local database (history)
         - serves a web dashboard
                   |
        sends alerts (WhatsApp / Telegram / email / webhook)
```

**What the box decides.** It reads two signals:
- **The light:** a Defibtech Lifeline AED shows a short **green** flash every ~5 seconds when healthy, and a red double blink every 5 seconds when it needs attention. The camera watches a small box around that light.
- **The sound:** when the AED needs attention it also chirps 6 times (10 seconds apart) in a 60-second window about every 30 minutes. The microphone listens for this chirp and checks that the pitch rises (about 2100 to 2760 Hz), so ordinary noise is ignored.

From these it shows one status: **Ready, AED needs attention, Service required, No status flash, AED beeping, Camera error** (and a few more). A new status must hold for ~20 seconds before it is accepted, to avoid false alarms.

**Other things it does:** pads and battery expiry reminders (dates are typed in once), a door sensor (opened, closed, left open), alerts with retries, a daily "still running" message, a dashboard that works on phones and passes accessibility checks, and a backup and restore tool.

---

## 4. What we did (short history)

| When | What |
|---|---|
| Early November | First working monitor: camera flash detection, beep detection, dashboard, alerts. |
| 2 Nov | Version 4.1: the chirp detector tuned on the real AED. |
| 9 to 12 Nov | Tools for calibration and reports; a one-command installer for a new Pi. |
| 13 Nov | Version 4.2: a "readiness first" Overview page; pads and battery expiry reminders. |
| 14 Nov | Dashboard rebuilt in modules, with stronger security rules and full accessibility checks (zero problems found). |
| 16 Nov | Version 4.3: handles the Defibtech double blink and the 30-minute chirp window; the dashboard can be reached only over a secure private network (Tailscale with HTTPS). |
| 17 to 19 Nov | Moved to the Raspberry Pi 3B+ after the old Pi was retired; the I2S microphone (INMP441) brought up; backup and restore scripts; a live microphone watch tool; a forecast ("what to expect next") on the Overview; report export. |
| 20 Nov | Door sensor built (reed switch); the two lines of work merged into `main` as **version 4.6.0**. |

Everything is in the GitHub repository (private): `thinkhealthcareandsafety/aed-monitor`, branch `main`.

---

## 5. What works today, and what does not

**Works (tested on real hardware unless noted)**

- Status light and beep detection, alerts, the dashboard (operations-console redesign, 4.7.0 and later), expiry reminders, secure access over Tailscale, backup and restore, the I2S microphone, the door switch (on the bench), the installer. The full feature list is in `docs/features.md`.
- Camera on the new Pi: the correct 15-pin ribbon cable is fitted (owner report, 2026-11-24).
- Beep detector for the new microphone: calibration run done (owner report, 2026-11-24).

**Not finished or not working yet**

| Item | State |
|---|---|
| Call button and calling the company's team | **Built in software** (4.8.0): hold 3 s, call list, emergency numbers refused. A real call Pi to phone with sound works. The button is not yet tested on the Pi; the speaker is not fitted, so the caller cannot be heard at the cabinet. |
| Temperature and humidity sensor | **Built** (4.9.x): SHT40, SHT31 and DHT22. DHT22 reads on the Pi; not yet switched on in the dashboard. |
| **Central system for many cabinets** | **Does not exist. This is your main job.** |
| Many users with roles | Not built. Today there is one shared password. |
| Automated tests | 80 tests (calls, door, climate and DHT22) plus a browser check of every page. The detector and the web server are still tested by hand. |
| 2-week soak test with the real AED | Not done yet. |

**A lesson learned.** The first Pi's SD card died and took the settings with it, because nothing was copied off the Pi. We now have `backup.sh` and `restore.sh`, but **the real fix for a fleet is that the central system holds each box's settings**, so a replacement box can be set up in minutes.

---

## 6. The big next job: connect 100+ cabinets

### 6.1 The idea in plain words
1. Each box sends a short **"I am alive, and this is my state"** message to the centre every minute. We call it a **heartbeat**.
2. The centre **stores** it and shows **all cabinets on one screen**: green when fine, red when not.
3. If a box goes **silent for about 3 minutes**, the centre marks it **Offline** and alerts. This catches a dead Pi, a power cut, or a lost network, which a box can never report about itself.
4. The centre also shows pads and battery days left for every cabinet, and a list of what is due soon.

**Rule that must not change:** the box keeps working **without the centre**. It still watches, stores and sends its own alerts if the internet or the centre is down. It only adds the heartbeat on top.

### 6.2 What the heartbeat contains
The box already knows all of this (it is in its `/api/state`). A heartbeat can be a small JSON message, about 1 to 2 KB:

```json
{
  "device_id": "CAB-0012",
  "version": "4.6.0",
  "time": "2026-11-20T11:50:00Z",
  "status": {"code": "READY", "level": "ok", "since": "2026-11-20T06:25:19Z"},
  "last_flash_seconds_ago": 3,
  "sound": {"enabled": true, "chirp_window_caught": 6, "of": 6, "last_window_seconds_ago": 840},
  "door": {"state": "closed", "last_opened": "2026-11-20T04:26:00Z"},
  "expiry": {"pads_days_left": 66, "battery_days_left": 593},
  "health": {"cpu": 4, "temp_c": 52, "wifi_dbm": -47, "disk_free_mb": 24000, "fps": 22.6, "uptime_s": 86400},
  "notices": [{"key": "dooropen", "level": "warning", "title": "Cabinet door left open"}]
}
```
(Field names follow the box's existing state. The team may rename them, but keep one agreed version number for the message format.)

Events (status changes, door opened, alerts sent) can be sent in small batches too, so the centre has the full history.

### 6.3 What the centre needs (parts)
| Part | What it does |
|---|---|
| **Receiving API** | Accepts heartbeats and events over HTTPS. Checks each box's secret key. |
| **Database** | Keeps the latest state of every cabinet and the history. |
| **Rules / watchdog** | Marks a cabinet Offline after 3 missed minutes; raises alerts for bad status, expiry, door left open; avoids repeat spam. |
| **Alerts and call lists** | Sends WhatsApp, Telegram, email, webhook; escalates (first person, then second) and records who acknowledged. |
| **Fleet dashboard** | All cabinets in a list or grid with status, last seen, expiry days; a page per cabinet; filters by company, site, status. |
| **Users and roles** | Logins; a company sees only its own cabinets; view-only versus admin; a log of who changed what. |
| **Settings in the centre** | Each cabinet's settings (alert contacts, expiry dates, thresholds) stored centrally and pushed to the box. |
| **Update manager** | Shows each box's software version and rolls out updates in stages. |
| **Reports** | Monthly report per company or cabinet (status history, expiry, alerts) for audits. |

### 6.4 A simple data model
Tables to start with: **companies, sites, devices** (one per box, with its key and version), **heartbeats** (latest state plus a short history), **events**, **expiry_items** (pads and battery dates), **alerts** (with who acknowledged and a "false alarm" flag), **maintenance** (tasks and who did them), **call_lists**, **users and roles**, **audit_log**. The detailed list is in `docs/central-system.md`.

### 6.5 How a new cabinet joins (provisioning)

**First version exists:** the folder `provision/` (see `provision/README.md`). A new drive written with plain Raspberry Pi OS Lite gets one folder copied onto it; on its first start the Pi names itself, downloads the program, installs everything and joins Tailscale. Its logic is tested; it has **not yet been run on a real Pi**, and the Windows helper has never run. The steps below are what the finished system should do.
1. Flash the standard Pi image and run the installer (`install-pi.sh`).
2. The box registers itself in the centre with a **one-time code** and receives its own **secret key** and device ID.
3. Someone enters the cabinet's site, address and pads and battery dates (or scans a QR code on the cabinet).
4. The cabinet appears on the dashboard. Target: **under 30 minutes**, with no developer needed.

### 6.6 Updates for hundreds of boxes
- Today a box updates by itself with a `git pull`. For a fleet we need **staged rollout**: one test cabinet first, then 10%, then all, and an automatic **rollback** if a box does not come back healthy (the box already rolls back after 90 seconds of failure).
- Updates must be **signed**, so a stolen GitHub account cannot run its code on every box.

### 6.7 Security basics (must have)
- HTTPS only; a **separate secret key per box**; keys can be revoked.
- Separate user accounts, roles, and an **audit log**; two-step login for staff.
- Passwords, tokens and keys **encrypted**, never in the repository (they live in each box's config file today, in plain text).
- Privacy note and a limit on how long camera snapshots are kept (the box stores a photo on each status change).
- Never let the call feature dial 999, 112, 108 or 994.

### 6.8 How big is it? (our estimates, to be checked)
- 100 boxes, one heartbeat per minute: **about 100 messages per minute, 144,000 a day**. That is small. One modest server (about 2 CPUs and 4 GB memory) with a normal database should cope; keep the full history only for events and a compact row per heartbeat.
- At 1,000 cabinets the same design works; add a queue and more servers only if the numbers say so.
- Snapshots (photos) are the biggest data. Keep them on the box and fetch them only when someone opens a cabinet page.

---

## 7. Tasks for the software team (in order)

Each task says what "done" means. Effort is a rough guess: S about days, M about 1 to 2 weeks, L several weeks.

**Phase 1: connect the first cabinets (prototype)**

1. **Heartbeat in the box** (S to M): send the message above every minute, queue and retry if the internet is down. *Done when* a box keeps sending after a network cut and catches up afterwards.
2. **Receiving API and database** (M): accept heartbeats and events, check device keys, store them. *Done when* 3 simulated and 3 real cabinets show up.
3. **Fleet page and Offline alert** (M): one list of all cabinets; Offline after 3 missed minutes, with an alert. *Done when* unplugging a box raises an alert within 4 minutes.

**Phase 2: make it safe to run for customers**

4. **Users, companies and roles, audit log** (M to L).
5. **Per-box keys, key revocation, HTTPS, encrypted secrets** (M).
6. **Settings stored in the centre** and sent to the box; replace a box in minutes (M).
7. **Alert rules in the centre**: escalation, acknowledgement, reminders without spam (M).

**Phase 3: make it easy to run 100+**

8. **Provisioning**: one-time code, automatic registration, optional QR code per cabinet (M). *Start from `provision/`:* test it on a real Pi, then replace the shared download key and Tailscale key with a one-time enrollment code from the centre, and build a ready-made Pi image automatically on GitHub (Actions) so a new Pi is "write one image, power on".
9. **Staged, signed updates with rollback** (L).
10. **Expiry and maintenance**: due-soon lists across all cabinets, maintenance log, reports (M).
11. **Monitoring of the centre itself**: it needs its own alive-check and backups (S to M).

**Phase 4: quality**

12. **Automated tests** for the detector, the box server, and the centre (M); a replay test using recorded flash and audio data. A **simulator of 100 fake cabinets** to load-test (S to M).
13. **False-alarm button and weekly false-alarm rate** per cabinet (S to M).
14. **A 2-week soak test** on real hardware with the real AED; tune thresholds from the results (M, mostly waiting).

**Phase 5: features later**

15. **Emergency call button** over VoIP to the company's own team, with a call list and call log (L). Needs a decision on who answers.
16. Watching the AED's **front "check pads" light** as a second signal (needs a test with Defibtech).
17. A cabinet **temperature and humidity** sensor, and a power-cut alert with a small battery backup (S to M each).
18. Mobile-friendly app or push notifications, and other languages (Hindi, Malay) (M).

### 7.1 Extra requirements from the owner (added 2026-11-24)

Treat these as part of the tasks above. Tasks 1, 2 and 3 cannot be called done without the first three points.

1. **Handle network errors and push the data.**
   - The box keeps its own copy of everything first (SQLite is already there) and pushes to the centre over HTTPS. Pushing must never block detection or alerts on the box.
   - Store and forward: an outbox table on the box. Every message gets a unique id and a sequence number, so the centre can drop duplicates (the box may send the same message twice after a retry) and notice gaps.
   - Retry with growing waits and a little randomness, so 100 boxes coming back after an outage do not hit the centre at the same moment. Send the oldest first, in batches. Limit the outbox size and say what is dropped first (old heartbeats before events).
   - Timestamps in UTC, with the box clock state attached (synced or not). The centre must cope with a box whose clock is wrong.
   - The centre must tell "box is offline" (no heartbeat) from "box is fine but a message is late". Show both on the fleet page, and show how many messages a box still has queued.
   - The box keeps its local alerts (WhatsApp and so on) working when the centre is down, and the centre does not become a single point of failure for the safety function. Failover between Wi-Fi, Ethernet and a future 4G module should be tested by pulling the cable.
   - *Done when:* cut the network for an hour (and for a day), keep a fault event happening during the cut, restore the network, and every message arrives once, in order, with the right times.

2. **Central database.** Choose and build it (PostgreSQL is the working proposal in `central-system.md`). Tables at least: companies, sites, cabinets, devices and keys, heartbeats, events, beeps, snapshots (the files go to object storage, not the database), calls, maintenance tasks, users and audit log. Plan for: migrations, backups with a tested restore, retention and roll-ups (raw heartbeats for days, summaries for years), time zones, and what is deleted when a customer leaves. The box keeps its SQLite file as it is.

3. **Integrate with the existing systems.** The owner must list which systems the company already uses (see the questions in section 12). Likely places, to be confirmed one by one and not assumed:
   - customer and contract records (which cabinet belongs to which customer, service contract and expiry dates),
   - invoicing and accounting (for example annual maintenance billing),
   - a ticket or service desk: an "AED not ready" event should be able to open a ticket and close it when the AED is ready again,
   - the WhatsApp, email and SMS providers already paid for,
   - single sign-on for staff (Google or Microsoft accounts) instead of one more password,
   - a documented API with API keys and webhooks, so customers can read the status of their own cabinets.

4. **Other things the team should plan** (our suggestions):
   - an API specification (OpenAPI), versioned from day one, so old boxes keep working after the centre changes;
   - a separate test copy of the centre (staging) and automatic build and test on every push to GitHub;
   - separate customers cleanly (multi-tenant): one customer must never see another's cabinets, snapshots or calls;
   - privacy: camera pictures and microphone data are personal data in some places. Decide what is stored, for how long, who can see it, and get the India and Malaysia legal review before the first customer;
   - monitoring and backups of the centre itself, a written runbook, and an on-call plan (who is woken up when the centre or many boxes go offline);
   - remote support tools: pull logs from a box, restart a service, see its settings, without logging in to each box;
   - load test with the 100-cabinet simulator before the first pilot, and agree service levels with the customers (how fast an Offline alert must arrive, what uptime the centre promises);
   - data export for customers (CSV and PDF reports), and a plan for the data when a cabinet is moved or a Pi is replaced.

---

## 8. Things to keep as they are

- **The detection logic and its calibration.** It took a lot of real testing. Change it only with recorded data to compare before and after.
- **The box must work alone.** The centre is an add-on.
- **The safety rules:** the call feature must never dial an emergency number; the label on each cabinet tells people to call the national emergency number first.
- **No secrets in git.** `aedmon_config.json`, the database and backups stay out of the repository.
- **The dashboard quality:** it passes accessibility checks (WCAG AA) and has loading, error and offline states. Keep that when you change it.
- **Simple things:** the box code uses only the Python standard library plus Pillow (and optionally numpy). Please keep installation simple, because it runs on a small Pi.

---

## 9. Hardware in short

| Part | What we use | Note |
|---|---|---|
| Computer | Raspberry Pi 3B+ (1 GB) | Replaced a Pi Zero W (too slow). |
| Camera | Pi camera (OV5647) | 15-pin ribbon cable fitted on the 3B+. A wide-angle camera is a possible upgrade. |
| Microphone | INMP441 (I2S, digital) | A USB microphone also works. |
| Door sensor | Reed switch, GPIO17 and GND (pins 11 and 9) | Works. |
| Call button | Push button, GPIO27 and GND (pins 13 and 14) | Wired, no software yet. |
| Speaker | MAX98357A amplifier and a 3 W speaker | Planned. |
| Storage | **Use a high-endurance SD card or a small USB SSD** | Ordinary SD cards and pen drives can fail (we lost one). |
| Network | Wi-Fi or Ethernet | No 4G for now. |

Wiring pictures are in `docs/img/`.

---

## 10. How to run, test and deploy today

- **Get the code:** `git clone` the private repository (a read-only deploy key is used on each Pi).
- **Install on a Pi:** `./install-pi.sh` (options `--i2s-mic`, `--daily-backup`). Safe to run again.
- **See the dashboard:** `python3 aedmon.py --dashboard 60` on the Pi. Access is through Tailscale HTTPS (`./secure-access.sh on`).
- **Try it without hardware:** `python3 aedmon.py --demo` runs a simulated cabinet.
- **Tests that exist:** `python3 -m unittest tests.test_door -v` (door logic). The dashboard was checked with axe-core and Playwright (those scripts are **not in the repository yet**, please add them).
- **Backup and restore:** `./backup.sh` and `./restore.sh <file>`.
- All commands, and where each one runs, are in `COMMANDS.md`.

---

## 11. Known weak points (technical debt)

- `aedmon.py` is one large file (about 3,500 lines). It works, but it should be split into modules before many people change it.
- Few automated tests. A change can break something and nobody notices until a person looks.
- One shared dashboard password, and secrets stored in plain text in the config file.
- The box updates itself from GitHub with `git pull`, with no signing and no staged rollout.
- The central system, user accounts, provisioning and fleet updates do not exist yet.
- The beep detector needs a calibration step for every new microphone type.
- The database on each box is SQLite with 90 days of history; fine for one box, not a fleet.

---

## 12. Questions the owner must answer

1. **Who answers the emergency-button calls**, and with what cover (24 hours a day)?
2. **Which WhatsApp service is the live one** (the code uses the CallMeBot API; another service was also looked at)?
3. **Where should the central data live** (which country and provider), and for how long do we keep it?
4. **Which companies and how many cabinets** are in the first pilot, and do they use Wi-Fi, Ethernet or 4G?
5. **Which laws apply** in India and Malaysia to the call feature and to recording in shared spaces?
6. **Will Defibtech help** with the front "check pads" light as a second signal?
7. **Which systems does the company already use** (customer records, invoicing, ticket or service desk, WhatsApp, email and SMS providers, staff sign-in), and which of them must the central system connect to first?

---

## 13. Risks

| Risk | What we do |
|---|---|
| A real fault is missed | Two signals (light and beeps), an Offline alarm in the centre, a long soak test. |
| False alarms | Confirm time, loudness rules, a false-alarm button and weekly rate. |
| A box dies silently | Heartbeat and Offline alarm; watchdogs on the box; good storage and power. |
| A bad update reaches every box | Signed, staged rollout with rollback. |
| Wrong access to data | Roles, per-box keys, audit log, privacy limits. |
| Knowledge in one person's head | This guide, `docs/PROJECT_CONTEXT.md`, the changelog and the decision log. |

---

## 14. Where to find things

| File | What it is |
|---|---|
| `docs/GETTING_STARTED.md` | Step by step for a new teammate: tools, GitHub, Tailscale, SSH login, dashboard, daily commands, fixes |
| `docs/HANDOVER.md` (this file) | The overview for the software team |
| `docs/PROJECT_CONTEXT.md` | Technical map of the code, settings, API, commands, rules for working with the owner |
| `docs/RESEARCH_REPORT.md` and `.pdf` | The story: goal, design, evidence, problems, plan, cost |
| `docs/central-system.md` | The first design of the central system |
| `docs/decisions.md`, `docs/roadmap.md` | Decisions with reasons; what remains |
| `docs/hardware.md`, `docs/img/` | Parts and wiring pictures |
| `docs/security.md` | Security now and what to add |
| `docs/defibtech-signals.md` | How the AED signals trouble (from Defibtech) |
| `COMMANDS.md`, `README.md`, `CHANGELOG.md` | Commands, start guide, changes per version |
| `aedmon.py` | The box program and its web server |
| `ui/`, `dashboard.html` | The box dashboard (styles and scripts) |
| `beepcal.py`, `beepwatch.py`, `beepreport.py`, `camtest.py` | Calibration and test tools |
| `install-pi.sh`, `backup.sh`, `restore.sh`, `secure-access.sh`, `pi-files/` | Setting up and looking after a box |
| `provision/` | The automatic new-Pi kit (first version) and its guide |

---

## 15. Words used in this guide

- **AED:** automated external defibrillator.
- **Cabinet / box / Pi:** the cabinet holds the AED; the box is the Raspberry Pi with camera and microphone inside it.
- **Edge:** the box in the cabinet. **Centre:** the central server you will build.
- **Heartbeat:** the small "I am alive" message each box sends.
- **Chirp window:** the 60 seconds, every 30 minutes, when the AED chirps 6 times.
- **Provisioning:** setting up a new box so it joins the system.
- **Staged rollout:** an update sent to a few boxes first, then to all.
- **Soak test:** running on real hardware for a long time to find rare faults.
- **Tailscale:** a private, encrypted network between our devices, used to reach each box's dashboard.
