"""Call safety and call-list logic for the emergency call button (no Raspberry Pi needed to test it).

The call button calls the company's own team over VoIP (baresip). It must NEVER dial an emergency
number. This module decides what may be dialled; the baresip driver is added separately.
"""
import re

# Emergency and public-service short codes that are always refused (India, Malaysia, UK, EU, US, SG, AU).
# Extend with the config setting call.extra_blocked.
BLOCKED_CODES = {"999", "112", "108", "994", "911", "100", "101", "102", "103", "995", "000", "110", "119", "199"}


def user_part(target):
    """'sip:+91 98765-43210@host' -> '+91 98765-43210' (the part before @, without a sip: prefix)."""
    t = str(target or "").strip()
    t = re.sub(r"^(sips?|tel):", "", t, flags=re.I)
    t = t.split(";", 1)[0]
    return t.split("@", 1)[0].strip()


def digits_of(target):
    return re.sub(r"\D", "", user_part(target))


def is_blocked(target, extra=()):
    """True if the target is, or ends with, an emergency code that someone typed in a short form."""
    codes = set(BLOCKED_CODES) | {re.sub(r"\D", "", str(c)) for c in extra if re.sub(r"\D", "", str(c))}
    up = user_part(target)
    d = re.sub(r"\D", "", up)
    if not up:
        return True                        # nothing to dial is never allowed
    if re.search(r"[A-Za-z]", up):
        return False                       # a name like "desk" is not a number
    if not d:
        return True
    plain = d.lstrip("0") if len(d) <= 5 else d
    if d in codes or plain in codes:
        return True
    if len(d) <= 5:                        # short numbers (like 0112, 1-1-2, *999) are never real team numbers
        return any(c in d for c in codes)
    return False


def check_target(target, extra=()):
    """Return (ok, reason). A valid target is a SIP address or a phone number of at least 6 digits."""
    if is_blocked(target, extra):
        return False, "refused: emergency or short number"
    t = str(target or "").strip()
    if re.match(r"^sips?:", t, re.I):
        if "@" not in t or not user_part(t):
            return False, "SIP address needs user@host"
        return True, ""
    if len(digits_of(t)) < 6:
        return False, "number is too short"
    return True, ""


def clean_list(entries, extra=()):
    """Keep only valid entries of the call list; return (good, problems). Entry: {"name": str, "target": str}."""
    good, problems = [], []
    for i, e in enumerate(entries or []):
        name = str((e or {}).get("name", "")).strip()[:40] or "Contact %d" % (i + 1)
        target = str((e or {}).get("target", "")).strip()
        ok, why = check_target(target, extra)
        if ok:
            good.append({"name": name, "target": target})
        else:
            problems.append("%s: %s" % (name, why))
    return good, problems
