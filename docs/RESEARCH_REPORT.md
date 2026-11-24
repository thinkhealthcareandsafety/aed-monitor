# AED Cabinet Monitoring System: Research and Development Report

Think Health Care and Safety. Version 1.0, 2026-11-19. Software version 4.3.0.

This report explains what we are building, why, what has been done and proven so far, what has gone wrong and what we learned, and the step-by-step plan from here to a product that companies can rely on. Facts marked **[measured]** come from tests on real hardware, **[reported]** from the vendor or the owner, **[design]** from our own design, and **[unverified]** are assumptions that still need a test.

---

## Contents

1. Executive summary
2. The problem and the goal
3. Background: how the AED signals trouble
4. System design
5. Technology choices and why (decision log)
6. What we built (timeline)
7. Evidence and test results
8. Problems met and lessons learned
9. Current status
10. Plan: step by step to a finished product
11. Central system for many cabinets
12. Risks and how we handle them
13. Safety, legal and privacy
14. Cost
15. Open questions
16. How to build and check one cabinet (procedure)
17. Glossary
18. Sources

---

## 1. Executive summary

An AED (automated external defibrillator) sitting in a cabinet is useless if its battery is flat, its pads are out of date, or it has failed its self-test, and nobody notices until the day it is needed. A typical AED tells you only with a small blinking light and an occasional chirp. Nobody walks past every cabinet every day to look.

We are building a small box, based on a Raspberry Pi, that is fitted in the cabinet. A camera watches the AED's status light, a microphone listens for its warning chirps, and the box tells people by WhatsApp, Telegram, email or webhook the moment the AED needs attention. It also tracks the dates on the pads and the battery and reminds people before they expire. A web dashboard shows the state of the cabinet at any time. The plan is to extend this to hundreds of cabinets across many companies with one central view, and to add a hold-to-press emergency button that calls the company's own response team.

Where we are: the monitor software (version 4.3.0) works end to end and has run on real hardware; the dashboard is redesigned and accessibility-checked; the Defibtech signal pattern is handled; the microphone works on the new Raspberry Pi 3B+; the camera is waiting for a correct cable; the beep detector needs recalibration for the new microphone; the button, door sensor, speaker, call feature and central system are not built yet. Section 10 gives the plan.

---

## 2. The problem and the goal

### 2.1 Problem
- AEDs fail silently. The failure cases are battery expired or low, pads expired or missing, a self-test failure, an unplugged battery pack, or the unit being removed.
- The manufacturer's indication (a light and chirps) only works if a person is nearby to see or hear it.
- For companies with several sites and many cabinets, there is no simple way to see which AEDs are ready right now.
- Pads and batteries expire on fixed dates; those dates are tracked on paper or not at all.

### 2.2 Goal
A reliable, low-cost cabinet monitor that:
1. **Detects** reliably when the AED is not ready (light and beeps), with very few false alarms.
2. **Tells** the right people quickly, through more than one channel, and proves it is still alive.
3. **Tracks** pads and battery expiry and maintenance.
4. **Shows** one clear dashboard per cabinet and, later, one view for all cabinets.
5. **Lets** a person at the cabinet call the company's own response team (hold-to-press button).
6. **Scales** to hundreds of cabinets: easy to install, update and support.

### 2.3 What is not a goal
- It does not replace routine AED checks, training, or the emergency number.
- It is not a medical device and does not touch the AED's function.
- It does not call emergency services automatically (see section 13).

### 2.4 Success measures (for the pilot)
- Missed real faults: zero in a 2-week soak test on real hardware.
- False alarms: fewer than one per cabinet per week.
- Detection time of a real fault: under 2 minutes for the light, and under 35 minutes confirmed by chirps.
- Uptime of the monitor: at least 99% over two weeks, with automatic recovery from power loss and network loss.
- A new cabinet installed and showing on the dashboard in under 30 minutes.

---

## 3. Background: how the AED signals trouble

The AED is a **Defibtech Lifeline (DDU-100)**. Two facts from Defibtech engineering [reported, 2026-11] shape the whole design:

1. **When the AED needs attention**, it gives one indication every 5 seconds until the condition is cleared. An indication is a red **double blink** of the **ASI status LED, on top of the unit only**. The front lights are not part of this signal.
2. **Every 30 minutes** a **chirp window** of about 60 seconds runs: 6 chirps 10 seconds apart, with red double blinks between them. After the window, double blinks continue every 5 seconds for 30 minutes. A full cycle is about 31 minutes.

Additional observations [measured on the real unit with our camera and microphone]:
- A healthy ("Ready") AED shows a short green flash about every 5 seconds.
- The flash lasts only about 50 ms, so the camera must run at about 25 frames per second.
- The chirp is a short rising tone: roughly 2100 to 2760 Hz over 0.1 to 0.15 s (earlier measurements with a different microphone: 2260 to 3260 Hz, loudness about 19000 against a noise floor near 1200).

What the signal does **not** tell us: whether the cause is the pads, the battery or a self-test failure. The AED does not send expiry dates out, so we enter them by hand.

---

## 4. System design

### 4.1 Architecture of one cabinet [design]

```
   AED (status LED + chirps)
        |            |
     camera       microphone (I2S)           door sensor     call button   speaker
   (CSI ribbon)   INMP441, 3 wires + power    (GPIO)          (GPIO)       (I2S amp)
        \            |                           |              |            /
         +-----------+---------- Raspberry Pi 3B+ ---------------+-----------+
                          aedmon.py (monitor + web server, Python)
                          SQLite database (events, trends, beeps)
                                   |                     |
                          alerts (WhatsApp, Telegram,    web dashboard
                          email, webhook, ping URL)      (over Tailscale HTTPS)
```

### 4.2 Detection logic
- **Light:** frames are analysed inside a box around the LED. A pixel counts as red or green if its colour strength and brightness are high enough; a flash is a sudden brightness jump over enough of the box. The flashes are timed; two flashes within 1.5 s count as one indication (the double blink).
- **Sound:** the audio is analysed in 50 ms windows every 25 ms. A chirp must be a narrow spectral peak well above the learned noise, loud enough in absolute terms, short, and with a rising pitch over at least 3 consecutive windows. Beats of a series (10 s apart) are used to re-check moments where a beep was due.
- **Combination:** two or more red indications give "AED needs attention"; repeated beeps give "AED beeping"; steady red is "Service required"; no flash is "No status flash"; steady green is "AED switched on"; a green flash every ~5 s is "Ready". A new status has to hold for 20 s before it changes, to avoid false alarms.
- **Cross-check (new, 4.3.0):** chirps are grouped into windows; the dashboard shows "N of 6 caught" and warns if the light says Attention but no chirp window arrives for 40 minutes.

### 4.3 Statuses
Starting, Locating light, Light not located, **Ready**, **AED needs attention**, **Service required**, AED switched on, **No status flash**, Irregular flashing, Flash colour unclear, Picture too bright, **AED beeping**, **Camera error**.

### 4.4 Alerts
WhatsApp (CallMeBot API in the code), Telegram bot, email (SMTP), webhook, and a dead-man's switch URL called every 5 minutes. Rules: minimum level, repeat reminders (every 4 h by default), "back to ready" message, daily "still running" message, and a flood limit of 10 per hour. Failed sends are retried for about 12 minutes.

### 4.5 Expiry tracking
Pads and battery dates are entered once. The system shows days left and reminds at 90, 60, 30, 14, 7 days and on the day.

### 4.6 Dashboard
Six pages: Overview, Trends, System, Events, Snapshots, Settings. The Overview is "readiness first": a large status card, four checks (status light, beeps, pads and battery, cabinet), a setup checklist, device health, tools, the live camera, and recent events. It follows the system light or dark theme, works on phones, passes the accessibility checks (WCAG 2.x AA, zero violations in all 24 page and theme combinations), and has loading, error and offline states on every page.

### 4.7 Security design
Password login with lock-out after wrong attempts, protection against cross-site requests, a strict content security policy, escaped output, secrets never shown by the API and never committed. The dashboard is served only through Tailscale HTTPS (`secure-access.sh on`), so it is not exposed on the local network.

### 4.8 Reliability design
Systemd service with a software watchdog (restarts a hung monitor), automatic restart, a CPU limit so SSH and network always work, a Wi-Fi watchdog, a network-first start, a 3-minute wait for the network, persistent logs. A hardware watchdog and a read-only SD card are planned.

---

## 5. Technology choices and why (decision log)

| Topic | Options considered | Decision | Reason |
|---|---|---|---|
| Computer | Pi Zero W, Zero 2 W, 3A+, 3B+, 4, non-Pi boards | **Pi 3B+** | Zero 2 W unavailable; Zero W too slow for 25 fps analysis plus audio; the 3B+ has 4 cores, Ethernet and 1 GB. |
| Camera | OV5647 (have), Camera Module 3, Module 3 Wide, USB | OV5647 now; **Camera Module 3 Wide** as an upgrade | The OV5647 is enough to read the LED; the Wide sees the whole AED. Fixed camera, no pan-tilt (moving parts fail). |
| Camera cable | Zero cable (22 pin) vs standard (15 pin) | **15-pin to 15-pin ribbon** | The Pi 3B+ has the wide connector. |
| Microphone | USB mic, INMP441 I2S, analog 6-12 V module | **INMP441 (I2S)** | Digital, 3.3 V, small, works on the Pi; the analog module needs extra parts and 6-12 V. |
| Connectivity | Wi-Fi, Ethernet, 4G (SIM868, SIM7600, SIM7670G) | **Wi-Fi or Ethernet now; no 4G yet** | 2G boards are obsolete. If needed later: a 4G Cat-1 module (data and SMS only). |
| Remote access | Open port, VPN, Tailscale | **Tailscale with HTTPS** | No open ports; encrypted; free for personal use (paid plan needed for commercial fleets). |
| Emergency call | Direct emergency number, company response team | **Call the company's own team over VoIP (baresip)** | VoIP emergency calls lack location and are restricted; a fixed call list is safer and legal. |
| Door sensor | Reed switch, Hall sensor, PIR, wireless | **Wired normally-closed magnetic reed switch** | No power, no battery, a cut wire raises an alert. |
| Speaker | MAX98357A I2S amplifier plus 3 W speaker, USB sound card, a ready-made "digital speaker" module | **MAX98357A + 3 W, 4-8 ohm speaker** | One I2S card for microphone and speaker; the 0.5 W speaker is too weak. |
| Central system | Pi-to-server over Tailscale, or over HTTPS | **Heartbeats over HTTPS with per-device keys; Tailscale for admin only** | Customers' networks stay separate; cabinets keep reporting if Tailscale has an outage. |

---

## 6. What we built (timeline)

| Date | Milestone |
|---|---|
| Early Nov | Camera flash detector and first beep detector; dashboard with status, trends, events; alerts (Telegram, WhatsApp, email, webhook); software watchdog. |
| 2 Nov | Version 4.1.0: chirp detector tuned on the real AED chirp, beep log, "Beeps heard" card. |
| 9-10 Nov | Tools `camtest.py`, `beepcal.py` (learns the noise background from a whole recording), `beepreport.py`. Detector calibrated on measured chirps. |
| 12 Nov | Detector follows the beat of a series (re-scan and look-back); one-command installer for a new Pi (`install-pi.sh`, `pi-files/`). |
| 13 Nov | Version 4.2.0: readiness-first Overview, cabinet details, pads and battery expiry with reminders. |
| 14 Nov | Dashboard rebuilt as modules with a strict security policy, accessibility fixes (zero violations), loading, error and offline states. |
| 16 Nov | Version 4.3.0: Defibtech double-blink and chirp-window handling; `secure-access.sh` (Tailscale HTTPS); docs folder, changelog. |
| 17 Nov | Moved to the Pi 3B+; found and fixed the microphone problem (see section 8). |
| 18 Nov | Absolute minimum loudness added to the beep detector (false beeps from the very quiet new microphone); project context document. |

All of this is in the GitHub repository with one commit per change.

---

## 7. Evidence and test results

### 7.1 Light detection
Measured on the real AED: a lit LED is above colour strength 0.5 and brightness about 170 or more, while the dark window and skin stay below; flash about 50 ms; period about 5 s. The detector settings in the code come from these measurements.

### 7.2 Beep detection (USB microphone, earlier)
Chirp 2100-3260 Hz rising, 0.1 s, loudness about 19000 against a noise floor near 1200; false beeps were 900 to 1600 in loudness, which is why a relative-loudness rule was added. Clicks were rejected by requiring a steadily rising pitch over at least 3 frames. These settings were checked against the beep log kept by the monitor (`beepreport.py`); a formal accuracy test on a full day of recorded audio is still to be done.

### 7.3 Microphone bring-up on the Pi 3B+ (INMP441, 17-18 Nov)

| Test | Result |
|---|---|
| Sound card detected after overlay | `card 2: sndrpigooglevoi` |
| I2S pins configured | Pins 18, 19, 20, 21 in `PCM_*` mode |
| First recording | Both channels 0 (wiring fault, see section 8) |
| After fixing the wiring | Left peak 378,113,024; right 0 (full scale is 2,147,483,647) |
| Second microphone | Left peak 37,652,992; right 0 |
| Third check | Left peak 34,527,232; right 0 |
| Monitor listening | `arecord` running on the new card; first beeps logged |

The right channel being 0 is correct, because the L/R pin is tied to ground and so the microphone uses the left channel only.

### 7.4 Beep detector with the new microphone
Beeps of loudness 4 to 16 were logged at random times (gaps of minutes), unlike the real chirp seen earlier (0.12 s, 1940 to 2980 Hz, loudness 3270). Cause: the very quiet microphone gives a tiny noise floor, so the relative rules accepted tiny blips. Fix: an absolute minimum loudness (`audio.min_rms`); stopgap value 30; final value to come from calibration.

### 7.5 Dashboard
Accessibility: axe-core finds zero violations on all six pages, in light and dark, on desktop and phone. Security headers and the static file route were tested (path tricks such as `../` return 404). The redesign's functional checks found no page errors.

### 7.6 Load (estimates [unverified on the 3B+ with everything running])
About 60 to 130% of 400% CPU in total (camera analysis about 40-90% of one core), about 350 to 450 MB of 1 GB memory. A 24-hour test with all parts connected is planned.

### 7.7 Storage
On the Pi (checked 17 Nov): 16 MB of data, 15% of a 29 GB card used. History and snapshots are limited by settings, so it cannot grow without limit.

---

## 8. Problems met and lessons learned

| Problem | Cause | Fix | Lesson |
|---|---|---|---|
| Beep calibration reverted by mistake | Misread which calibration the owner meant | Reverted the revert | Confirm which version is meant before reverting. |
| Beep tool gave absurd results from a silent start | Noise background learned from too little audio | Learn it from the whole first chunk | Calibration tools must not trust a quiet start. |
| Clicks accepted as beeps | Only the peak frequency was checked | Require a steadily rising pitch over 3 or more frames | Test with non-chirp sounds too. |
| Commands run on the wrong Pi or on the laptop | Same host name on two devices; pasted into the wrong window | State where each command runs; check the prompt | Give every Pi its own name. |
| Dashboard unstyled on the Pi | The new page was on disk but the old program was still running | Restart the monitor | Restart after every update. |
| Dashboard did not open after secure access was switched on | The dashboard is on-request and was off | `--dashboard 60`; the command now prints the https address | Make the next step obvious in the tool's output. |
| USB microphone not found on the new Pi | Loose connection or port | Re-plug into another port | Check `dmesg` and `lsusb`. |
| Microphone card number changed (1 to 2) | A new sound device appeared | Use the card name, not its number | Always address cards by name. |
| I2S microphone recorded zeros | Five wires on the header were one pair of pins off, and solder joints on the microphone were messy | Moved wires; re-checked the joints | Photos are unreliable for counting header pins; test with a command and re-check the solder. |
| Camera error on the 3B+ | Most likely the Zero W camera cable (narrow 22-pin end) does not fit the 3B+ **[unconfirmed until the new cable is fitted]** | Ordered a 15-pin to 15-pin cable | Check connector type when changing Pi model. |
| Many false beeps with the new microphone | Relative rules only; very low noise floor | Absolute minimum loudness | Calibrate per microphone. |

---

## 9. Current status (2026-11-19)

| Area | Status |
|---|---|
| Monitor software 4.3.0 | Working on the 3B+ |
| Dashboard and secure access | Working (Tailscale HTTPS, on-request) |
| Alerts | WhatsApp working; others untested in this phase |
| Pads and battery tracking | Done |
| Defibtech double-blink and chirp-window logic | Done, tested with sample data; real AED data pending |
| Microphone (INMP441) | Working |
| Beep detector calibration | Done (owner report, 2026-11-24) |
| Camera | Correct cable fitted (owner report, 2026-11-24) |
| Call button | Wired; test and software pending |
| Door sensor, speaker and amplifier, call feature | Parts to buy; not built |
| Central system | Designed, not built |
| Automated tests saved in repo | Not yet |

---

## 10. Plan: step by step to a finished product

Each phase has a goal, the steps, and how we know it is done.

### Phase A. Finish the single cabinet on the bench (now, 1-2 weeks)
1. **Fit the camera:** fit the 15-pin ribbon cable; check with `rpicam-hello --list-cameras`; open the dashboard; use Auto-find to locate the LED. Done when the dashboard shows Ready (green flash every 5 s).
2. **Calibrate the beep detector for the INMP441:** record the real chirps next to the AED for about 40 minutes (`beepcal.py --device plughw:CARD=sndrpigooglevoi,DEV=0`), then save the proposed settings (`--write`); set the final `audio.min_rms`. Done when `beepreport.py` shows near 6 of 6 chirps per window and no stray beeps.
3. **Button:** run the pin test; write the software (hold 3 s to call, debounce, log events). Done when a press is logged and shown on the dashboard.
4. **Door sensor:** fit the reed switch; write the software (GPIO17, debounce, "door open" event, warning if open longer than the limit); show on the Cabinet card. Done when opening and closing the door changes the dashboard within 2 s.
5. **Speaker and amplifier:** fit the MAX98357A and a 3 W speaker; check playback on the same I2S card; limit the volume in software.
6. **Save tests in the repo:** the accessibility and functional checks, a detector replay test with recorded audio and flash data.

### Phase B. Reliability and a soak test (2-4 weeks)
1. Turn on the hardware watchdog; use a high-endurance SD card; add a heat sink; consider read-only storage for the system part.
2. Run 2 weeks with the real AED. Count missed faults, false alarms and restarts; test power cuts and network cuts; simulate faults (cover the LED, remove the battery pack in a controlled test).
3. Review all alerts and snapshots from the period; tune thresholds.
Done when the success measures in section 2.4 are met.

### Phase C. Maintenance and false-alarm features (2 weeks)
1. "Mark as false alarm" button and a weekly false-alarm rate.
2. Maintenance log: tasks, due dates, who did them, notes; a "due soon" list.
3. Alert acknowledgement and escalation (first person, then second, then a call list).

### Phase D. Emergency call feature (3-4 weeks)
1. VoIP: install baresip; register with a SIP account or the company's phone system.
2. Per-cabinet call list with order and timeouts; the code refuses 999, 112, 108, 994.
3. Hold-to-press; play a short announcement; log every call; alert at the same time.
4. Test on the bench with internal numbers only. Decide who answers calls, and the 24/7 cover.

### Phase E. Central system, prototype to pilot (6-8 weeks)
See section 11. Prototype with 3 simulated sites; then a pilot with 3 to 10 real cabinets.

### Phase F. Product readiness (parallel)
Enclosure and mounting, an installation guide and a service manual, a privacy note (camera and microphone), a legal review for India and Malaysia, packaging and a one-image Pi set-up for new cabinets, signed updates, two-factor login on GitHub, support tools (remote logs, runbook).

### Indicative order
A (now) then B (soak) in parallel with C; then D; E starts once B is passing; F continues throughout.

---

## 11. Central system for many cabinets [design, not built]

**Goal:** one place to see every cabinet: status, last seen, days left on pads and battery, alerts, maintenance, calls.

**Data path:** each Pi sends a small "heartbeat" over HTTPS every 30 to 60 s (status, last flash, beeps, expiry dates, health, software version). Each Pi has its own secret key. It queues heartbeats while the internet is down. A cabinet with no heartbeat for about 3 minutes is marked Offline and alerts. Tailscale is for admin and support only (server login, live camera, updates); the database is never public.

**Parts:** Pi agent, central API, database (PostgreSQL; SQLite is enough for the prototype), fleet dashboard, rule engine, alert and call service, users and roles (a company sees only its own cabinets), audit log, update manager (staged rollout, rollback).

**Tables:** companies, sites, devices, heartbeats, events, expiry_items, alerts (with acknowledged-by and a false-alarm flag), maintenance, call_lists, call_log, users, roles, audit_log; snapshots as files.

**Build order:** heartbeat and database (3 simulated sites); fleet page and offline alert; expiry and maintenance; false-alarm flag and weekly report; users, roles and audit log; call list and log; staged updates.

---

## 12. Risks and how we handle them

| Risk | Impact | Mitigation |
|---|---|---|
| Missed real fault | Critical: a failed AED stays unnoticed | Two independent signals (light and chirps), dead-man's switch, soak test, "no chirp" cross-check. |
| False alarms | People stop trusting alerts | 20 s confirm time, absolute and relative loudness rules, false-alarm button and rate, per-microphone calibration. |
| Pi or network down | Silent failure | Central offline alert, watchdogs, daily "still running" message, ping URL. |
| Heat, power cuts, SD wear | Failure after months | Heat sink, good power supply, high-endurance SD, hardware watchdog, optional UPS. |
| Camera moved or light changes | Light not found | Auto re-find, "view changed" notice, mounting plate. |
| Security (shared password, plain-text keys) | Unauthorised access | Tailscale HTTPS, lock-out, then user accounts, audit log, encrypted secrets, signed updates. |
| Camera and microphone privacy | Legal and trust issues | Privacy note, retention limits, camera off by default option. |
| Emergency button misuse or nobody answering | False confidence, nuisance calls | Hold-to-press, fixed call list, never dials emergency numbers, label "Call 112 first", 24/7 answer plan. |
| Wiring errors on site | Time lost, damage | Printed diagrams, soldered joints, connector terminals, a test command for each part. |
| Single-person knowledge | Slow support | This report, `PROJECT_CONTEXT.md`, decisions log, changelog. |

---

## 13. Safety, legal and privacy

- The monitor is an add-on. It does not replace routine inspections, training or the emergency number, and must be described that way on the label and in the manual.
- The emergency button calls the company's own team. It never dials a national emergency number (the code refuses 999, 112, 108 and 994). VoIP emergency calls generally lack location and are restricted; do not test with emergency numbers.
- Local rules for VoIP and emergency calls (India, and Malaysia where relevant) must be checked with the regulator and the telecom provider in writing before any automatic call is considered.
- The camera and microphone record in public or shared spaces: a privacy notice, a retention limit, and a clear statement of what is stored (snapshots on status changes, beep records, no continuous audio or video storage by default) are needed. **[to confirm with legal advice]**
- Tailscale's free plan is for personal use; a commercial fleet needs a paid business plan.

---

## 14. Cost

### 14.1 Purchases so far (from the order list) 
| Item | Cost (INR) |
|---|---|
| Push button R13-507 (pack of 2) | 28.81 |
| INMP441 I2S microphone x 2 | 323.73 |
| Raspberry Pi 3B+ | 3,982.20 |
| Acrylic case | 95.76 |
| **Subtotal** | **4,430.50** |

Already owned: breadboards, jumper wires, SD cards, power supply, cameras, USB microphone.

### 14.2 Still to buy for one cabinet (rough, check listings)
15-pin camera ribbon cable (two) about 50 to 150 each; MAX98357A amplifier about 194; 3 W speaker about 100 to 150; reed switch about 50 to 150; heat sink about 50; high-endurance microSD about 400 to 700; connectors, heat-shrink, standoffs about 200. Tools (once): multimeter about 300 to 600, soldering iron kit with wick about 500 to 800.

### 14.3 Indicative bill of materials per cabinet
Pi 3B+, camera, ribbon, INMP441, MAX98357A and speaker, reed switch, button, SD card, power supply, case, small parts: about 6,000 to 7,000 INR at current retail prices, before enclosure, installation and any 4G option. Volume purchasing would lower this.

### 14.4 Running cost [unverified]
Tailscale (paid plan for a commercial fleet), a small central server, a SIP provider plan, and WhatsApp messages. To be priced in Phase E.

---

## 15. Open questions

1. Who answers the emergency-button calls, and with what cover (24/7)?
2. Which WhatsApp provider is the live one (CallMeBot in the code; Anantya AI also evaluated)?
3. Where is the central data hosted (country and provider), and what are the retention and privacy terms?
4. Does the AED chirp regularly right now (it only chirps while its light says it needs attention)? This decides how we calibrate.
5. Do we want the front "check pads" light watched as a second signal (Defibtech says it is not part of the alert signal)?
6. How many cabinets, and what mix of Wi-Fi, Ethernet and 4G, in the first pilot?
7. Which Indian and Malaysian rules apply to the call feature and to recording in public spaces?

---

## 16. How to build and check one cabinet (procedure)

1. **Prepare the SD card** with Raspberry Pi OS Lite using Raspberry Pi Imager: give the Pi its own host name, your user name and Wi-Fi, and switch SSH on. Never copy the Tailscale identity from another Pi.
2. **Install the software** on the Pi: `git clone` the repository, put the saved `aedmon_config.json` in it (optional), then run `./install-pi.sh`. Install Tailscale and sign in.
3. **Connect the hardware with the Pi off**, using the wiring diagrams in `docs/img/`:
   - Camera: 15-pin ribbon, contacts facing the correct way, latch closed.
   - INMP441: VDD pin 1 (3.3 V only), GND pin 34, L/R to GND, SCK pin 12, WS pin 35, SD pin 38. Solder the pins; check for solder bridges with a multimeter; keep the tiny sound hole clear.
   - Door sensor: pins 11 and 9. Call button: pins 13 and 14. Speaker amplifier on the I2S pins.
4. **Enable I2S:** add `dtparam=i2s=on` and `dtoverlay=googlevoicehat-soundcard` to `/boot/firmware/config.txt`; reboot; check `arecord -l`.
5. **Test each part:** camera `rpicam-hello --list-cameras`; microphone 3-second recording (left peak in the millions); button and door sensor with `pinctrl get`; pins with `pinctrl get 12,19,20,21`.
6. **Point the monitor at the microphone:** set `audio.device` to `plughw:CARD=sndrpigooglevoi,DEV=0`; restart.
7. **Switch on the dashboard** (`python3 aedmon.py --dashboard 60`), open the address, log in, run Auto-find on the LED, enter the cabinet details and the pads and battery dates, set up alerts and press "Send test alert".
8. **Calibrate** the beep detector (`beepcal.py`), save the settings, restart.
9. **Secure it:** `./secure-access.sh on`; change the dashboard password to a long random one.
10. **Run the checks** for 24 hours; read the Trends page; confirm "Ready", a daily message arrives, and no false beeps.
11. **Install in the cabinet:** mount the camera and microphone, fit the label "In an emergency call 112 first", and note the cabinet's ID.

---

## 17. Glossary

- **AED:** automated external defibrillator.
- **ASI LED:** the Defibtech status-indicator light on top of the AED.
- **Chirp window:** the 60 s every 30 minutes when the AED chirps 6 times.
- **Double blink:** two quick red flashes counted as one indication.
- **I2S:** a digital audio connection between chips (used for the microphone and the speaker amplifier).
- **GPIO:** the Pi's general-purpose pins on the 40-pin header.
- **Heartbeat:** a small "I'm alive" message each cabinet sends to the central system.
- **Dead-man's switch:** an external service that alerts if the Pi stops sending its regular ping.
- **Tailscale:** a private encrypted network between your devices.
- **WCAG AA:** a widely used accessibility standard for web pages.
- **Soak test:** a long run on real hardware to find rare faults.

---

## 18. Sources

- Defibtech engineering reply on the attention signal and the chirp window (2026-11, via Defibtech business development).
- Our own measurements on the real Defibtech Lifeline AED, the Pi cameras, and the USB and INMP441 microphones (this repository: `beepcal.py`, `beepreport.py`, commit history).
- Product listings reviewed for parts (Robu and other Indian suppliers) and the Waveshare modules compared (SIM868, SIM7670G). Prices and specifications must be re-checked at purchase.
- Repository documents: `README.md`, `COMMANDS.md`, `CHANGELOG.md`, `docs/decisions.md`, `docs/roadmap.md`, `docs/hardware.md`, `docs/defibtech-signals.md`, `docs/central-system.md`, `docs/security.md`, `docs/PROJECT_CONTEXT.md`.
