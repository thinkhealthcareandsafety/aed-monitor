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
