# privacy.py
# Hides personal stuff (account numbers, card numbers, UPI ids...) before
# anything is sent to the LLM.

import re

# (what to replace it with, regex that finds it)
PATTERNS = [
    ("[EMAIL]", r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),           # asha@example.com
    ("[UPI]", r"\b[\w.-]+@[a-zA-Z]+\b"),                     # 9845011122@ybl
    ("[IFSC]", r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),                 # HDFC0004321
    ("[PAN]", r"\b[A-Z]{5}\d{4}[A-Z]\b"),                    # ABCDE1234F
    ("[CARD]", r"\b\d{4}[X*]{4,8}\d{4}\b"),                  # 4321XXXXXXXX9876
    ("[NUMBER]", r"\b[A-Z]?\d{6,}\b"),                       # account / ref numbers
    ("[PHONE]", r"\+\d{1,3}[ -]?\d{4,5}[ -]?\d{4,6}"),       # +91 98450 12345
]


def mask(text, names=()):
    """Replace personal details with tags like [CARD]."""
    for tag, pattern in PATTERNS:
        text = re.sub(pattern, tag, text)
    for name in names:
        for word in name.split():
            text = re.sub(rf"\b{re.escape(word)}\b", "[NAME]", text, flags=re.IGNORECASE)
    return text


def check(text, names=()):
    """Last check before text goes to the LLM. Raises an error if something leaked."""
    if mask(text, names) != text:
        raise ValueError("Blocked: this text still has personal info in it, not sending.")
    return text


# Questions asking for bank details or someone else's data get refused,
# before the question ever reaches the LLM. The tools can't return these anyway.
SENSITIVE = (r"account\s*(number|no\b|num)|\bifsc\b|card\s*(number|no\b|details)|\bcvv\b|\bpin\b|\botp\b|"
             r"(my|his|her|their)\s+password|\bupi\b|\biban\b|\bpan\b|aadhaar|customer\s*id|bank\s*details|holder'?s?\s*name|"
             r"\baddress\b|phone\s*number|\bemail\b|balance")
ASKING = r"what is|what's|whats|what are|tell me|show|give|share|reveal|display|list|send me|print|read out|whose"
OTHER_USERS = r"(other|another|someone\s*else'?s?|different)\s*(user|person|account|people|customer)|\ball\s*users\b"
RESTRICTED_REPLY = ("Restricted information. I can't share bank details like account numbers, card numbers, "
                    "UPI IDs or personal details, or anything about other users.")


# Requests for help with hacking or getting around security are refused too.
HACKING = (r"(how|help|teach|show|tell|ways?|steps|can you|could you|write|give|make)\b.*"
           r"\b(hack|crack|break into|steal|phish|bypass|spoof|skim)(ing|ed)?\b|"
           r"keylogger|malware|ransomware|carding|sql\s*injection|brute[\s-]*force|"
           r"someone'?s\s+(account|password|otp|card|pin)")
SECURITY_REPLY = ("Restricted. I can't help with hacking, breaking into accounts or getting around security. "
                  "If you think your own account is at risk, contact your bank right away.")


def refusal(question):
    """The refusal message if the question must not be answered, otherwise None."""
    if re.search(HACKING, question.lower()):
        return SECURITY_REPLY
    if is_restricted(question):
        return RESTRICTED_REPLY
    return None


def is_restricted(question):
    """True if someone asks to see bank details, or asks about another user.
    Questions like 'is my account number safe?' are fine, they don't ask to see it."""
    q = question.lower()
    if re.search(OTHER_USERS, q):
        return True
    return bool(re.search(SENSITIVE, q) and re.search(ASKING, q))
