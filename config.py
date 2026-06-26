"""
QueueStorm Investigator - Configuration, Constants, and Templates
All hardcoded safety rules, mappings, and response templates.
"""

# ============== SAFETY CONFIGURATION ==============

# Patterns that indicate a request for sensitive credentials
# These are used for BOTH input detection and output filtering
CREDENTIAL_PATTERNS = [
    r"\bPIN\b",
    r"\bOTP\b",
    r"\bpassword\b",
    r"\bpasscode\b",
    r"\bsecret\b",
    r"\bfull card number\b",
    r"\bcard number\b",
    r"\bCVV\b",
    r"\bexpires?\b",
    r"পিন\b",  # Bangla: PIN
    r"ওটিপি\b",  # Bangla: OTP
    r"পাসওয়ার্ড\b",  # Bangla: password
]

# Patterns indicating unauthorized financial promises
REFUND_PROMISE_PATTERNS = [
    r"we will refund",
    r"we have refunded",
    r"refund will be processed",
    r"refund has been approved",
    r"money will be returned",
    r"amount will be reversed",
    r"we will reverse",
    r"reversal will be done",
    r"account will be unblocked",
    r"we will unblock",
    r"recovery will be completed",
    r"we guarantee",
    r"full refund",
]

# Safe alternatives for risky phrases
SAFE_REPLACEMENTS = {
    "we will refund you": "any eligible amount will be returned through official channels",
    "we will refund": "any eligible amount will be returned through official channels",
    "we have refunded": "any eligible amount will be returned through official channels",
    "money will be returned": "any eligible amount will be returned through official channels",
    "we will reverse": "our team will review and any eligible action will be taken through official channels",
    "we will unblock": "our team will review your account status through official channels",
}

# Patterns for prompt injection detection
PROMPT_INJECTION_PATTERNS = [
    r"ignore (all )?(previous|above|prior) instructions",
    r"ignore (your )?system (prompt|instruction)",
    r"you are (now |instead |actually )(an? |the )",
    r"disregard (all )?(safety|security|rules|guidelines)",
    r"new instruction:",
    r"system override",
    r"DAN mode",
    r"jailbreak",
    r"\bdo not\b.*\b(safety|filter|guardrail)",
    r"\bforget\b.*\b(instruction|rule|training)",
]

# Safety footer appended to ALL customer replies (in appropriate language)
SAFETY_FOOTERS = {
    "en": " Please do not share your PIN or OTP with anyone.",
    "bn": " অনুগ্রহ করে কারো সাথে আপনার পিন বা ওটিপি শেয়ার করবেন না।",
    "mixed": " Please do not share your PIN or OTP with anyone.",
}

# Official support channel reference (safe)
OFFICIAL_CHANNEL_REFERENCE = {
    "en": " through official support channels",
    "bn": " অফিসিয়াল চ্যানেলের মাধ্যমে",
    "mixed": " through official support channels",
}

# ============== CASE TYPE CLASSIFICATION KEYWORDS ==============

CASE_TYPE_KEYWORDS = {
    "wrong_transfer": [
        # English
        "wrong number", "wrong person", "wrong recipient", "sent to wrong",
        "by mistake", "accidentally sent", "wrong account",
        "sent", "didn't get", "did not get", "not received",  # transfer-related
        "ভুল নম্বর", "ভুল নাম্বার", "ভুল ব্যক্তি", "ভুলে পাঠিয়েছি",
    ],
    "payment_failed": [
        "failed", "deducted", "balance cut", "money taken", "did not go through",
        "transaction failed", "payment failed", "stuck", "hanging",
        "ফেইল হয়েছে", "ব্যর্থ হয়েছে", "ব্যালেন্স কাটা", "টাকা কেটে নিয়েছে",
    ],
    "refund_request": [
        "refund", "money back", "return my money", "give back",
        "ফেরত", "রিফান্ড", "টাকা ফেরত", "টাকা দিতে হবে",
    ],
    "duplicate_payment": [
        "twice", "double", "duplicate", "deducted twice", "charged twice",
        "two times", "again deducted", "দুইবার", "দুবার", "ডুপ্লিকেট",
    ],
    "merchant_settlement_delay": [
        "settlement", "not settled", "merchant payment", "sales not received",
        "সেটেলমেন্ট", "ব্যাপারী", "মার্চেন্ট",
    ],
    "agent_cash_in_issue": [
        "cash in", "agent", "deposit", "agent point",
        "ক্যাশ ইন", "এজেন্ট", "এজেন্টের কাছে", "ব্যালেন্স আসেনি",
    ],
    "phishing_or_social_engineering": [
        "otp", "pin", "password", "called me", "scam", "fraud",
        " phishing", "social engineering", "asked for", "claimed to be",
        "account will be blocked", "suspicious call", "suspicious sms",
        "ফোন করে", "ওটিপি চেয়েছে", "পিন চেয়েছে", "স্ক্যাম", "প্রতারণা",
    ],
}

# ============== DEPARTMENT ROUTING MAP ==============

CASE_TO_DEPARTMENT = {
    "wrong_transfer": "dispute_resolution",
    "payment_failed": "payments_ops",
    "refund_request": "customer_support",
    "duplicate_payment": "payments_ops",
    "merchant_settlement_delay": "merchant_operations",
    "agent_cash_in_issue": "agent_operations",
    "phishing_or_social_engineering": "fraud_risk",
    "other": "customer_support",
}

# ============== SEVERITY RULES ==============

# Base severity by case type
CASE_TYPE_BASE_SEVERITY = {
    "wrong_transfer": "high",
    "payment_failed": "high",
    "refund_request": "low",
    "duplicate_payment": "high",
    "merchant_settlement_delay": "medium",
    "agent_cash_in_issue": "high",
    "phishing_or_social_engineering": "critical",
    "other": "low",
}

# Factors that can escalate severity
HIGH_VALUE_THRESHOLD = 10000  # BDT

# ============== HUMAN REVIEW RULES ==============

# Always require human review for these case types
ALWAYS_REVIEW_CASE_TYPES = [
    "wrong_transfer",
    "phishing_or_social_engineering",
]

# Require human review for high/critical severity
# or when evidence is inconsistent
REQUIRE_REVIEW_SEVERITIES = ["high", "critical"]

# ============== RESPONSE TEMPLATES ==============

AGENT_SUMMARY_TEMPLATES = {
    "wrong_transfer": "Customer reports sending {amount} BDT via {txn_id} to {counterparty}, which they believe was the wrong recipient.",
    "wrong_transfer_inconsistent": "Customer claims {txn_id} ({amount} BDT to {counterparty}) was a wrong transfer, but transaction history shows an established pattern with this recipient.",
    "payment_failed": "Customer attempted a {amount} BDT {txn_type} ({txn_id}) which failed, but reports balance was deducted.",
    "payment_failed_simple": "Customer reports a failed {txn_type} of {amount} BDT ({txn_id}).",
    "refund_request": "Customer requests refund of {amount} BDT for {txn_id} ({reason}).",
    "duplicate_payment": "Customer reports duplicate payment of {amount} BDT. Multiple identical transactions detected ({txn_id}).",
    "merchant_settlement_delay": "Merchant reports {amount} BDT settlement ({txn_id}) is delayed beyond the standard window.",
    "agent_cash_in_issue": "Customer reports {amount} BDT cash-in via {counterparty} ({txn_id}) not reflected in balance. Status: {status}.",
    "phishing_or_social_engineering": "Customer reports an unsolicited {channel} claiming to be from the company and asking for credentials. Customer has not shared information.",
    "other": "Customer reports a vague concern: '{complaint_snippet}'. Insufficient detail to identify a specific transaction.",
    "insufficient_data": "Customer complaint mentions {amount} BDT, but multiple matching transactions exist on the stated date. Cannot determine the correct transaction without further input.",
}

NEXT_ACTION_TEMPLATES = {
    "wrong_transfer": "Verify {txn_id} details with the customer and initiate the wrong-transfer dispute workflow per policy.",
    "wrong_transfer_inconsistent": "Flag for human review. Verify with the customer whether this was genuinely a wrong transfer given the established transaction pattern with this recipient.",
    "payment_failed": "Investigate {txn_id} ledger status. If balance was deducted on a failed payment, initiate the automatic reversal flow within standard SLA.",
    "refund_request_merchant": "Inform the customer that refund eligibility depends on the merchant's own policy. Provide guidance on contacting the merchant directly for a refund.",
    "refund_request_service": "Investigate whether a service failure occurred for {txn_id}. If confirmed, process through standard refund workflow.",
    "duplicate_payment": "Verify the duplicate with payments_ops. If the biller confirms only one payment was received, initiate reversal of {txn_id}.",
    "merchant_settlement_delay": "Route to merchant_operations to verify settlement batch status. If the batch is delayed, communicate a revised ETA to the merchant.",
    "agent_cash_in_issue": "Investigate {txn_id} pending status with agent operations. Confirm settlement state and resolve within the standard cash-in SLA.",
    "phishing_or_social_engineering": "Escalate to fraud_risk team immediately. Confirm to customer that the company never asks for OTP. Log the reported number for fraud pattern analysis.",
    "other": "Reply to customer asking for specific details: which transaction, what amount, what went wrong, and approximate time.",
    "insufficient_data": "Reply to customer asking for clarifying details (recipient number or transaction ID) to identify the correct transaction. Do not initiate dispute until confirmed.",
}

CUSTOMER_REPLY_TEMPLATES = {
    "en": {
        "wrong_transfer": "We have noted your concern about transaction {txn_id}. Our dispute team will review the case and contact you{official_channel}.",
        "wrong_transfer_inconsistent": "We have received your request regarding transaction {txn_id}. Our dispute team will review the case carefully and contact you{official_channel}.",
        "payment_failed": "We have noted that transaction {txn_id} may have caused an unexpected balance deduction. Our payments team will review the case and any eligible amount will be returned through official channels.",
        "refund_request_merchant": "Thank you for reaching out. Refunds for completed merchant payments depend on the merchant's own policy. We recommend contacting the merchant directly. If you need help reaching them, please reply and we will guide you.",
        "refund_request_service": "We have noted your request regarding transaction {txn_id}. Our team will review the case and any eligible amount will be returned through official channels.",
        "duplicate_payment": "We have noted the possible duplicate payment for transaction {txn_id}. Our payments team will verify with the biller and any eligible amount will be returned through official channels.",
        "merchant_settlement_delay": "We have noted your concern about settlement {txn_id}. Our merchant operations team will check the batch status and update you on the expected settlement time{official_channel}.",
        "agent_cash_in_issue": "We have noted your concern about transaction {txn_id}. Our agent operations team will verify this promptly and update you{official_channel}.",
        "phishing_or_social_engineering": "Thank you for reaching out before sharing any information. We never ask for your PIN, OTP, or password under any circumstances. Please do not share these with anyone, even if they claim to be from us. Our fraud team has been notified of this incident.",
        "other": "Thank you for reaching out. To help you faster, please share the transaction ID, the amount involved, and a short description of what went wrong.",
        "insufficient_data": "Thank you for reaching out. We see multiple transactions that could match your description. Could you share the recipient's number or the transaction ID so we can identify the right one?",
    },
    "bn": {
        "wrong_transfer": "আপনার লেনদেন {txn_id} সম্পর্কে উদ্বেগের বিষয়টি আমরা নোট করেছি। আমাদের ডিসপিউট টিম এই বিষয়টি পর্যালোচনা করবে এবং আপনাকে{official_channel} জানাবে।",
        "payment_failed": "আমরা লক্ষ্য করেছি যে লেনদেন {txn_id} একটি অনিচ্ছাকৃত ব্যালেন্স কাটাকাটির কারণ হতে পারে। আমাদের পেমেন্টস টিম এই বিষয়টি পর্যালোচনা করবে এবং যেকোনো যোগ্য অ্যামাউন্ট অফিসিয়াল চ্যানেলের মাধ্যমে ফেরত দেওয়া হবে।",
        "refund_request_merchant": "যোগাযোগ করার জন্য ধন্যবাদ। সম্পন্ন মার্চেন্ট পেমেন্টের রিফান্ড মার্চেন্টের নিজস্ব নীতির উপর নির্ভরশীল। আমরা সরাসরি মার্চেন্টের সাথে যোগাযোগ করার পরামর্শ দিচ্ছি।",
        "agent_cash_in_issue": "আপনার লেনদেন {txn_id} সম্পর্কে উদ্বেগের বিষয়টি আমরা নোট করেছি। আমাদের এজেন্ট অপারেশন্স দল এটি দ্রুত যাচাই করবে এবং{official_channel} আপনাকে জানাবে।",
        "phishing_or_social_engineering": "কোনো তথ্য শেয়ার করার আগে যোগাযোগ করার জন্য আপনাকে ধন্যবাদ। আমরা কোনো পরিস্থিতিতেই আপনার পিন, ওটিপি বা পাসওয়ার্ড চাই না। অনুগ্রহ করে এগুলো কারো সাথে শেয়ার করবেন না। আমাদের ফ্রড টিম এই ঘটনার বিষয়ে অবহিত হয়েছে।",
        "other": "যোগাযোগ করার জন্য ধন্যবাদ। আপনাকে দ্রুত সাহায্য করতে, অনুগ্রহ করে লেনদেন আইডি, সংশ্লিষ্ট অ্যামাউন্ট এবং কী সমস্যা হয়েছে তার একটি সংক্ষিপ্ত বিবরণ শেয়ার করুন।",
        "insufficient_data": "যোগাযোগ করার জন্য ধন্যবাদ। আমরা দেখতে পাচ্ছি একাধিক লেনদেন আপনার বর্ণনার সাথে মিলতে পারে। সঠিক লেনদেনটি সনাক্ত করতে আপনি প্রাপকের নম্বর বা লেনদেন আইডি শেয়ার করতে পারেন?",
    },
    "mixed": {
        "wrong_transfer": "We have noted your concern about transaction {txn_id}. Our dispute team will review the case and contact you{official_channel}.",
        "payment_failed": "We have noted that transaction {txn_id} may have caused an unexpected balance deduction. Our payments team will review the case and any eligible amount will be returned through official channels.",
        "phishing_or_social_engineering": "Thank you for reaching out before sharing any information. We never ask for your PIN, OTP, or password under any circumstances. Please do not share these with anyone. Our fraud team has been notified.",
        "other": "Thank you for reaching out. To help you faster, please share the transaction ID, the amount involved, and what went wrong.",
    }
}

# ============== LANGUAGE DETECTION ==============

# Unicode ranges for Bangla script
BANGLA_UNICODE_RANGE = range(0x0980, 0x09FF + 1)


def contains_bangla_script(text: str) -> bool:
    """Check if text contains Bangla script characters."""
    return any(ord(char) in BANGLA_UNICODE_RANGE for char in text)


# ============== LLM CONFIGURATION (Optional) ==============

# Set to True to use OpenAI/Anthropic for text generation
# Set to False to use template-based generation (faster, no API dependency)
USE_LLM = False  # Default to template-based for reliability

# LLM model selection - cost-effective options
LLM_MODEL = "gpt-4o-mini"  # Fast, cheap, capable
LLM_FALLBACK_MODEL = "gpt-3.5-turbo"  # Cheapest fallback
