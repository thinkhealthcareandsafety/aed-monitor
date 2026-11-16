# Decisions and reasons

| Date | Decision | Reason |
|---|---|---|
| 2026-11 | Target board: Raspberry Pi 3B+ (1 GB) | Pi Zero 2 W not available; Zero W too slow; 3B+ has 4 cores and Ethernet |
| 2026-11 | No 4G module for now | Not needed yet; cabinets use Wi-Fi or Ethernet. 2G boards (SIM868) rejected: 2G networks are shutting down. If cellular is added later: a 4G Cat-1 module such as SIM7670G, data and SMS only |
| 2026-11 | Camera stays fixed, no pan-tilt | Moving parts fail; a wide-angle camera sees the whole AED. Candidate: Camera Module 3 Wide |
| 2026-11 | Watch only the top ASI LED | Defibtech: front lights are not involved in the attention signal |
| 2026-11 | Emergency call button calls the company's own team over VoIP (baresip), never an emergency number | VoIP emergency calls lack location and are restricted; the button never dials 999 / 112 / 108 / 994. Label says to call the national number first |
| 2026-11 | Door sensor: wired normally-closed magnetic reed switch on GPIO17 (pin 11) and GND (pin 9) | No power, no radio, cut wire raises an alert |
| 2026-11 | Microphone: USB mic now; INMP441 (I2S) to be bench-tested and recalibrated | Beep thresholds were calibrated on the USB mic |
| 2026-11 | Dashboard served only through Tailscale HTTPS (`secure-access.sh on`) | Plain HTTP exposed the password and the camera on the local network |
| 2026-11 | Central system: heartbeats over HTTPS with per-device keys; Tailscale for admin and support only | Customers' networks stay separate; cabinets keep reporting if Tailscale has an outage |
| 2026-11 | Pads / battery expiry entered by hand | The AED does not send its dates out |
