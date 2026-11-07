"""
Entity extraction used by the preprocessing layer (Figure 1: "URL & Number
Extraction") plus privacy redaction of sensitive values.

Extracted entities are handed to later modules (e.g. Module 7 URL / phone
analysis, Module 9 risk scoring). Nothing here deletes information from the
text: URLs, phone numbers and currency values stay in the cleaned text in a
canonical form. Only data the proposal says must NOT be retained (card numbers,
CNIC numbers, OTP / password values) is masked.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

TLDS = (
    "com|net|org|info|biz|xyz|top|online|site|link|click|shop|store|app|io|co|me|cc|ws|tk|ml|ga|cf|gq|"
    "pk|in|uk|us|ae|sa|ly|gl|gd|gov|edu|live|club|vip|icu|buzz|cyou|work|support|help|tech|fun|website|"
    "page|cloud|digital|world|today|life|pw|su|ru|cn|de|fr|to"
)
# ".to" is last on purpose; it needs a path or scheme-less shortener context (see _domain_ok).

_URL_SCHEME = r"(?:https?|ftp)://[^\s<>\"'\u06d4\u060c]+"
_URL_WWW = r"www\.[^\s<>\"'\u06d4\u060c]+"
_URL_BARE = (
    r"(?<![\w@.\-/])(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:" + TLDS + r")(?![a-z0-9\-])"
    r"(?::\d{2,5})?(?:[/?#][^\s<>\"'\u06d4\u060c]*)?"
)
URL_RE = re.compile(f"{_URL_SCHEME}|{_URL_WWW}|{_URL_BARE}", re.IGNORECASE)

EMAIL_RE = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.[a-z]{2,}", re.IGNORECASE)

# Trailing characters that belong to the sentence, not the URL.
_TRAILING = ".,;:!?)]}>'\"\u06d4\u060c\u061f"

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "cutt.ly", "is.gd", "rb.gy", "goo.gl", "ow.ly", "shorturl.at",
    "tiny.cc", "buff.ly", "rebrand.ly", "s.id", "t.ly", "lnkd.in", "v.gd", "shrtco.de", "bl.ink",
    "short.io", "urlz.fr", "qr.ae", "l.wl.co", "clck.ru", "adf.ly",
}

# ---- defanging ("hxxp://evil[.]com") ---------------------------------------
_DEFANG = [
    (re.compile(r"hxxp", re.I), "http"),
    (re.compile(r"\[\s*\.\s*\]|\(\s*\.\s*\)|\[\s*dot\s*\]|\(\s*dot\s*\)", re.I), "."),
    (re.compile(r"\[\s*:\s*\]"), ":"),
    (re.compile(r"\[\s*@\s*\]|\(\s*at\s*\)", re.I), "@"),
]


def refang(text: str) -> str:
    for rx, rep in _DEFANG:
        text = rx.sub(rep, text)
    return text


# ---- sensitive data ----------------------------------------------------------
CNIC_RE = re.compile(r"(?<!\d)\d{5}[\s\-]?\d{7}[\s\-]?\d(?!\d)")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)")
OTP_RE = re.compile(
    r"(?i)(\b(?:otp|pin|passcode|password|passwd|cvv|cvc|verification code|security code|code)\b"
    r"|کوڈ|پن|پاس ورڈ|او ٹی پی)([^0-9\n]{0,20}?)(\d{4,8})(?!\d)"
)
OTP_TRAILING_RE = re.compile(
    r"(?i)(?<!\d)(\d{4,8})(?!\d)(?=\s+(?:is|hai|ہے)\s+(?:your|aapka|aap\s?ka|apka|آپ\s?کا)\s+(?:otp|code|pin|کوڈ))"
)

# Mentioned concepts are metadata, not extracted secret values. Keep this broad
# enough for the preprocessing UI while leaving scam intent to detectors.py.
SENSITIVE_CATEGORY_PATTERNS = {
    "otp": re.compile(r"\b(?:otp|one[ -]?time (?:password|code)|verification code|security code|sms code)\b|او\s*ٹی\s*پی|تصدیقی کوڈ|سیکیورٹی کوڈ", re.I),
    "atm_pin": re.compile(r"\b(?:atm\s*pin|pin(?: number| code)?)\b|اے\s*ٹی\s*ایم\s*پن|اے ٹی ایم کا پن|پن کوڈ", re.I),
    "cvv": re.compile(r"\b(?:cvv|cvc|card security code)\b|سی وی وی|کارڈ کا سیکیورٹی کوڈ", re.I),
    "password": re.compile(r"\b(?:password|passcode|passphrase)\b|پاس ?ورڈ|خفیہ لفظ", re.I),
    "cnic": re.compile(r"\b(?:cnic|national id|identity card|id card|identity number)\b|شناختی کارڈ|قومی شناختی کارڈ|شناختی نمبر", re.I),
    "bank_account": re.compile(r"\b(?:bank account|account number|bank details|bank information|account details|iban|routing number)\b|بینک اکاؤنٹ|بینک کی تفصیلات|اکاؤنٹ نمبر|آئی ?بان", re.I),
    "payment_card": re.compile(r"\b(?:(?:credit|debit|bank) card(?: number| details| information)?|card number|card details)\b|کریڈٹ کارڈ|ڈیبٹ کارڈ|کارڈ نمبر|کارڈ کی تفصیلات", re.I),
    "financial_information": re.compile(r"\b(?:financial information|financial details|wallet details|payment details|account balance)\b|مالی معلومات|مالی تفصیلات|والٹ کی تفصیلات|ادائیگی کی تفصیلات", re.I),
}

CVV_VALUE_RE = re.compile(r"(?i)(\b(?:cvv|cvc|card security code)\b\s*(?:is\s+|[:=\-]\s*|#\s*)?)(\d{3,4})(?!\d)")
PASSWORD_VALUE_RE = re.compile(r"(?i)(\b(?:password|passcode|passphrase)\b\s*(?:is\s+|[:=]\s+|[:=]\s*))(?!__)([^\s,;.!?]{2,})")
BANK_ACCOUNT_VALUE_RE = re.compile(r"(?i)(\b(?:bank account(?: number)?|account number|iban)\b\s*(?:(?:is)\s+|[:=]\s*)?|بینک اکاؤنٹ(?: نمبر)?\s*|اکاؤنٹ نمبر\s*|آئی ?بان\s*)([A-Z]{2}\d{2}[A-Z0-9]{11,30}|\d{8,24})\b")


def detect_sensitive_categories(text: str) -> List[str]:
    """Return mentioned sensitive-data categories without extracting their values."""
    return [name for name, pattern in SENSITIVE_CATEGORY_PATTERNS.items() if pattern.search(text)]


def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def redact_sensitive(text: str) -> Tuple[str, Dict[str, int]]:
    """Mask CNIC numbers, payment-card numbers and OTP/password values."""
    counts = {"cnic": 0, "card": 0, "otp": 0, "pin": 0, "cvv": 0, "password": 0, "bank_account": 0}

    def cnic(m: re.Match) -> str:
        counts["cnic"] += 1
        return " __cnic__ "

    def card(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) == 13 and CNIC_RE.fullmatch(m.group(0)):
            return m.group(0)  # a CNIC, handled by the next step
        grouped = bool(re.fullmatch(r"\d{4}([ \-]?)\d{4}\1\d{4}\1\d{3,4}", m.group(0)))
        if 13 <= len(digits) <= 19 and (_luhn_ok(digits) or grouped):
            counts["card"] += 1
            return " __card__ "
        return m.group(0)

    def otp(m: re.Match) -> str:
        label = m.group(1).lower()
        if "pin" in label:
            counts["pin"] += 1
        elif "cvv" in label or "cvc" in label:
            counts["cvv"] += 1
        elif "password" in label or "passcode" in label or "passwd" in label:
            counts["password"] += 1
        else:
            counts["otp"] += 1
        return f"{m.group(1)}{m.group(2)}__otp__"

    def otp_tail(m: re.Match) -> str:
        counts["otp"] += 1
        return "__otp__"

    def cvv_value(m: re.Match) -> str:
        counts["cvv"] += 1
        return f"{m.group(1)}__cvv__"

    def password_value(m: re.Match) -> str:
        counts["password"] += 1
        return f"{m.group(1)}__password__"

    def bank_account_value(m: re.Match) -> str:
        counts["bank_account"] += 1
        return f"{m.group(1)}__bank_account__"

    # Labelled bank account values precede card matching so account numbers are
    # categorized correctly even when a long number happens to pass the Luhn check.
    text = BANK_ACCOUNT_VALUE_RE.sub(bank_account_value, text)
    # Order matters: cards (long) before CNIC (13 digits) before OTP (short).
    text = CARD_RE.sub(card, text)
    text = CNIC_RE.sub(cnic, text)
    text = OTP_RE.sub(otp, text)
    text = OTP_TRAILING_RE.sub(otp_tail, text)
    text = CVV_VALUE_RE.sub(cvv_value, text)
    text = PASSWORD_VALUE_RE.sub(password_value, text)
    return text, counts


# ---- phone numbers -----------------------------------------------------------
_PK_MOBILE = r"(?:(?:\+|00)?92[\s\-]?\(?0?\)?[\s\-]?|0)3\d{2}[\s\-]?\d{7}"
_PK_LANDLINE = r"0[1-9]\d{1,2}[\s\-]\d{6,8}"
_INTL = r"\+(?!92)\d{1,3}[\s\-]?\(?\d{1,4}\)?(?:[\s\-]?\d{2,4}){2,4}"
PHONE_RE = re.compile(rf"(?<![\d\w])(?:{_PK_MOBILE}|{_INTL}|{_PK_LANDLINE})(?![\d\w])")


def normalise_phone(raw: str) -> Optional[Dict[str, str]]:
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    plus = raw.strip().startswith("+")
    if digits.startswith("0092"):
        digits = digits[2:]
        plus = True
    if digits.startswith("92") and (plus or len(digits) in (12, 11, 10 + 2)):
        national = digits[2:].lstrip("0")
        if len(national) in (9, 10):
            kind = "mobile" if national.startswith("3") and len(national) == 10 else "landline"
            return {"normalized": "+92" + national, "country": "PK", "type": kind}
    if digits.startswith("0") and not plus:
        national = digits[1:]
        if national.startswith("3") and len(national) == 10:
            return {"normalized": "+92" + national, "country": "PK", "type": "mobile"}
        if 8 <= len(national) <= 10:
            return {"normalized": "+92" + national, "country": "PK", "type": "landline"}
        return None
    if plus and 8 <= len(digits) <= 15:
        return {"normalized": "+" + digits, "country": "INTL", "type": "unknown"}
    return None


# ---- currency amounts --------------------------------------------------------
_CUR_PKR = r"(?:rs\.?|pkr|rupees?|rupay[ae]?|rupey|rupye|₨|روپے|روپیہ|روپیے)"
_CUR_USD = r"(?:usd|us\$|\$|dollars?|ڈالر)"
_CUR_OTHER = r"(?:aed|sar|gbp|eur|usdt|£|€|dirhams?|riyals?)"
_MULT = r"(?:k|lakh|lac|lacs|lakhs|crore|karor|million|billion|hazar|hazaar|ہزار|لاکھ|کروڑ)"
_NUM = r"\d[\d,]*(?:\.\d+)?"
_CUR_ANY = f"(?:{_CUR_PKR}|{_CUR_USD}|{_CUR_OTHER})"
AMOUNT_RE = re.compile(
    rf"(?<![\w$])(?:"
    rf"(?P<c1>{_CUR_ANY})\s*(?P<n1>{_NUM})(?:\s*(?P<m1>{_MULT})\b)?"
    rf"|(?P<n2>{_NUM})\s*(?P<m2>{_MULT})?\s*(?P<c2>{_CUR_ANY})(?![\w])"
    rf"|(?P<n3>{_NUM})\s*(?P<m3>lakh|lac|lacs|lakhs|crore|karor|million|billion|hazar|hazaar|ہزار|لاکھ|کروڑ)\b"
    rf")",
    re.IGNORECASE,
)
_MULT_VALUE = {
    "k": 1e3, "hazar": 1e3, "hazaar": 1e3, "ہزار": 1e3,
    "lakh": 1e5, "lac": 1e5, "lacs": 1e5, "lakhs": 1e5, "لاکھ": 1e5,
    "crore": 1e7, "karor": 1e7, "کروڑ": 1e7,
    "million": 1e6, "billion": 1e9,
}


def _currency_code(tok: Optional[str]) -> Optional[str]:
    if not tok:
        return None
    t = tok.lower().rstrip(".")
    if re.fullmatch(_CUR_PKR, t, re.I) or t in ("rs",):
        return "pkr"
    if re.fullmatch(_CUR_USD, t, re.I) or t in ("$", "us$"):
        return "usd"
    return {"aed": "aed", "dirham": "aed", "dirhams": "aed", "sar": "sar", "riyal": "sar", "riyals": "sar",
            "gbp": "gbp", "£": "gbp", "eur": "eur", "€": "eur", "usdt": "usdt"}.get(t, t)


def parse_amount(m: re.Match) -> Dict[str, object]:
    g = m.groupdict()
    num = g["n1"] or g["n2"] or g["n3"]
    mult = (g["m1"] or g["m2"] or g["m3"] or "").lower()
    cur = _currency_code(g["c1"] or g["c2"])
    try:
        value = float(num.replace(",", ""))
    except ValueError:
        value = None
    if value is not None and mult:
        value *= _MULT_VALUE.get(mult, 1)
    if value is not None and value == int(value):
        value = int(value)
    return {"raw": m.group(0).strip(), "value": value, "currency": cur}


# ---- URL helpers --------------------------------------------------------------
def split_trailing_punct(url: str) -> Tuple[str, str]:
    stripped = url.rstrip(_TRAILING)
    # keep a closing bracket if the URL contains its opener (wikipedia style)
    if stripped.count("(") > stripped.count(")") and url[len(stripped):len(stripped) + 1] == ")":
        stripped += ")"
    return stripped, url[len(stripped):]


def normalise_url(raw: str) -> Dict[str, object]:
    """Lower-case scheme and host (paths are case-sensitive), report the domain."""
    m = re.match(r"^(?P<scheme>[a-z][a-z0-9+.\-]*://)?(?P<host>[^/?#:]+)(?P<rest>.*)$", raw, re.I | re.S)
    if not m:
        return {"raw": raw, "normalized": raw, "domain": "", "is_shortened": False}
    scheme = (m.group("scheme") or "").lower()
    host = m.group("host").lower()
    rest = m.group("rest")
    domain = host[4:] if host.startswith("www.") else host
    return {
        "raw": raw,
        "normalized": f"{scheme}{host}{rest}",
        "domain": domain,
        "is_shortened": domain in SHORTENERS,
        "has_scheme": bool(scheme),
    }


def _domain_ok(raw: str) -> bool:
    """Reject accidental matches such as 'go.to' with no path (too many false positives)."""
    host = re.sub(r"^[a-z]+://", "", raw, flags=re.I).split("/")[0].split("?")[0].split("#")[0]
    if host.lower().endswith(".to") and "/" not in raw and "://" not in raw:
        return False
    return True
