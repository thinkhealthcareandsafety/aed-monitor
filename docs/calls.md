# Emergency call button: status, settings that work, what is left

The button calls the company's own team (never an emergency number) over VoIP with baresip. Safety rules: `callmgr.py`
refuses 999, 112, 108, 994, 911, 100, 101, 102 and similar, also typed as 1-1-2 or sip:112@host; the check runs when the call
list is saved, again in the driver (`baresip_ctl.py`), and the label on the cabinet tells people to call the national
emergency number first. Never test with an emergency number.

## How it works (software, version 4.7.0 and later)
1. `aedmon.py` watches the button pin (`call.gpio`, default GPIO27 = pin 13, other leg to GND on pin 14) about 5 times a second with `pinctrl`.
2. A press must be stable for 2 readings (debounce). Holding it for `call.hold_seconds` (3) starts the call; a shorter press only writes a log line (`callflow.HoldDetector`).
3. `callflow.CallSequencer` calls the contacts of `call.list` in order. A contact that does not answer within `call.ring_seconds`, declines, or drops the call within 3 s is skipped. The first contact that answers and stays on the line ends the sequence. If nobody answers: a critical alert "Nobody answered the call button".
4. Every step is written to the Events log (`CALL_BUTTON`, `CALL_START`, `CALL_ANSWERED`, `CALL_CLOSED`, `CALL_REFUSED`, `CALL_NOANSWER`) and an alert goes out when the button is held. The Calls page shows the list, the live button state and the call log.
5. baresip must be running with its control port on `127.0.0.1:4444` (`module_app ctrl_tcp.so`, `ctrl_tcp_listen 127.0.0.1:4444`). If it is not, the call fails with a clear notice.

## baresip settings proven on the Pi 3B+ (baresip 1.1.0, test folder `~/baresip-test`)
- `ctrl_tcp_listen 127.0.0.1:4444` (the default is `0.0.0.0`: everyone on the network could control the phone. Change it.)
- `net_interface wlan0` (otherwise baresip picked the Tailscale IPv6 address for the audio and the call failed: "incompatible address-family").
- Codecs: `g711.so` and `g722.so` loaded. Opus was blamed for a crash at first; the real cause was a test script polling too fast (fixed).
- Encryption: `module srtp.so` and the account line ends with `;mediaenc=srtp-mand`. The Linphone app refused calls with only optional encryption (488 Not acceptable).
- Account line format: `<sip:USER@sip.linphone.org>;auth_pass=PASSWORD;mediaenc=srtp-mand`, file mode 600, never in git. (The free Linphone SIP service was used for the bench test; a real deployment needs a provider that connects to phone numbers or the company phone system.)
- Bench results: the Pi registered, dialled, the phone rang and could answer, audio encryption was agreed.

## The "Function not implemented" problem (2026-11-24), what was tried
With baresip 1.1.0 (Raspberry Pi OS package, armhf) every call dies the moment the other side answers: `session closed: Function not implemented` (ENOSYS), no ACK is sent, the phone shows the call connected for about 20 s until the server hangs up, no sound. What was ruled out, one test each, always the same failure:
- speaker: ALSA `default`, the I2S card, ALSA `null`; microphone: the I2S card, a recorded tone through `aufile` (so no ALSA capture at all);
- encryption: SDES SRTP (mandatory), DTLS-SRTP, none (Linphone app set to "None");
- the operating system: `strace -f` of baresip during a call shows no system call returning ENOSYS;
- the phone's answer: plain audio only (PCMU, PCMA, telephone-event) over RTP/SAVP, nothing unusual (it has Linphone LIME attributes `a=Ik`, `a=lime-Iks`).
SIP trace: INVITE, 407, INVITE, 100, 110 (push sent), 180, 200 Ok, then the error with no ACK; later the server sends BYE and baresip answers 481. The failure is inside baresip while it processes the answer, right after both audio pipelines start. Search of public sources found no report of this exact error.
**Next step: a current baresip.** `./build-baresip.sh` builds the newest released libre and baresip (4.13.0 at the time of writing) from github.com/baresip into `/usr/local` (15 to 25 minutes on a Pi 3B+), then `./setup-calls.sh --no-apt --regenerate` makes fresh settings with the same patches and points the service at `/usr/local/bin/baresip`. NOT yet run: the build was not tested on the Pi (the AI session could not run it in its own environment). If the new version fails the same way, the next candidates are a different SIP client (for example pjsua or liblinphone) or asking the baresip developers with the SIP trace.

## WORKING (2026-11-24): a call from the Pi to a Linphone phone with sound, monitor running
Verified on the Pi 3B+ with baresip 4.13.0 (built from source), Linphone SIP account, `transport=udp`, SRTP, the I2S microphone through the shared `aedmic_call` (gain 8), the monitor running on `mic_plug` at the same time, player `alsa,null` (no speaker fitted): the phone rang, was answered, the call stayed up and the Pi's microphone was heard on the phone. Setup recipe: `./build-baresip.sh`, `./setup-calls.sh --no-apt --regenerate --null-player --shared-mic`, `./set-sip-account.sh` (user, server, transport `udp`, password). Check the account line with the password hidden: `sed 's/auth_pass=[^;]*/auth_pass=<hidden>/' ~/.baresip/accounts` (it must contain `transport=udp`), and the registration in the journal says `{0/UDP/v4}`. A lesson from the bench: one test said the account was UDP while it was still TLS, so always check the line itself.

## RESOLVED (2026-11-24): use UDP, not TLS, for the SIP signalling to Linphone
The "Function not implemented" failure was in the TLS signalling link (the ACK to the answer was never sent over TLS). It happened with baresip 1.1.0 and with the newly built 4.13.0 alike. With `;transport=udp` on the account line the same call is established at once: `CALL_ESTABLISHED`, `CALL_RTPESTAB audio`, `CALL_RTCP` every few seconds, a clean hang-up. So the account line is `<sip:USER@sip.linphone.org;transport=udp>;auth_pass=...;mediaenc=srtp-mand` (`./set-sip-account.sh` now asks for the transport, default udp). The cause of the TLS problem itself is not known; if a real provider needs TLS this must be looked at again (the verbose log and SIP trace are described above). Audio devices, encryption type and baresip version were NOT the cause.

## Sound (2026-11-24)
- With UDP the call carries sound: a 440 Hz test tone as the Pi's "microphone" (`audio_source ausine,440`) was heard on the phone. So encryption, RTP and the call path are fine.
- The real microphone is almost silent in a call: the INMP441 is very quiet (the monitor's own beep readings are only about 50 to 200 on a scale of 32768), only its left channel carries sound, and plain `plughw` halves it when mixing to mono. The monitor also holds the microphone, so a call could not open it at the same time (a test needed the monitor stopped).
- Correction: the monitor does NOT block the microphone. The unit already had a shared (dsnoop) microphone in `~/.asoundrc`: `mic_shared` (dsnoop on the I2S card, 48000 Hz, 2 channels, S32_LE) and `mic_plug` on top of it, which is what `audio.device` of the monitor uses and what the beep settings were calibrated on. Earlier call tests failed to share only because they opened the card directly (`plughw:CARD=...`) instead of through the shared device. Only ONE dsnoop may open the I2S card; a second one with other settings clashes.
- Fix: `./setup-calls.sh --no-apt --shared-mic [--mic-gain 8]` adds `aedmic_call` to `~/.asoundrc` (left channel only, GAIN times louder, built on `mic_shared` if the file has it, otherwise the script writes its own shared base `aedmic_raw` and `aedmic`) and sets baresip `audio_source alsa,aedmic_call`. The monitor is not touched: it keeps `mic_plug`, so its detection stays as calibrated. The gain (default 8) is a first estimate: change it with `--mic-gain` after listening. Tested here: the script (with and without an existing file, repeatable, one dsnoop only) and that ALSA accepts the file; the real call with the real microphone is the next test.

## Still open
1. **Sound in the call.** Pi to phone works. The phone's voice cannot be heard on the Pi until the speaker and the MAX98357A amplifier are fitted (then drop `--null-player`). Microphone loudness (`--mic-gain`, default 8) still to be tuned by listening.
2. ~~Sharing the microphone~~ done: the monitor and a call listen at the same time through the shared `mic_shared`.
3. ~~baresip as a service~~ done: `./setup-calls.sh` installs baresip, patches `~/.baresip/config` with the settings above (idempotent, original kept as `config.orig`) and installs the service `aed-baresip` (also `./install-pi.sh --calls`). The SIP login is entered with `./set-sip-account.sh` (hidden password, mode 600, never in git, rejects passwords with `; < > "` or spaces). Not yet run on the real Pi.
4. **Calling a real mobile number** needs a SIP provider or the company phone system (owner decision). Incoming calls from a phone on IPv6 are refused by the IPv4-only unit; not needed for the button.
5. **Button wiring test** on the real Pi (the Calls page shows "Button PRESSED / released" live once the call button is switched on).

## Setting up a unit
1. `cd ~/aed-monitor && git pull && ./setup-calls.sh` (add `--iface wlan0` to force the interface, `--null-player` for a unit with no speaker once that test passes)
2. `./set-sip-account.sh` (user name, server, password)
3. Dashboard, Calls page: add contacts, switch the call button on, save.
4. Check: `systemctl is-active aed-baresip`, then `python3 calltest.py dial sip:SOMEONE@HOST 20`.

## Tests
`python3 -m unittest tests.test_callmgr tests.test_callflow tests.test_baresip_ctl tests.test_call_integration -v`
(`test_call_integration` runs the monitor's call code against a fake baresip, no Pi needed.) Bench tool on the Pi: `python3 calltest.py dial SIP-ADDRESS 25`.
