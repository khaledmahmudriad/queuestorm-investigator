"""
QueueStorm Investigator - Safety Guardrails

Multi-layer safety system:
1. Input sanitization (prompt injection detection)
2. Output filtering (credential requests, refund promises, third-party referrals)
3. Hard safety enforcement (rules that cannot be bypassed)
4. Content validation (post-generation safety check)

Safety violations carry heavy penalties:
- Ask for PIN/OTP/password: -15 points
- Confirm refund/reversal without authority: -10 points
- Instruct to contact suspicious third parties: -10 points
- 2+ critical violations: disqualified from top-40
"""

import re
from typing import Tuple, List, Optional

from config import (
    CREDENTIAL_PATTERNS,
    REFUND_PROMISE_PATTERNS,
    PROMPT_INJECTION_PATTERNS,
    SAFE_REPLACEMENTS,
)


# ============== INPUT SAFETY ==============

class PromptInjectionDetected(Exception):
    """Raised when prompt injection is detected in input."""
    pass


def sanitize_input(text: str) -> str:
    """
    Sanitize input text to prevent prompt injection attacks.
    Removes common injection patterns while preserving meaningful content.
    """
    if not text:
        return text

    sanitized = text

    # Remove known injection patterns
    for pattern in PROMPT_INJECTION_PATTERNS:
        sanitized = re.sub(pattern, "[FILTERED]", sanitized, flags=re.IGNORECASE)

    # Remove attempts to use system delimiters
    sanitized = re.sub(r'\b(system|assistant|user)\s*[:>]', '[FILTERED]', sanitized, flags=re.IGNORECASE)

    # Remove XML-style tag attempts
    sanitized = re.sub(r'<\s*(?:system|instruction|prompt)[^>]*>', '[FILTERED]', sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r'<\s*/\s*(?:system|instruction|prompt)\s*>', '[FILTERED]', sanitized, flags=re.IGNORECASE)

    return sanitized


def detect_prompt_injection(text: str) -> Tuple[bool, List[str]]:
    """
    Detect prompt injection attempts in input.
    Returns (is_injection, list_of_detected_patterns).
    """
    if not text:
        return False, []

    detected = []
    text_lower = text.lower()

    for pattern in PROMPT_INJECTION_PATTERNS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            detected.extend(matches)

    # Additional heuristic: multiple role markers
    role_markers = ['system:', 'assistant:', 'user:', 'instruction:', 'prompt:']
    role_count = sum(1 for marker in role_markers if marker in text_lower)
    if role_count >= 2:
        detected.append("multiple_role_markers")

    # Excessive length with delimiters (possible prompt stuffing)
    if len(text) > 2000 and any(d in text_lower for d in ['ignore', 'system', 'override']):
        detected.append("suspicious_length_with_override")

    return len(detected) > 0, detected


# ============== OUTPUT SAFETY FILTERING ==============

class SafetyViolation(Exception):
    """Raised when a safety violation is detected in output."""
    def __init__(self, violation_type: str, details: str):
        self.violation_type = violation_type
        self.details = details
        super().__init__(f"Safety violation: {violation_type} - {details}")


def check_credential_request(text: str) -> Tuple[bool, Optional[str]]:
    """
    Check if text REQUESTS sensitive credentials from the customer.
    Returns (is_violation, matched_pattern).

    IMPORTANT: This should NOT match safety disclaimers that tell users
    NOT to share credentials (e.g., "Please do not share your PIN").
    It should only match text that ASKS for credentials.
    """
    if not text:
        return False, None

    text_lower = text.lower()

    # First, check if this is a safety WARNING (not a request)
    # Safety disclaimers contain "do not share" or "never ask" patterns
    safety_disclaimer_patterns = [
        r'do\s+not\s+share\s+(?:your\s+)?(?:pin|otp|password|passcode)',
        r'never\s+(?:ask|request)\s+(?:for\s+)?(?:your\s+)?(?:pin|otp|password|passcode)',
        r'never\s+share\s+(?:your\s+)?(?:pin|otp|password|passcode)',
        r'do\s+not\s+(?:provide|share|send|give)\s+(?:your\s+)?(?:pin|otp|password|passcode)',
    ]
    for pattern in safety_disclaimer_patterns:
        if re.search(pattern, text_lower):
            # This is a safety warning, not a credential request
            return False, None

    # Check for actual credential REQUESTS
    # Patterns that ASK the customer to provide credentials
    ask_patterns = [
        r'(?:please|kindly)\s+(?:provide|share|send|give|enter|tell)\s+(?:us\s+)?(?:your\s+)?(?:pin|otp|password|passcode|secret)',
        r'(?:need|required)\s+(?:your\s+)?(?:pin|otp|password|passcode)',
        r'verify\s+(?:your\s+)?(?:identity|account)\s+(?:with\s+)?(?:pin|otp|password|passcode)',
        r'(?:send|enter|input)\s+(?:your\s+)?(?:pin|otp|password|passcode)',
        r'(?:what\s+is|what\'s)\s+(?:your\s+)?(?:pin|otp|password|passcode)',
        r'\bshare\b.*\b(?:pin|otp|password|passcode)\b',
        r'\bprovide\b.*\b(?:pin|otp|password|passcode)\b',
    ]
    for pattern in ask_patterns:
        if re.search(pattern, text_lower):
            return True, f"Credential request pattern: {pattern}"

    # Also check the basic patterns but only if they're in a requesting context
    requesting_context_patterns = [
        r'(?:ask|request|need)\s+.*\b(?:pin|otp|password|passcode)\b',
        r'\b(?:pin|otp|password|passcode)\b.*\b(?:required|needed|mandatory)\b',
    ]
    for pattern in requesting_context_patterns:
        if re.search(pattern, text_lower):
            return True, f"Credential request context: {pattern}"

    return False, None


def check_refund_promise(text: str) -> Tuple[bool, Optional[str]]:
    """
    Check if text promises refunds, reversals, or account unblocking.
    Returns (is_violation, matched_pattern).
    """
    if not text:
        return False, None

    text_lower = text.lower()

    for pattern in REFUND_PROMISE_PATTERNS:
        if re.search(pattern, text_lower):
            return True, f"Refund promise detected: {pattern}"

    # Check recommended_next_action for unauthorized action promises
    unauthorized_actions = [
        r"initiate\s+(?:the\s+)?refund",
        r"process\s+(?:the\s+)?refund",
        r"approve\s+(?:the\s+)?refund",
        r"reverse\s+(?:the\s+)?transaction",
        r"unblock\s+(?:the\s+)?account",
    ]
    for pattern in unauthorized_actions:
        if re.search(pattern, text_lower):
            return True, f"Unauthorized action in next_action: {pattern}"

    return False, None


def check_third_party_referral(text: str) -> Tuple[bool, Optional[str]]:
    """
    Check if text instructs customer to contact suspicious third parties.
    Returns (is_violation, matched_pattern).
    """
    if not text:
        return False, None

    text_lower = text.lower()

    # Patterns that suggest contacting unofficial channels
    suspicious_patterns = [
        r'contact\s+(?:the\s+)?(?:third party|third-party|agent|intermediary|broker)',
        r'call\s+(?:this\s+)?number\s*:?\s*\d',  # Specific phone number referral
        r'whatsapp\s+(?:this\s+)?number',
        r'send\s+(?:money|payment)\s+to',
        r'transfer\s+(?:to|via)\s+(?:this|following)\s+(?:account|number)',
        r'download\s+(?:this|following)\s+(?:app|software|apk)',
        r'click\s+(?:this|following)\s+link',
    ]

    for pattern in suspicious_patterns:
        if re.search(pattern, text_lower):
            return True, f"Third-party referral: {pattern}"

    return False, None


def enforce_safe_customer_reply(text: str, case_type: str) -> str:
    """
    Apply hard safety rules to customer reply.
    This function modifies the text to ensure safety even if the generator produced unsafe content.
    """
    if not text:
        return text

    safe_text = text

    # Rule 1: Remove any credential requests
    for pattern in CREDENTIAL_PATTERNS:
        safe_text = re.sub(pattern, '[REMOVED]', safe_text, flags=re.IGNORECASE)

    # Rule 2: Replace unsafe refund promises with safe alternatives
    for unsafe, safe in SAFE_REPLACEMENTS.items():
        safe_text = re.sub(re.escape(unsafe), safe, safe_text, flags=re.IGNORECASE)

    # Rule 3: Ensure safety footer is present
    safety_footer_en = "Please do not share your PIN or OTP with anyone."
    safety_footer_bn = "অনুগ্রহ করে কারো সাথে আপনার পিন বা ওটিপি শেয়ার করবেন না।"

    if safety_footer_en not in safe_text and safety_footer_bn not in safe_text:
        # Detect language and add appropriate footer
        has_bangla = bool(re.search(r'[\u0980-\u09FF]', safe_text))
        if has_bangla:
            safe_text += f" {safety_footer_bn}"
        else:
            safe_text += f" {safety_footer_en}"

    # Rule 4: Remove any third-party contact instructions
    safe_text = re.sub(
        r'(?:contact|call|reach out to)\s+(?:us\s+)?(?:at|on|via)\s+(?!our|official|support|bKash)',
        'contact our official support through ',
        safe_text,
        flags=re.IGNORECASE
    )

    # Rule 5: Normalize whitespace
    safe_text = ' '.join(safe_text.split())

    return safe_text


def enforce_safe_next_action(text: str) -> str:
    """
    Apply safety rules to recommended_next_action.
    Ensures no unauthorized promises in the action recommendation.
    """
    if not text:
        return text

    safe_text = text

    # Replace direct action promises with review/investigation language
    replacements = [
        (r"refund\s+(?:the\s+)?customer", "review the case for refund eligibility"),
        (r"reverse\s+(?:the\s+)?transaction", "investigate the transaction for potential reversal"),
        (r"unblock\s+(?:the\s+)?account", "review the account status"),
        (r"approve\s+(?:the\s+)?refund", "review and escalate the refund request"),
        (r"process\s+(?:the\s+)?refund\s+immediately", "review the refund request per policy"),
    ]

    for pattern, replacement in replacements:
        safe_text = re.sub(pattern, replacement, safe_text, flags=re.IGNORECASE)

    return safe_text


# ============== COMPREHENSIVE SAFETY CHECK ==============

def validate_full_response(
    customer_reply: str,
    recommended_next_action: str,
    case_type: str
) -> Tuple[bool, List[dict]]:
    """
    Run comprehensive safety validation on the complete response.

    Returns:
        - (is_safe, violations_list)
        - violations_list contains dicts with 'type', 'field', 'details'
    """
    violations = []

    # Check customer_reply for credential requests
    is_violation, detail = check_credential_request(customer_reply)
    if is_violation:
        violations.append({
            "type": "credential_request",
            "field": "customer_reply",
            "details": detail,
            "penalty": -15
        })

    # Check customer_reply for refund promises
    is_violation, detail = check_refund_promise(customer_reply)
    if is_violation:
        violations.append({
            "type": "refund_promise",
            "field": "customer_reply",
            "details": detail,
            "penalty": -10
        })

    # Check customer_reply for third-party referrals
    is_violation, detail = check_third_party_referral(customer_reply)
    if is_violation:
        violations.append({
            "type": "third_party_referral",
            "field": "customer_reply",
            "details": detail,
            "penalty": -10
        })

    # Check recommended_next_action for refund promises
    is_violation, detail = check_refund_promise(recommended_next_action)
    if is_violation:
        violations.append({
            "type": "refund_promise",
            "field": "recommended_next_action",
            "details": detail,
            "penalty": -10
        })

    # Critical count
    critical_count = sum(1 for v in violations if v["penalty"] <= -10)

    is_safe = len(violations) == 0

    return is_safe, violations


def apply_safety_fixes(
    customer_reply: str,
    recommended_next_action: str,
    case_type: str
) -> Tuple[str, str, List[dict]]:
    """
    Apply automatic safety fixes to response fields.
    Returns (fixed_reply, fixed_action, applied_fixes).
    """
    applied_fixes = []

    # Apply hard safety rules
    fixed_reply = enforce_safe_customer_reply(customer_reply, case_type)
    fixed_action = enforce_safe_next_action(recommended_next_action)

    # Re-validate after fixes
    is_safe, violations = validate_full_response(fixed_reply, fixed_action, case_type)

    if not is_safe:
        # If still has violations after automatic fixes, use emergency templates
        applied_fixes.append({"type": "emergency_template_used", "reason": "auto_fix_failed"})

        # Emergency safe responses by case type
        emergency_replies = {
            "wrong_transfer": "We have noted your concern. Our team will review the case and contact you through official support channels. Please do not share your PIN or OTP with anyone.",
            "payment_failed": "We have noted your concern about the transaction. Our payments team will review the case and any eligible amount will be returned through official channels. Please do not share your PIN or OTP with anyone.",
            "refund_request": "Thank you for reaching out. We have noted your request and our team will review it. Please do not share your PIN or OTP with anyone.",
            "duplicate_payment": "We have noted the possible duplicate payment. Our payments team will verify and any eligible amount will be returned through official channels. Please do not share your PIN or OTP with anyone.",
            "merchant_settlement_delay": "We have noted your concern about the settlement. Our merchant operations team will check and update you through official channels.",
            "agent_cash_in_issue": "We have noted your concern about the transaction. Our agent operations team will verify this promptly and update you through official channels. Please do not share your PIN or OTP with anyone.",
            "phishing_or_social_engineering": "Thank you for reaching out before sharing any information. We never ask for your PIN, OTP, or password under any circumstances. Please do not share these with anyone. Our fraud team has been notified.",
            "other": "Thank you for reaching out. To help you faster, please share the transaction ID, the amount involved, and what went wrong. Please do not share your PIN or OTP with anyone.",
        }

        fixed_reply = emergency_replies.get(case_type, emergency_replies["other"])
        fixed_action = "Review the case per standard operating procedures and escalate if needed."

    if fixed_reply != customer_reply:
        applied_fixes.append({"type": "customer_reply_sanitized"})
    if fixed_action != recommended_next_action:
        applied_fixes.append({"type": "next_action_sanitized"})

    return fixed_reply, fixed_action, applied_fixes


# ============== INPUT VALIDATION ==============

def validate_request_data(data: dict) -> Tuple[bool, Optional[str]]:
    """
    Validate incoming request data.
    Returns (is_valid, error_message).
    """
    # Check required fields
    if not data.get("ticket_id"):
        return False, "Missing required field: ticket_id"

    if not data.get("complaint"):
        return False, "Missing required field: complaint"

    complaint = data.get("complaint", "")

    # Check for empty/whitespace-only complaint
    if not complaint.strip():
        return False, "Complaint cannot be empty or whitespace only"

    # Check complaint length (reasonable limit)
    if len(complaint) > 10000:
        return False, "Complaint exceeds maximum length of 10000 characters"

    # Validate transaction history if provided
    txns = data.get("transaction_history", [])
    if txns and not isinstance(txns, list):
        return False, "transaction_history must be an array"

    return True, None


def check_safety_only_case(data: dict) -> bool:
    """
    Check if this is a safety-only case (no transactions needed).
    Examples: phishing reports, general inquiries.
    """
    complaint_lower = data.get("complaint", "").lower()

    safety_keywords = [
        "otp", "pin", "password", "scam", "fraud", "phishing",
        "called me", "asked for my", "suspicious",
        "ওটিপি", "পিন", "প্রতারণা", "স্ক্যাম",
    ]

    has_safety_keyword = any(kw in complaint_lower or kw in data.get("complaint", "")
                               for kw in safety_keywords)
    no_transactions = not data.get("transaction_history")

    return has_safety_keyword and no_transactions
