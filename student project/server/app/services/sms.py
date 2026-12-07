"""Sending a text message. Two providers, chosen by SMS_PROVIDER:

  twilio  : real SMS through Twilio (needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM)
  outbox  : development default. Nothing leaves the machine; each message is appended to server/sms_outbox.log
            so you can read the code while testing. Never use this for real users.

Phone numbers without a country code get SMS_DEFAULT_COUNTRY_CODE (default +91).
"""
import base64
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from .. import config

log = logging.getLogger("campus365.sms")
PROVIDER = os.getenv("SMS_PROVIDER", "outbox").lower()
COUNTRY = os.getenv("SMS_DEFAULT_COUNTRY_CODE", "+91")
OUTBOX = config.BASE_DIR / "sms_outbox.log"


class SmsError(Exception):
    pass


def normalize(phone: str) -> str:
    """'98765 43210' -> '+919876543210'. Raises SmsError for something that can't be a phone number."""
    digits = re.sub(r"[^\d+]", "", phone or "")
    if digits.startswith("+"):
        out = "+" + re.sub(r"\D", "", digits)
    else:
        d = re.sub(r"\D", "", digits).lstrip("0")
        out = COUNTRY + d
    if not re.fullmatch(r"\+\d{8,15}", out):
        raise SmsError("That doesn't look like a valid mobile number")
    return out


def mask(phone: str) -> str:
    n = normalize(phone)
    return "••••••" + n[-4:]


def send_sms(phone: str, text: str) -> None:
    to = normalize(phone)
    if PROVIDER == "twilio":
        sid, token, sender = os.getenv("TWILIO_ACCOUNT_SID", ""), os.getenv("TWILIO_AUTH_TOKEN", ""), os.getenv("TWILIO_FROM", "")
        if not (sid and token and sender):
            raise SmsError("SMS is not configured on this server")
        req = urllib.request.Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                                     data=urllib.parse.urlencode({"To": to, "From": sender, "Body": text}).encode(), method="POST")
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            log.warning("SMS to %s failed: %s", to[-4:], e)
            raise SmsError("Could not send the text message. Try again in a minute.")
        return
    with open(OUTBOX, "a", encoding="utf8") as f:                      # development outbox
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  to {to}  {text}\n")
