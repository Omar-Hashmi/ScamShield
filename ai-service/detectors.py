"""Evidence based, deliberately conservative scam assessments."""
from __future__ import annotations

import math
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse

from app.preprocessing import PREPROCESS_VERSION, preprocess_text
from module_5 import analyze_rules, find_pattern_evidence
from spam_classifier import classify_message

BRANDS = {
    "paypal": ("paypal.com",), "microsoft": ("microsoft.com",), "google": ("google.com",),
    "apple": ("apple.com",), "amazon": ("amazon.com", "amazon.co.uk"),
    "facebook": ("facebook.com",), "instagram": ("instagram.com",),
    "whatsapp": ("whatsapp.com",), "netflix": ("netflix.com",),
    "bankalfalah": ("bankalfalah.com",), "hbl": ("hbl.com",),
    "meezan": ("meezanbank.com",), "jazzcash": ("jazzcash.com.pk",),
    "easypaisa": ("easypaisa.com.pk",), "daraz": ("daraz.pk",),
}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "is.gd", "ow.ly", "rb.gy", "cutt.ly", "rebrand.ly"}
SUSPICIOUS_TLDS = {"zip", "mov", "click", "top", "work", "support", "country", "gq", "tk", "ml", "cf"}

PATTERNS = {
    "sensitive_data_request": re.compile(r"\b(?:send|share|reply with|provide|enter|submit|confirm|verify|update|tell (?:me|us)|give (?:me|us)|read (?:me|us|out)|reveal|what is your|please provide)\b.{0,70}\b(?:personal (?:information|details)|full name|date of birth|dob|social security|ssn|national id|id number|passport|cnic|phone number|mobile number|home address|email address|bank (?:account|details|number)|account number|card number|credit card|debit card|cvv|routing number|iban|otp|one[- ]time (?:password|code)|(?:whatsapp|message|verification|confirmation|security|sms) code|code we sent|code sent to you|pin|password|passcode|recovery code)\b|\b(?:personal (?:information|details)|full name|date of birth|dob|social security|ssn|national id|id number|passport|cnic|phone number|mobile number|home address|email address|bank (?:account|details|number)|account number|card number|credit card|debit card|cvv|routing number|iban|otp|one[- ]time (?:password|code)|(?:whatsapp|message|verification|confirmation|security|sms) code|code we sent|code sent to you|pin|password|passcode|recovery code)\b.{0,70}\b(?:send|share|reply|provide|enter|submit|confirm|verify|update|tell (?:me|us)|give (?:me|us)|read (?:me|us|out)|reveal)\b|(?:شناختی کارڈ|پاسپورٹ|موبائل نمبر|فون نمبر|گھر کا پتہ|ای میل|بینک تفصیلات|اکاؤنٹ نمبر|کارڈ نمبر|تاریخ پیدائش|او\s*ٹی\s*پی|پاس ورڈ).{0,50}(?:بھیجیں|بتائیں|شیئر|درج کریں|فراہم)|(?:بھیجیں|بتائیں|شیئر کریں|درج کریں|فراہم کریں).{0,50}(?:شناختی کارڈ|پاسپورٹ|موبائل نمبر|فون نمبر|گھر کا پتہ|ای میل|بینک تفصیلات|اکاؤنٹ نمبر|کارڈ نمبر|تاریخ پیدائش|او\s*ٹی\s*پی|پاس ورڈ)|\b(?:apna (?:naam|address|number|cnic|password)|date of birth)\b.{0,40}\b(?:bhejein|batayein|share karein|send karein)\b", re.I),
    "credential_request": re.compile(r"\b(send|share|reply with|provide|enter|confirm|verify|update|reset|tell (?:me|us)|read out)\b.{0,50}\b(otp|one[- ]time (?:password|code)|message code|verification code|confirmation code|sms code|pin|password|passcode|cvv|security code|login details|account details|cnic|national id)\b|\b(otp|one[- ]time (?:password|code)|message code|verification code|confirmation code|sms code|pin|password|passcode|cvv|security code)\b.{0,50}\b(send|share|reply|provide|enter|confirm|verify|update|tell (?:me|us)|read out)\b|(?:او\s*ٹی\s*پی|پن|پاس ورڈ|شناختی کارڈ).{0,45}(?:بھیجیں|بتائیں|شیئر|درج کریں|فراہم)|(?:بھیجیں|بتائیں|شیئر کریں|درج کریں|فراہم کریں).{0,45}(?:او\s*ٹی\s*پی|پن|پاس ورڈ|شناختی کارڈ)|\b(?:bhejein|bhejain|batayein|share karein|send karein)\b.{0,45}\b(?:otp|pin|password|cnic)\b|\b(?:otp|pin|password|cnic)\b.{0,45}\b(?:bhejein|bhejain|batayein|share karein|send karein)\b", re.I),
    "payment_request": re.compile(r"\b(pay|transfer|wire|deposit|send)\b.{0,45}\b(fee|tax|customs|delivery|fine|deposit|gift card|crypto|bitcoin|wallet|account)\b|\b(gift card|crypto|bitcoin|wallet address)\b|(?:رقم|فیس|ٹیکس|انعام).{0,35}(?:بھیجیں|ادا کریں|جمع|منتقل)|\b(?:fee|tax|raqm|paise)\b.{0,30}\b(?:bhejein|jama karein|ada karein)\b", re.I),
    "employment_fee_request": re.compile(r"\b(?:job|employment|hired|hiring|recruit(?:ment|ing)?|work[- ]from[- ]home|remote work)\b.{0,100}\b(?:registration|processing|training|application|placement|security|equipment|onboarding)?\s*(?:fee|deposit)\b|\b(?:pay|send|transfer|deposit)\b.{0,45}\b(?:registration|recruitment|training|application|placement|security|equipment|onboarding)\s+(?:fee|deposit)\b.{0,70}\b(?:job|employment|hired|hiring|work|recruit)\b", re.I),
    "authority_impersonation": re.compile(r"\b(bank|police|court|tax|customs|government|support team|security team|delivery company|microsoft|paypal|hbl|easypaisa|jazzcash)\b|بینک|پولیس|عدالت|حکومت|کسٹمز|\b(?:bank|police|hukoomat|idara)\b", re.I),
    "threat_or_urgency": re.compile(r"\b(within (?:\d+|\w+) (?:minutes?|hours?|days?)|immediately|urgent|final warning|suspended|will be closed|account will close|legal action|arrest warrant|expire[sd]? today)\b|فوری|فوراً|اکاؤنٹ بند|معطل|آج ہی|آخری موقع|\b(?:foran|abhi|aaj hi|band ho jayega)\b", re.I),
    "prize_lure": re.compile(r"\b(you (?:have )?won|winner|lottery|prize money|claim your (?:prize|reward)|free gift|cash reward)\b|انعام|لاٹری|جیت گئے|مبارک ہو|\b(?:inaam|lottery|inaam jeeta)\b", re.I),
    "secrecy_or_bypass": re.compile(r"\b(do not tell|keep this (?:secret|confidential)|bypass|ignore (?:the )?(?:warning|security)|install (?:this )?app)\b", re.I),
    "anti_scam_context": re.compile(r"\b(this (?:is|looks like) a scam|scam warning|do not (?:click|reply|pay|share)|don't (?:click|reply|pay|share)|never share your (?:otp|password|pin)|report (?:this|the message)|how to spot a scam|fraud awareness)\b|فراڈ|دھوکہ دہی|شیئر نہ کریں|لنک نہ کھولیں|\b(?:scam|fraud) ki nishani|\b(?:share na karein|link na kholein)\b", re.I),
}


SENSITIVE_TERMS = {
    "otp": r"\b(?:otp|one[ -]?time (?:password|passcode|code)|verification code|security code|sms code|message code|login code|whatsapp code)\b|او\s*ٹی\s*پی|ون ٹائم پاس ?ورڈ|تصدیقی کوڈ|سیکیورٹی کوڈ",
    "atm_pin": r"\b(?:atm\s*pin|pin(?: number| code)?)\b|اے\s*ٹی\s*ایم پن|اے ٹی ایم کا پن|پن کوڈ",
    "cvv": r"\b(?:cvv|cvc|card security code)\b|سی وی وی|کارڈ کا سیکیورٹی کوڈ",
    "password": r"\b(?:password|passcode|passphrase|login credentials|login details)\b|پاس ?ورڈ|خفیہ لفظ",
    "bank_details": r"\b(?:bank (?:account )?(?:details|information|number)|account number|account details|routing number|sort code)\b|بینک (?:اکاؤنٹ|کی) (?:تفصیلات|معلومات|نمبر)|اکاؤنٹ نمبر|بینک کی معلومات",
    "iban": r"\biban\b|آئی ?بان|بین الاقوامی اکاؤنٹ نمبر",
    "cnic": r"\b(?:cnic|national id|identity card|id card|identity number)\b|شناختی کارڈ|قومی شناختی کارڈ|شناختی نمبر|قومی شناختی نمبر",
    "payment_card": r"\b(?:credit|debit|bank) card(?: number| details| information)?\b|\bcard number\b|کریڈٹ کارڈ|ڈیبٹ کارڈ|بینک کارڈ|کارڈ نمبر|کارڈ کی تفصیلات",
    "financial_information": r"\b(?:financial (?:information|details)|account balance|wallet details|payment details|beneficiary details)\b|مالی (?:معلومات|تفصیلات)|والٹ کی تفصیلات|ادائیگی کی تفصیلات|رقم کی معلومات",
    "personal_identity": r"\b(?:date of birth|dob|passport number|social security number|ssn|home address|personal details)\b|تاریخ پیدائش|پاسپورٹ نمبر|گھر کا پتہ|ذاتی معلومات",
    "contact_information": r"\b(?:email address|phone number|mobile number|contact details|home address)\b|ای میل ایڈریس|فون نمبر|موبائل نمبر|رابطے کی معلومات|گھر کا پتہ",
}
SENSITIVE_REGEXES = {name: re.compile(pattern, re.I) for name, pattern in SENSITIVE_TERMS.items()}
DISCLOSURE_ACTION = re.compile(
    r"\b(?:send|share|provide|give|tell|ask|request|text|reply|forward|submit|enter|type|write|confirm|verify|read(?:\s+out)?|reveal|disclose|update|upload|scan)\b"
    r"|\b(?:what\s+is|what's|could\s+you\s+(?:send|share|give|tell)|would\s+you\s+(?:send|share|give|tell)|asking\s+for|need\s+you\s+to)\b"
    r"|\b(?:mujhe|hamen|hamein)\s+(?:bhej|bata|likh|share|send|provide)\w*\b"
    r"|\b(?:bhej(?:o|ein|ain|na|den|do)|bata(?:o|ein|en|na|den|do)|likh(?:o|ein|en)|share\s+karein|send\s+karein|dein|dijiye|batayein)\b"
    r"|بھیج(?:یں|و|دو|دیں)|بتا(?:ئیں|ؤ|دیں)|لکھ(?:یں|و)|شیئر\s*کریں|فراہم\s*کریں|درج\s*کریں|دے\s*دیں|دیں", re.I)
ANTI_SCAM = re.compile(
    r"\b(?:scam warning|fraud warning|phishing warning|this (?:is|looks like) a scam|how to (?:spot|avoid|report)|report (?:this|the message)|never share|do not (?:share|send|click|reply|pay)|don't (?:share|send|click|reply|pay)|dont (?:share|send|click|reply|pay)|fraud awareness|scam awareness)\b"
    r"|فراڈ سے بچیں|دھوکے سے بچیں|خبردار|مت\s+بھیجیں|ہرگز\s+نہ|شیئر\s+نہ\s+کریں|نہ\s+بتائیں|نہ\s+دیں|نہ\s+کھولیں"
    r"|\b(?:scam|fraud)\s+ki\s+nishani\b|\bfraud\s+se\s+bachne\b|\b(?:share|send|click|reply)\s+na\s+karein\b", re.I)

EXPLICIT_ANTI_SCAM = re.compile(
    r"\b(?:scam warning|fraud warning|phishing warning|this (?:is|looks like) a scam|"
    r"how to (?:spot|avoid|report)|report (?:this|the message)|fraud awareness|scam awareness|"
    r"fraud se bachne|scam ki nishani)\b|فراڈ سے بچیں|دھوکے سے بچیں", re.I)

JOB_CONTEXT = re.compile(r"\b(?:job|role|position|employment|hiring|recruit(?:ment|ing)?)\b", re.I)
REMOTE_WORK = re.compile(r"\b(?:work\s+from\s+home|remote(?:ly)?|from\s+anywhere|choose\s+your\s+own\s+hours|flexible\s+hours)\b", re.I)
HOURLY_PAY = re.compile(
    r"(?:[$£€]\s*(\d{2,4}(?:,\d{3})?(?:\.\d{1,2})?)\s*(?:/|per\s+)\s*hour|"
    r"\b(\d{2,4}(?:,\d{3})?(?:\.\d{1,2})?)\s*(?:usd|gbp|eur)\s*(?:/|per\s+)\s*hour\b)", re.I)
CODE_SHARING_REQUEST = re.compile(
    r"\b(?:send|share|forward|reply with|tell (?:me|us)|read(?:\s+out)?|text)\b.{0,35}"
    r"\b(?:your\s+|the\s+|this\s+)?(?:whatsapp\s+|verification\s+|security\s+|login\s+|sms\s+|message\s+)?code\b|"
    r"\b(?:whatsapp|verification|security|login|sms|message) code\b.{0,35}"
    r"\b(?:send|share|forward|reply|tell|read)\b", re.I)
SCORING_FEATURE_ORDER = (
    "sensitive_data_request", "credential_request", "payment_request", "employment_fee_request",
    "high_pay_remote_job", "authority_impersonation", "threat_or_urgency", "prize_lure", "secrecy_or_bypass",
)


def _high_pay_remote_job(text: str) -> bool:
    """Flag a narrow job-scam pattern as suspicious, without treating it as proof of fraud."""
    if not (JOB_CONTEXT.search(text) and REMOTE_WORK.search(text)):
        return False
    match = HOURLY_PAY.search(text)
    amount = next((value for value in match.groups() if value), None) if match else None
    try:
        return amount is not None and float(amount.replace(",", "")) >= 50
    except ValueError:
        return False


def _sensitive_request(text: str) -> tuple[bool, list[str]]:
    """Match a sensitive category only when a disclosure action occurs nearby."""
    actions = list(DISCLOSURE_ACTION.finditer(text))
    found: list[str] = []
    for category, pattern in SENSITIVE_REGEXES.items():
        for term in pattern.finditer(text):
            if any(
                abs(action.start() - term.start()) <= 100
                and not re.search(r"[.!?\n]", text[min(action.end(), term.end()):max(action.start(), term.start())])
                and not _negated_disclosure(text, action, term)
                for action in actions
            ):
                found.append(category)
                break
    return bool(found), sorted(set(found))


def _negated_disclosure(text: str, action: re.Match, term: re.Match) -> bool:
    """Avoid treating a direct warning such as 'never share your OTP' as a request."""
    prefix = text[max(0, action.start() - 28):action.start()]
    between = text[min(action.end(), term.end()):max(action.start(), term.start())]
    suffix = text[action.end():min(len(text), action.end() + 28)]
    if re.search(r"(?i)(?:\b(?:do\s+not|don't|dont|never|na|mat)\s*)$|(?:نہ|مت)\s*$", prefix):
        return True
    if re.search(r"(?i)\b(?:not|never|na|mat)\b|نہ|مت", between):
        return True
    return bool(re.search(r"(?i)\b(?:na\s+(?:karein|karen|karain)|mat\s+(?:karein|karen|karain))\b", suffix))


def _trigger_evidence(text: str, clean: str, features: dict, scored_features: set[str],
                      extracted_urls: list[dict], url_results: list[dict],
                      model: dict, sensitive_categories: list[str]) -> list[dict]:
    """Expose source sentences for the legacy signals that actually enter scoring."""
    rows: dict[str, dict] = {}

    def add(matches: list[dict[str, str]], signal: str | list[str], source: str = "detector") -> None:
        for match in matches:
            sentence = match["evidence"]
            row = rows.setdefault(sentence, {"source": source, "evidence": sentence,
                                             "signals": [], "matched_terms": []})
            signal_names = signal if isinstance(signal, list) else [signal]
            for signal_name in signal_names:
                if signal_name not in row["signals"]:
                    row["signals"].append(signal_name)
            term = match.get("matched_text", "")
            if term and term not in row["matched_terms"]:
                row["matched_terms"].append(term)

    for name in (feature for feature in SCORING_FEATURE_ORDER if feature in scored_features):
        pattern = PATTERNS.get(name)
        if pattern:
            matches = find_pattern_evidence(text, pattern, limit=1)
            processed_matches = find_pattern_evidence(clean, pattern, limit=1) if not matches else []
            add(matches or processed_matches, name, "detector" if matches else "preprocessed_text")
            if name == "sensitive_data_request" and not matches and not processed_matches:
                for category in sensitive_categories:
                    term_pattern = SENSITIVE_REGEXES.get(category)
                    if term_pattern:
                        term_matches = find_pattern_evidence(text, term_pattern, limit=1)
                        add(term_matches or find_pattern_evidence(clean, term_pattern, limit=1), name)
        elif name == "high_pay_remote_job":
            for pattern in (JOB_CONTEXT, REMOTE_WORK, HOURLY_PAY):
                matches = find_pattern_evidence(text, pattern, limit=1)
                add(matches or find_pattern_evidence(clean, pattern, limit=1), name,
                    "detector" if matches else "preprocessed_text")

    if features.get("anti_scam_context"):
        matches = find_pattern_evidence(text, ANTI_SCAM, limit=1)
        add(matches or find_pattern_evidence(clean, ANTI_SCAM, limit=1), "anti_scam_context", "protective_context")

    for item, result in zip(extracted_urls[:5], url_results):
        raw_url = item.get("raw") or item.get("normalized") or ""
        if not raw_url:
            continue
        url_features = result.get("signals", {}).get("features", {})
        labels = [name for name, enabled in url_features.items() if enabled]
        labels = labels or ["url_structure_checked"]
        found = find_pattern_evidence(text, re.compile(re.escape(raw_url), re.IGNORECASE), limit=1)
        if found:
            add(found, labels, "url")
        else:
            add([{"matched_text": raw_url, "evidence": raw_url}], labels, "url")

    if model.get("applicable"):
        row = {"source": "sms_model", "signals": ["English SMS classifier"],
               "matched_terms": [],
               "evidence": ("The classifier assessed the full message as a whole and does not provide "
                            "sentence-level explanations. Estimated spam match: "
                            f"{round(model.get('spam_probability', 0) * 100)}%.")}
        rows[f"__sms_model_{len(rows)}"] = row

    sender = re.search(r"(?im)^\s*from:.*?@([^\s>]+)", text)
    reply = re.search(r"(?im)^\s*reply-to:.*?@([^\s>]+)", text)
    if sender and reply and sender.group(1).strip(".>").lower() != reply.group(1).strip(".>").lower():
        sender_domain = sender.group(1).strip(".>").lower()
        reply_domain = reply.group(1).strip(".>").lower()
        row = {"source": "email_headers", "signals": ["from_reply_to_mismatch"],
               "matched_terms": [f"From domain: {sender_domain}", f"Reply-To domain: {reply_domain}"],
               "evidence": f"The From domain ({sender_domain}) differs from the Reply-To domain ({reply_domain})."}
        rows[f"__email_headers_{len(rows)}"] = row

    return list(rows.values())[:10]


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(value, 30))
        return 1 / (1 + z)
    z = math.exp(max(value, -30))
    return z / (1 + z)


def _logit(probability: float) -> float:
    p = min(0.999, max(0.001, probability))
    return math.log(p / (1 - p))


def _result(probability: float | None, reasons: list[str], *, evidence: int = 0,
            language: str | None = None, confidence_cap: float = 0.85,
            signals: dict | None = None) -> dict:
    if probability is None:
        return {"verdict": "unknown", "risk_score": None, "confidence": 0.0,
                "language": language, "reasons": reasons,
                "signals": {"evidence_count": evidence, **(signals or {})}}
    risk = round(min(0.99, max(0.01, probability)), 4)
    verdict = "scam" if risk >= 0.78 else "suspicious" if risk >= 0.38 else "safe"
    # Confidence describes the amount and quality of evidence, separately from scam probability.
    confidence = min(confidence_cap, 0.18 + 0.13 * min(evidence, 4))
    return {"verdict": verdict, "risk_score": round(risk * 100), "confidence": round(confidence, 2),
            "language": language, "reasons": reasons or ["No strong scam indicators were found in the submitted content."],
            "signals": {"evidence_count": evidence, **(signals or {})}}


def analyze_url(url: str, metadata: dict | None = None) -> dict:
    meta = metadata or {}
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower().strip(".")
    labels = host.split(".")
    reasons: list[str] = []
    features: dict[str, bool] = {}
    points = 0.0

    def flag(name: str, condition: bool, weight: float, explanation: str) -> None:
        nonlocal points
        if condition:
            features[name] = True
            points += weight
            reasons.append(explanation)

    flag("url_credentials", bool(meta.get("has_credentials") or parsed.username or parsed.password), 2.3,
         "The address contains user information before the host, a common way to disguise the real destination.")
    flag("ip_host", bool(meta.get("is_ip_host")) or bool(re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host)), 1.8,
         "The link uses a raw IP address instead of a recognizable domain.")
    flag("punycode", bool(meta.get("is_punycode")) or "xn--" in host, 1.5,
         "The domain uses internationalized Punycode; verify it carefully for lookalike characters.")
    flag("shortener", host in SHORTENERS, 0.7,
         "The link is shortened, so its final destination is hidden from this check.")
    flag("suspicious_tld", bool(labels and labels[-1] in SUSPICIOUS_TLDS), 0.55,
         "The domain ends in a TLD frequently abused in unsolicited links; this alone is not proof of fraud.")
    flag("credential_path", bool(re.search(r"login|signin|verify|secure|password|wallet|recover|confirm", parsed.path, re.I)), 0.5,
         "The URL path refers to sign-in, verification, or account recovery.")
    flag("excessive_subdomains", len(labels) >= 5, 0.65,
         "The hostname has an unusually deep subdomain chain that can obscure its registered domain.")

    for brand, official_domains in BRANDS.items():
        if brand in host and not any(host == domain or host.endswith("." + domain) for domain in official_domains):
            features["brand_domain_mismatch"] = True
            points += 1.8
            reasons.append(f"The hostname mentions {brand.title()} but is not one of its known official domains.")
            break
        if len(brand) >= 5 and any(SequenceMatcher(None, label, brand).ratio() >= 0.84 and label != brand for label in labels[:-1]):
            features["brand_lookalike"] = True
            points += 1.5
            reasons.append(f"A hostname label resembles the {brand.title()} name but is spelled differently.")
            break

    if features.get("brand_domain_mismatch") and features.get("credential_path"):
        points += 1.4
    if features.get("url_credentials") and features.get("brand_domain_mismatch"):
        points += 1.2

    if not reasons:
        reasons.append("No obvious URL structure warning was found. This check does not query live threat-intelligence or domain reputation sources.")
    else:
        reasons.append("This is a structural link check only; the destination was not opened and live reputation was not queried.")
    # Smooth evidence into a risk estimate. Reputation is unavailable, so confidence is intentionally capped.
    return _result(_sigmoid(-2.35 + points), reasons, evidence=len(features), confidence_cap=0.62,
                   signals={"method": "url_structure", "features": features, "live_reputation_checked": False,
                            "hostname": host})


def analyze_text(text: str | None, *, channel: str = "message", confidence_cap: float = 0.82,
                 extra_evidence: int = 0, extra_reasons: list[str] | None = None,
                 model_allowed: bool = True) -> dict:
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    module_5_evidence = analyze_rules(text)
    source = "ocr" if channel == "screenshot" else "text"
    prepared = preprocess_text(text, source=source, redact_sensitive=False, max_chars=20_000)
    clean = prepared["clean_text"] or text
    language = prepared["language"]["code"]
    tokens = prepared["tokens"]
    sensitive_request, sensitive_categories = _sensitive_request(f"{clean} {text}")
    if CODE_SHARING_REQUEST.search(f"{clean} {text}"):
        sensitive_request = True
        sensitive_categories = sorted(set(sensitive_categories) | {"otp"})
    if len(tokens) < 3 and not sensitive_request and not any(PATTERNS[k].search(clean) for k in
                                   ("credential_request", "payment_request", "prize_lure", "threat_or_urgency")):
        return _result(None, ["There is too little message context to assess scam risk. Include the full message and sender details."],
                       language=language, signals={"method": "text", "channel": channel, "preprocessing": PREPROCESS_VERSION,
                                                   "module_5": module_5_evidence, "trigger_evidence": []})

    reasons: list[str] = []
    # Run detectors against submitted text as well as normalized text: normalization can
    # deliberately protect sensitive entities or rewrite spellings before classification.
    features = {name: bool(pattern.search(clean) or pattern.search(text)) for name, pattern in PATTERNS.items()}
    features["high_pay_remote_job"] = _high_pay_remote_job(f"{clean} {text}")
    features["sensitive_data_request"] = sensitive_request
    features["credential_request"] = sensitive_request and bool(set(sensitive_categories) & {"otp", "atm_pin", "cvv", "password"})
    features["anti_scam_context"] = bool(ANTI_SCAM.search(clean) or ANTI_SCAM.search(text))
    if features["anti_scam_context"]:
        explicit_warning = bool(EXPLICIT_ANTI_SCAM.search(clean) or EXPLICIT_ANTI_SCAM.search(text))
        if explicit_warning or not sensitive_request:
            # Discount quoted scam wording in explicit awareness content and standalone
            # protective messages. A generic link warning cannot cancel a direct request
            # for identity or account information elsewhere in the same message.
            for name in ("sensitive_data_request", "credential_request", "payment_request", "threat_or_urgency", "prize_lure"):
                features[name] = False
            reasons.append("The text appears to warn about scams or advise against sharing/clicking, so quoted scam language was discounted.")
        else:
            # The warning is unrelated to the unnegated request for sensitive information.
            features["anti_scam_context"] = False

    weights = {
        "sensitive_data_request": 4.2,
        "credential_request": 2.15, "payment_request": 1.15, "employment_fee_request": 2.7,
        "high_pay_remote_job": 1.65,
        "authority_impersonation": 0.45, "threat_or_urgency": 0.7,
        "prize_lure": 0.8, "secrecy_or_bypass": 1.2,
    }
    scored_features = {name for name, active in features.items() if active and name in weights}
    rule_log_odds = sum(weights.get(name, 0) for name, active in features.items() if active)
    evidence = sum(bool(features.get(name)) for name in weights)
    if features["sensitive_data_request"]:
        # This broader signal subsumes the narrower OTP/password request check.
        features["credential_request"] = False
    explanations = {
        "sensitive_data_request": "It asks for sensitive personal, identity, contact, or financial information; direct collection requests are treated as high risk.",
        "credential_request": "It asks the recipient to provide a password, one-time code, payment code, or identity detail.",
        "payment_request": "It asks for money or a transfer using a tactic commonly found in payment scams.",
        "employment_fee_request": "It asks for an upfront fee or deposit to get a job; legitimate employers generally do not charge applicants to secure employment.",
        "high_pay_remote_job": "It combines a remote-work job approach with unusually high hourly pay; verify the employer and role through independently found contact details.",
        "authority_impersonation": "It invokes a bank, government body, or support team; verify the sender independently.",
        "threat_or_urgency": "It uses a deadline or threat to pressure a quick decision.",
        "prize_lure": "It promises a prize or reward that may be used to prompt payment or disclosure.",
        "secrecy_or_bypass": "It encourages secrecy or bypassing a security warning.",
    }
    for name, active in features.items():
        if active and name != "anti_scam_context":
            reasons.append(explanations.get(name, name.replace("_", " ").capitalize() + " pattern detected."))
    if sensitive_categories and features["sensitive_data_request"]:
        reasons.append("Sensitive information categories involved: " + ", ".join(sensitive_categories) + ".")

    # Apply the SMS corpus only when there is enough English message evidence. It is not an email,
    # phone-reputation, URL-reputation, or multilingual scam dataset.
    email_headers = re.search(r"(?im)^\s*(from|reply-to|return-path|subject):", text)
    model = classify_message(clean) if model_allowed and channel == "message" and not email_headers else {"applicable": False}
    model_log_odds = 0.0
    if model.get("applicable"):
        coverage = model.get("vocabulary_coverage", 0.0)
        reliability = min(0.55, 0.55 * min(coverage * 1.5, 1.0))
        model_log_odds = _logit(model["spam_probability"]) * reliability
        evidence += 1
        reasons.append("A supervised Naive Bayes model trained on labeled English SMS examples contributed to the estimate.")
    elif channel == "message":
        reasons.append("The bundled training data is English SMS; it was not used as a classifier for this language or message format.")

    extracted_urls = prepared["entities"]["urls"]
    url_results = [analyze_url(item["normalized"]) for item in extracted_urls[:5]]
    if url_results:
        strongest_url = max(url_results, key=lambda result: result["risk_score"] or 0)
        url_risk = (strongest_url["risk_score"] or 50) / 100
        # A URL is one piece of evidence; it cannot dominate a message by itself.
        rule_log_odds += max(-0.4, min(1.1, _logit(url_risk) * 0.35))
        evidence += max((len(r["signals"]["features"]) > 0 for r in url_results), default=False)
        if strongest_url["signals"]["features"]:
            reasons.append("The message contains a link with structural warning signs.")
        else:
            reasons.append("A link was detected; its live reputation was not checked.")

    if features["anti_scam_context"]:
        rule_log_odds -= 2.0
        model_log_odds *= 0.15
    probability = _sigmoid(model_log_odds + rule_log_odds - 1.55)
    if features["sensitive_data_request"]:
        # Per the product rule, a direct request to disclose sensitive data is a scam verdict;
        # the unrelated SMS model must not dilute that explicit behavior.
        probability = max(probability, 0.90)
    elif features["employment_fee_request"]:
        probability = max(probability, 0.85)
    elif features["payment_request"] or features["threat_or_urgency"]:
        # A low-risk SMS-model match must not erase a direct payment or pressure signal.
        probability = max(probability, 0.40)

    if email_headers:
        evidence += 1
        reasons.append("Email headers were detected in the pasted content; sender authentication and mailbox reputation were not checked.")
        sender = re.search(r"(?im)^\s*from:.*?@([^\s>]+)", text)
        reply = re.search(r"(?im)^\s*reply-to:.*?@([^\s>]+)", text)
        if sender and reply and sender.group(1).strip(".>").lower() != reply.group(1).strip(".>").lower():
            probability = _sigmoid(_logit(probability) + 0.9)
            reasons.append("The From and Reply-To domains differ; verify the sender through a separate trusted channel.")
    if not reasons:
        reasons.append("No strong scam indicators were found in the submitted content.")
    if extra_reasons:
        reasons.extend(extra_reasons)
    evidence += extra_evidence
    trigger_evidence = _trigger_evidence(text, clean, features, scored_features,
                                         extracted_urls, url_results, model, sensitive_categories)
    score_sentences = {item["evidence"] for item in trigger_evidence}
    for rule_hit in module_5_evidence["rule_hits"]:
        if rule_hit.get("evidence") in score_sentences:
            # Keep the additional rule match and matched phrase, while avoiding
            # duplicating the same source sentence in the API result.
            rule_hit["evidence"] = ""
    signals = {
        "method": "text_evidence_and_sms_model" if model.get("applicable") else "text_evidence",
        "channel": channel,
        "features": features,
        "detected_categories": sensitive_categories if features["sensitive_data_request"] else [],
        "model_applicable": bool(model.get("applicable")),
        "model_probability": model.get("spam_probability"),
        "preprocessing_version": PREPROCESS_VERSION,
        "url_checks": [r["signals"] for r in url_results],
        "module_5": module_5_evidence,
        "trigger_evidence": trigger_evidence,
    }
    return _result(probability, reasons, evidence=evidence, language=language,
                   confidence_cap=confidence_cap, signals=signals)


def analyze_phone(phone: str, context: str, metadata: dict | None = None) -> dict:
    details = metadata or {}
    if not context.strip():
        return _result(None, ["A phone number by itself does not reveal whether its owner is a scammer. Add what the caller said or asked you to do; no caller-reputation lookup is configured."],
                       signals={"method": "phone_context_required", "country": details.get("country"),
                                "kind": details.get("kind"), "number_reputation_checked": False})
    result = analyze_text(context, channel="call_context", confidence_cap=0.62, model_allowed=False)
    result["signals"].update({"method": "phone_and_call_context", "country": details.get("country"),
                              "kind": details.get("kind"), "number_reputation_checked": False})
    result["reasons"].append("The number itself was not reputation-checked; this assessment uses only your description of the call.")
    return result


def analyze_screenshot_text(text: str, ocr_confidence: float) -> dict:
    if not text.strip():
        return _result(None, ["No readable message text was found in the screenshot. Try a clearer image or paste the message."],
                       signals={"method": "screenshot_ocr", "ocr_confidence": round(ocr_confidence, 2)})
    result = analyze_text(text, channel="screenshot", confidence_cap=0.58, model_allowed=False)
    if result["risk_score"] is not None:
        result["confidence"] = round(min(result["confidence"], max(0.12, ocr_confidence * 0.62)), 2)
    result["signals"].update({"method": "screenshot_ocr", "ocr_confidence": round(ocr_confidence, 2),
                              "ocr_text_retained": False})
    result["reasons"].append("Screenshot OCR can misread text; confirm important details against the original message.")
    return result
