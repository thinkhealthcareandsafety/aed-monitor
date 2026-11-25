# Defibtech Lifeline: attention signal

From Defibtech engineering (2026-11): whenever the AED needs attention it gives one indication every 5 s until the condition is cleared.

- Each indication is a red **double blink** of the ASI LED (the top LED only). The front lights are not involved.
- Every 30 minutes a **chirp window** of about 60 s runs: 6 chirps 10 s apart, with red double blinks between them.
- After the window, double blinks continue every 5 s for 30 minutes. A full cycle is about 31 minutes.

How the monitor uses it
- Two flashes less than 1.5 s apart count as one indication (period shown as 5 s).
- Chirp windows are grouped from the beep log; the Beeps card shows "N of 6 caught".
- "No chirp heard" notice: the light says Attention but no chirp window for 40 minutes.
- The signal does not say whether pads or battery caused it.

---

## Research notes from the Defibtech DDU-2000 series user manual (DAC-U2510EN-BF rev H, issued 2018-02-27)

Source: the manual for the Lifeline/ReviveR VIEW AUTO DDU-2200, VIEW DDU-2300, ECG DDU-2450 and ECG+ DDU-2475 (added 2026-11-25; the PDF itself is not stored in the repository). **Caution:** our bench unit is a DDU-100 (Lifeline). The DDU-2000 series is a related but different family (colour screen, softkeys). Everything below is what the manual says for the DDU-2000 series; the beep timing in particular was measured on our unit and must not be taken from this manual. Page numbers are the printed pages.

**What the Active Status Indicator (ASI) means** (p. 16, 29)
- Flashing green: AED is off and ready (it passed the most recent self-test, scheduled or user-started). Solid green: AED is on and ready.
- Flashing red or solid red: needs immediate service. No flashing light at all: needs immediate service.
- The ASI is powered by the battery pack. With the pack missing or completely discharged the ASI is dark. (So a dead-battery AED shows nothing and, as far as the manual says, makes no sound. Only the camera can see this fault. Beeps are described only together with the red flash.)
- Colour-blind pattern: green = single flash, red = double flash (matches our double-blink handling).
- When the ASI flashes red the unit also periodically emits two "beeps" (p. 29).

**Possible causes behind the symptoms** (p. 35) The ASI does not say which one applies.
- Red flash and/or periodic beep: unit needs servicing; battery pack non-functional; pads not pre-connected to the unit; pads or battery pack expired.
- ASI not flashing in standby: battery pack not inserted; battery low or needs servicing; unit needs servicing.

**Self-tests** (p. 33, 39)
- Power-on test every time the unit is switched on; automatic daily, weekly, monthly and quarterly self-tests; a battery test when the pack is inserted. The ASI shows the result of the most recent one. So a fault can first show up at the next daily test.
- A manually started self-test uses about one shock's worth of battery energy: never automate it.

**Maintenance schedule** (p. 29, 34): daily or monthly: ASI flashing green; monthly: condition of unit and accessories, pad and battery expiry dates; after each use: manual self-test, replace pads, check the data card. The operator's checklist adds "spare battery pack and pads available". Our maintenance log should offer the same items.

**Status screen** (p. 16, 30, 38): with the unit off, pressing the CENTER softkey shows for a short time: AED status, battery status with expiry month/year, pads status (adult or child) with expiry month/year, serial numbers and software version, then the unit switches off. The expiry dates are therefore readable on the AED itself (idea: ask Defibtech whether they can be read without pressing a key; reading the screen by camera would need someone to press the key).

**Voice prompts that signal trouble** (p. 30): Power On Test Failed, Battery Test Failed, Service Required, Battery Low (at least three shocks left the first time it is spoken), Replace Battery Now, Pads Missing, Pads Expired. These are spoken when the unit is switched on, not while it sits in the cabinet.

**Internal data log** (p. 49): the AED records the time it was switched on and event milestones; downloadable through a Defibtech data card or the USB port with the Windows program DefibView. No documented interface for a third-party device; it must not be used while the AED is in operation. A question for Defibtech.

**Environment** (p. 53): operating and storage temperature 0 to 50 °C, humidity 5 to 95 % non-condensing, one hour at -20 °C allowed, IP55 with the battery installed, altitude -150 to 4500 m. Use for the cabinet temperature and humidity alerts (see roadmap): warn before 0 °C and 50 °C, for example at 5 and 45 °C, and above 90 % humidity.

**Storage** (p. 17, 33): store the AED where the ASI can be seen and the unit heard, pads attached and pre-connected. This is what the camera and microphone rely on.
