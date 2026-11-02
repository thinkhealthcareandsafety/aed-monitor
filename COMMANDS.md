# AED Monitor: command rulebook

Where a command runs:
- **PI** = on the Raspberry Pi (prompt `sumit@aedpi`)
- **PC** = on the Windows laptop (PowerShell, prompt `PS C:\Users\...>`)

## Golden rules

1. **Never use `sudo poweroff` when you are logged in from far away.** A Pi that is shut down cannot be switched on again without someone unplugging and replugging its power. Remotely use `sudo reboot` (it comes back by itself in about 3 minutes). Use `sudo poweroff` only when a person is at the Pi: wait for the green light to stop, then unplug. Never pull the plug while it runs (this damaged the Wi-Fi settings once).
2. Keep only one Wi-Fi called "Nope" switched on at a time (phone hotspot or laptop hotspot, not both).
3. The dashboard is off until you ask for it (`--dashboard`).
4. The Pi login password (ssh, sudo) and the dashboard password are two different passwords.
5. One step at a time: wait for a command to finish before the next one.

## 1. Log in to the Pi (PC)

| What | Command |
|---|---|
| From anywhere (Tailscale on) | `ssh sumit@aedpi` |
| Same network, by address | `ssh sumit@<IP>` |
| Find the Pi's current address | `ping aedpi.local` |
| Warning "REMOTE HOST IDENTIFICATION HAS CHANGED" | `ssh-keygen -R <IP>` then ssh again |
| Leave the Pi | `exit` |

## 2. Dashboard (PI)

| What | Command |
|---|---|
| On for 30 minutes (prints address + password) | `python3 ~/aed-monitor/aedmon.py --dashboard` |
| On for N minutes | `python3 ~/aed-monitor/aedmon.py --dashboard 60` |
| On until switched off (survives restart) | `python3 ~/aed-monitor/aedmon.py --dashboard always` |
| Off now | `python3 ~/aed-monitor/aedmon.py --dashboard off` |
| Show the dashboard password | `python3 ~/aed-monitor/aedmon.py --show-password` |

Open `http://aedpi:8080` in Chrome (any user name + the dashboard password). The live camera picture stays off until you press "Show live camera".

Inside the dashboard: **Trends** (history charts), **System** (health checks, CPU, memory, Wi-Fi), **Download report** (one file for support) and **Keep on / Dashboard off** buttons in the header.

## 3. Monitor service (PI)

| What | Command |
|---|---|
| Is it running? | `systemctl is-active aed-monitor` |
| Status | `systemctl status aed-monitor` |
| Restart / stop / start | `sudo systemctl restart aed-monitor` / `stop` / `start` |
| Version and camera in use | `grep -a -E "AED Monitor\|camera:" ~/aed-monitor/data/aedmon.log \| tail -3` |
| Last log lines | `tail -30 ~/aed-monitor/data/aedmon.log` |
| System log of the monitor | `journalctl -u aed-monitor --no-pager -n 40` |

## 4. Update (PI)

| What | Command |
|---|---|
| Install the newest version | `cd ~/aed-monitor && python3 aedmon.py --update && sudo systemctl restart aed-monitor` |
| Go back one version | `cd ~/aed-monitor && python3 aedmon.py --rollback && sudo systemctl restart aed-monitor` |

After a restart wait about 2 minutes (the monitor waits for Wi-Fi, then 30 seconds).

## 5. Health check (PI)

| What | Command |
|---|---|
| CPU load (1 core: below 1 good, above 2 overloaded) | `uptime; top -b -n 1 \| head -12` |
| Fairer CPU reading (5 s) | `top -b -n 2 -d 5 \| awk '/^top -/{n++} n==2' \| head -12` |
| Memory | `free -m` |
| Disk | `df -h / ; du -sh ~/aed-monitor/data` |
| Power problems (0x0 = fine) | `vcgencmd get_throttled` |
| Temperature | `vcgencmd measure_temp` |
| Camera detected? | `rpicam-hello --list-cameras` |
| Camera program running? | `pgrep -a rpicam` |

## 6. Wi-Fi (PI)

| What | Command |
|---|---|
| Connected? Which network? | `nmcli dev; nmcli -t -f NAME,DEVICE con show --active` |
| Pi's IP address | `hostname -I` |
| Networks the Pi can see | `nmcli -f SSID,CHAN,SIGNAL,SECURITY dev wifi list` |
| Networks the Pi knows | `nmcli -t -f NAME,TYPE,AUTOCONNECT con show` |
| Join a network | `sudo nmcli dev wifi connect "NAME" password "PASSWORD"` |
| Retry forever + no power saving | `sudo nmcli --wait 180 con modify <connection-name> connection.autoconnect-retries 0 802-11-wireless.powersave 2` |
| Wi-Fi chip crashed before? | `journalctl -k -b -1 --no-pager \| grep -i brcmf \| tail -10` |
| Watchdog timer (reboots the Pi if the chip crashes) | `systemctl list-timers wifi-watchdog --no-pager` |
| What the watchdog did | `journalctl -t wifi-watchdog --no-pager \| tail` |

The system log is kept across restarts: add `-b -1` to `journalctl` to read the previous start.

## 7. Wi-Fi setup mode (PI)

If the Pi has no Wi-Fi for 3 minutes it opens its own network `AED-Setup-aedpi`. Join it with a phone, open `http://10.42.0.1`, pick the site's Wi-Fi, type the password, press Connect.

| What | Command |
|---|---|
| Running? | `systemctl is-active aed-setup` |
| Password of the setup network | `sudo python3 ~/aed-monitor/aed_setup.py --show-password` |
| What it did | `journalctl -u aed-setup --no-pager \| tail -30` |
| (Re)install | `sudo python3 ~/aed-monitor/aed_setup.py --install` |

## 8. Remote access: Tailscale (PI)

| What | Command |
|---|---|
| Status | `tailscale status` |
| The Pi's Tailscale address | `tailscale ip -4` |
| Log in again | `sudo tailscale up --hostname=aedpi` |

Turn Tailscale on at the laptop too (same account), then use `ssh sumit@aedpi`.

## 9. Power (PI)

| What | Command |
|---|---|
| Switch off safely (only with someone on site to switch it on again) | `sudo poweroff` |
| Restart (safe to do remotely) | `sudo reboot` |
| **Power guard ON** (poweroff / halt do nothing, only reboot works): do this on every Pi that is not next to you | `sudo systemctl mask poweroff.target halt.target` |
| Check the guard | `systemctl is-enabled poweroff.target` (shows `masked` when on) |
| Real power-off, only with someone on site | `sudo systemctl unmask poweroff.target halt.target && sudo poweroff`, then run the mask command again after switching on |
| Boot without the desktop (saves ~150 MB RAM) | `sudo systemctl set-default multi-user.target && sudo reboot` |
| Desktop back | `sudo systemctl set-default graphical.target && sudo reboot` |

## 10. Microphone and beep log (PI)

| What | Command |
|---|---|
| Is the microphone seen? | `arecord -l` (ours: card 1, so `plughw:1,0`) |
| Set the gain (0-100%; 100% clips, 25% used) | `amixer -c 1 sset 'Mic' 25%` |
| Loudness test (5 s; run quiet; stop the monitor first, it holds the microphone) | `sudo systemctl stop aed-monitor` then `arecord -q -D plughw:1,0 -f S16_LE -r 16000 -c 1 -d 5 -t raw \| python3 -c "import sys,struct,math;d=sys.stdin.buffer.read();x=struct.unpack('<%dh'%(len(d)//2),d);print('rms',round(math.sqrt(sum(v*v for v in x)/len(x))),'peak',max(abs(v) for v in x))"` then `sudo systemctl start aed-monitor` |
| Beeps heard so far | `grep -a "beep:" ~/aed-monitor/data/aedmon.log \| tail -20` |
| Beep log as a file (open on the laptop) | `http://aedpi:8080/api/beeps.csv` (dashboard must be on) |
| Microphone problems | `grep -a "Microphone" ~/aed-monitor/data/aedmon.log \| tail -5` |

Our AED chirp: about 0.1 s, rising 2100 to 3200 Hz, every 10 s in bursts, then about 30 minutes of silence.
Quiet room should read rms under 300; ours reads in the thousands (electrical noise of the adapter),
so keep the microphone a few centimetres from the AED beeper.

## 11. When the Pi is unreachable (SD card in the PC)

Put the card in the laptop. Only the drive **bootfs** opens in Windows. If Windows offers to "Format", always press **Cancel**. Eject the card before putting it back in the Pi.

| What | How |
|---|---|
| Start without the monitor (Wi-Fi gets the whole Pi) | in `cmdline` add at the end: ` systemd.mask=aed-monitor.service` |
| Start without setup mode | add ` systemd.mask=aed-setup.service` |
| Undo | remove those words again (or on the Pi: `sudo sed -i 's/ systemd.mask=aed-monitor.service//; s/ systemd.mask=aed-setup.service//' /boot/firmware/cmdline.txt`) |
| Run the one-time job in `user-data` again | change the number in `meta-data` (`instance-id: ...`) and the same number in `cmdline` (`i=...`) |

`cmdline` is one single line. Never press Enter inside it.

## 12. What the monitor stores

- No video, ever.
- Snapshot photos: at most 300 (about 10 MB).
- History in a small database: 90 days (about 15 MB).
- Logs: a few MB.

## 13. Status words on the dashboard

| Status | Meaning |
|---|---|
| Ready | green flash about every 5 s: the AED is fine |
| Needs attention | repeated red flashes: battery, pads or self-test |
| Service | red light on continuously |
| No status flash (Dark) | no flash: 9 V battery flat, battery pack out, camera moved or covered |
| In use | green light on continuously (AED switched on) |
| AED beeping | several chirps in 2 minutes (Settings > Sound > Beeps in 2 min; ours 3) |
| Camera error / Camera stuck | no pictures: check the camera cable, then `sudo reboot` |
