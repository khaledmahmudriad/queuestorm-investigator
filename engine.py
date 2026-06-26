"""
QueueStorm Investigator - Core Reasoning Engine

This module contains the evidence-based investigation logic:
1. Transaction matching (find the relevant transaction)
2. Evidence analysis (consistent / inconsistent / insufficient_data)
3. Case classification (determine case_type)
4. Routing (determine department)
5. Severity assessment
6. Human review decision

The engine is designed to be deterministic, fast, and explainable.
No LLM is required for core reasoning - rules and heuristics only.
"""

import re
from typing import Optional, List, Dict, Tuple
from datetime import datetime, timedelta
from collections import Counter

from config import (
    CASE_TYPE_KEYWORDS,
    CASE_TO_DEPARTMENT,
    CASE_TYPE_BASE_SEVERITY,
    ALWAYS_REVIEW_CASE_TYPES,
    REQUIRE_REVIEW_SEVERITIES,
    HIGH_VALUE_THRESHOLD,
    contains_bangla_script,
    AGENT_SUMMARY_TEMPLATES,
    NEXT_ACTION_TEMPLATES,
    CUSTOMER_REPLY_TEMPLATES,
    SAFETY_FOOTERS,
    OFFICIAL_CHANNEL_REFERENCE,
)
from models import (
    TransactionEntry,
    EvidenceVerdict,
    CaseType,
    Severity,
    Department,
)


# ============== FEATURE EXTRACTION ==============

# Common Bangla/Banglish number words
NUMBER_WORDS = {
    'en': {
        'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4,
        'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9,
        'ten': 10, 'hundred': 100, 'thousand': 1000, 'lakh': 100000,
    },
    'bn_hints': {
        'হাজার': 1000, 'লাখ': 100000, 'কোটি': 10000000,
        'শত': 100, 'শো': 100,
    }
}


def extract_amounts(text: str) -> List[float]:
    """
    Extract all monetary amounts from complaint text.
    Handles: 5000, 5,000, 5 thousand, হাজার
    Returns list of amounts found.
    """
    amounts = []

    # Pattern 1: Direct numbers (5000, 5,000)
    # Look for numbers near currency indicators or standalone large numbers
    pattern1 = r'\b(\d{1,3}(?:,\d{3})+|\d{2,6})\b'
    for match in re.finditer(pattern1, text):
        num_str = match.group(1).replace(',', '')
        try:
            val = float(num_str)
            if 10 <= val <= 10000000:  # Reasonable BDT range
                amounts.append(val)
        except ValueError:
            continue

    # Pattern 2: Numbers followed by 'taka', 'tk', 'bdt', '৳'
    pattern2 = r'\b(\d{1,3}(?:,\d{3})*|\d+)\s*(?:taka|tk|bdt|৳)'
    for match in re.finditer(pattern2, text, re.IGNORECASE):
        num_str = match.group(1).replace(',', '')
        try:
            amounts.append(float(num_str))
        except ValueError:
            continue

    # Pattern 3: 'X thousand' patterns
    pattern3 = r'\b(\d+(?:\.\d+)?)\s*(thousand|hazar|হাজার)'
    for match in re.finditer(pattern3, text, re.IGNORECASE):
        try:
            base = float(match.group(1))
            amounts.append(base * 1000)
        except ValueError:
            continue

    # Pattern 4: 'X lakh' patterns
    pattern4 = r'\b(\d+(?:\.\d+)?)\s*(lakh|lakhs|লাখ)'
    for match in re.finditer(pattern4, text, re.IGNORECASE):
        try:
            base = float(match.group(1))
            amounts.append(base * 100000)
        except ValueError:
            continue

    # Remove exact duplicates within small tolerance
    unique_amounts = []
    for a in amounts:
        if not any(abs(a - b) < 1 for b in unique_amounts):
            unique_amounts.append(a)

    return unique_amounts


def extract_time_references(text: str) -> Dict[str, any]:
    """
    Extract time references from complaint text.
    Returns dict with keywords found and parsed time hints.
    """
    text_lower = text.lower()
    refs = {
        'has_time_reference': False,
        'keywords': [],
        'time_hint': None,
    }

    time_keywords = {
        'today': 'today',
        'yesterday': 'yesterday',
        'this morning': 'morning',
        'this afternoon': 'afternoon',
        'this evening': 'evening',
        'last night': 'night',
        'around': 'approximate',
        'about': 'approximate',
        'am': 'morning',
        'pm': 'afternoon',
        'morning': 'morning',
        'afternoon': 'afternoon',
        'evening': 'evening',
        'night': 'night',
        'আজ': 'today',  # Bangla: today
        'গতকাল': 'yesterday',  # Bangla: yesterday
        'সকাল': 'morning',
        'দুপুর': 'afternoon',
        'বিকাল': 'afternoon',
        'রাত': 'night',
    }

    for keyword, time_type in time_keywords.items():
        if keyword in text_lower or keyword in text:
            refs['has_time_reference'] = True
            refs['keywords'].append(time_type)

    # Try to extract hour (e.g., "2pm", "14:00")
    hour_pattern = r'(\d{1,2})\s*(am|pm)'
    match = re.search(hour_pattern, text_lower)
    if match:
        hour = int(match.group(1))
        period = match.group(2)
        if period == 'pm' and hour != 12:
            hour += 12
        refs['time_hint'] = hour
        refs['has_time_reference'] = True

    # 24-hour format
    hour24_pattern = r'(\d{2}):\d{2}'
    match = re.search(hour24_pattern, text)
    if match:
        refs['time_hint'] = int(match.group(1))
        refs['has_time_reference'] = True

    return refs


def extract_counterparty_hints(text: str) -> List[str]:
    """
    Extract counterparty hints from complaint text.
    Returns list of phone numbers, names, or identifiers mentioned.
    """
    hints = []

    # Phone number patterns (Bangladesh)
    # +8801XXXXXXXXX or 01XXXXXXXXX
    phone_patterns = [
        r'\+8801\d{9}',
        r'01\d{9}',
        r'8801\d{9}',
    ]
    for pattern in phone_patterns:
        matches = re.findall(pattern, text)
        hints.extend(matches)

    # Merchant/agent IDs
    id_patterns = [
        r'\b(MERCHANT-[A-Z0-9]+)\b',
        r'\b(AGENT-\d+)\b',
        r'\b(BILLER-[A-Z]+)\b',
    ]
    for pattern in id_patterns:
        matches = re.findall(pattern, text)
        hints.extend(matches)

    return hints


def extract_transaction_id_from_text(text: str) -> Optional[str]:
    """Extract transaction ID if explicitly mentioned in complaint."""
    pattern = r'\b(TXN-\d+)\b'
    match = re.search(pattern, text)
    if match:
        return match.group(1)
    return None


# ============== TRANSACTION MATCHING ==============

def parse_transaction_timestamp(ts: str) -> Optional[datetime]:
    """Parse ISO 8601 timestamp string to datetime."""
    try:
        # Handle Z suffix
        if ts.endswith('Z'):
            ts = ts[:-1] + '+00:00'
        return datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None


def compute_transaction_match_score(
    complaint: str,
    amounts: List[float],
    time_refs: Dict,
    counterparty_hints: List[str],
    txn: TransactionEntry,
    all_transactions: List[TransactionEntry]
) -> float:
    """
    Compute a match score between complaint features and a transaction.
    Higher score = better match.

    Scoring factors:
    - Amount match: up to 40 points
    - Time proximity: up to 25 points
    - Transaction type relevance: up to 15 points
    - Counterparty match: up to 10 points
    - Recency: up to 10 points
    """
    score = 0.0

    # 1. Amount match (up to 40 points)
    amount_match = False
    for amt in amounts:
        if abs(amt - txn.amount) < 1:  # Exact match
            score += 40
            amount_match = True
            break
        elif abs(amt - txn.amount) <= 5:  # Close match
            score += 30
            amount_match = True
            break
        elif abs(amt - txn.amount) <= txn.amount * 0.1:  # Within 10%
            score += 20
            amount_match = True
            break

    # 2. Time proximity (up to 25 points)
    txn_time = parse_transaction_timestamp(txn.timestamp)
    if txn_time and time_refs.get('time_hint') is not None:
        complaint_hour = time_refs['time_hint']
        txn_hour = txn_time.hour
        hour_diff = abs(complaint_hour - txn_hour)
        if hour_diff <= 1:
            score += 25
        elif hour_diff <= 2:
            score += 18
        elif hour_diff <= 3:
            score += 10

    # Time keywords bonus
    if time_refs.get('has_time_reference'):
        score += 5

    # 3. Transaction type relevance (up to 15 points)
    complaint_lower = complaint.lower()
    type_keywords = {
        'transfer': ['transfer', 'sent', 'send', 'money', 'ভুলে পাঠিয়েছি'],
        'payment': ['payment', 'pay', 'paid', 'merchant', 'bill', 'recharge'],
        'cash_in': ['cash in', 'deposit', 'agent', 'ক্যাশ ইন'],
        'cash_out': ['cash out', 'withdraw', 'withdrawal'],
        'settlement': ['settlement', 'merchant', 'sales'],
        'refund': ['refund', 'return', 'money back'],
    }
    txn_type = txn.type.value if hasattr(txn.type, 'value') else str(txn.type)
    if txn_type in type_keywords:
        for kw in type_keywords[txn_type]:
            if kw in complaint_lower or kw in complaint:
                score += 15
                break

    # 4. Counterparty match (up to 10 points)
    txn_counterparty = txn.counterparty
    for hint in counterparty_hints:
        if hint in txn_counterparty or txn_counterparty in hint:
            score += 10
            break

    # 5. Recency (up to 10 points)
    if txn_time and all_transactions:
        txn_times = []
        for t in all_transactions:
            pt = parse_transaction_timestamp(t.timestamp)
            if pt:
                txn_times.append((t.transaction_id, pt))
        if txn_times:
            # Sort by time, most recent first
            txn_times.sort(key=lambda x: x[1], reverse=True)
            # Find position of this transaction
            for i, (tid, _) in enumerate(txn_times):
                if tid == txn.transaction_id:
                    if i == 0:  # Most recent
                        score += 10
                    elif i == 1:
                        score += 5
                    break

    # 6. Failed status bonus for payment failure complaints (up to 10 points)
    if txn.status == 'failed' and any(kw in complaint_lower for kw in ['fail', 'failed', 'deducted', 'error']):
        score += 10

    # 7. Pending status bonus for cash-in complaints
    if txn.status == 'pending' and any(kw in complaint_lower for kw in ['cash in', 'agent', 'deposit', 'balance not']):
        score += 8

    return score


# Vague complaint patterns - force insufficient_data
def is_vague_complaint(complaint: str) -> bool:
    """Detect if a complaint is too vague to match to a specific transaction."""
    complaint_lower = complaint.lower().strip()
    
    # Very short complaints
    if len(complaint_lower) < 40:
        return True
    
    # Vague patterns
    vague_patterns = [
        r"something is wrong",
        r"something wrong",
        r"check my (?:account|balance|money)",
        r"problem with my (?:money|account|balance)",
        r"help me with my (?:money|account)",
        r"(?:money|account|balance) (?:issue|problem)",
        r"please check",
    ]
    
    for pattern in vague_patterns:
        if re.search(pattern, complaint_lower):
            # Also check if NO specific amount, transaction ID, or counterparty is mentioned
            amounts = extract_amounts(complaint)
            txn_id = extract_transaction_id_from_text(complaint)
            counterparty = extract_counterparty_hints(complaint)
            
            if not amounts and not txn_id and not counterparty:
                return True
    
    return False


def find_relevant_transaction(
    complaint: str,
    transactions: List[TransactionEntry]
) -> Tuple[Optional[TransactionEntry], float, List[Tuple[TransactionEntry, float]]]:
    """
    Find the most relevant transaction for the complaint.

    Returns:
        - Best matching transaction (or None)
        - Score of best match
        - All transactions sorted by score (descending)
    """
    if not transactions:
        return None, 0.0, []
    
    # Check for vague complaints - force no match
    if is_vague_complaint(complaint):
        return None, 0.0, []

    # Extract features from complaint
    amounts = extract_amounts(complaint)
    time_refs = extract_time_references(complaint)
    counterparty_hints = extract_counterparty_hints(complaint)
    explicit_txn_id = extract_transaction_id_from_text(complaint)

    # If explicit transaction ID mentioned, prioritize that
    if explicit_txn_id:
        for txn in transactions:
            if txn.transaction_id == explicit_txn_id:
                return txn, 100.0, [(txn, 100.0)]

    # Score all transactions
    scored = []
    for txn in transactions:
        score = compute_transaction_match_score(
            complaint, amounts, time_refs, counterparty_hints, txn, transactions
        )
        scored.append((txn, score))

    # Sort by score descending
    scored.sort(key=lambda x: x[1], reverse=True)

    best_txn, best_score = scored[0] if scored else (None, 0)

    # Threshold: need minimum score to consider a match
    # If best score is too low, return None
    if best_score < 15:
        return None, best_score, scored

    # If second best is close (within 80% of best), check for special cases
    if len(scored) > 1 and scored[1][1] > best_score * 0.8:
        best = scored[0][0]
        second = scored[1][0]
        
        # Check if amounts are identical and times are close
        # This could indicate duplicate payments
        if (abs(best.amount - second.amount) < 1 and
            best.counterparty == second.counterparty and
            best.type == second.type):
            # This is likely a duplicate payment scenario
            # Return the chronologically SECOND transaction (the likely duplicate)
            best_time = parse_transaction_timestamp(best.timestamp)
            second_time = parse_transaction_timestamp(second.timestamp)
            if best_time and second_time:
                if best_time > second_time:
                    # best is chronologically second (the duplicate)
                    return best, best_score, scored
                else:
                    # second is chronologically second (the duplicate)
                    return second, best_score, scored
            # Can't determine chronology, return highest scored
            return best, best_score, scored
        
        # Otherwise ambiguous - no clear match
        return None, best_score, scored

    return best_txn, best_score, scored


# ============== EVIDENCE ANALYSIS ==============

def analyze_evidence(
    complaint: str,
    matched_txn: Optional[TransactionEntry],
    all_transactions: List[TransactionEntry],
    case_type: str,
    match_score: float
) -> Tuple[EvidenceVerdict, List[str]]:
    """
    Analyze whether the complaint evidence is consistent with transaction data.

    Returns:
        - Evidence verdict (consistent / inconsistent / insufficient_data)
        - List of reason codes explaining the verdict
    """
    reason_codes = []

    # No transaction matched
    if matched_txn is None:
        if not all_transactions:
            reason_codes.append("no_transaction_history")
            return EvidenceVerdict.INSUFFICIENT_DATA, reason_codes

        # Check if amounts were mentioned but no match found
        amounts = extract_amounts(complaint)
        if amounts and match_score > 0:
            # Amount mentioned but ambiguous match (multiple candidates)
            reason_codes.append("ambiguous_match")
            return EvidenceVerdict.INSUFFICIENT_DATA, reason_codes

        # Truly vague complaint
        reason_codes.append("vague_complaint")
        return EvidenceVerdict.INSUFFICIENT_DATA, reason_codes

    # Transaction matched - analyze consistency
    txn = matched_txn
    reason_codes.append("transaction_match")

    # Case-specific consistency checks
    complaint_lower = complaint.lower()

    # 1. WRONG_TRANSFER: Check if recipient is established
    if case_type == "wrong_transfer":
        # Count previous transactions to same counterparty
        same_counterparty_count = sum(
            1 for t in all_transactions
            if t.counterparty == txn.counterparty and t.transaction_id != txn.transaction_id
        )
        if same_counterparty_count >= 2:
            reason_codes.append("established_recipient_pattern")
            return EvidenceVerdict.INCONSISTENT, reason_codes
        reason_codes.append("wrong_transfer")
        return EvidenceVerdict.CONSISTENT, reason_codes

    # 2. PAYMENT_FAILED: Check if transaction actually failed
    if case_type == "payment_failed":
        if txn.status == "failed":
            reason_codes.append("payment_failed")
            reason_codes.append("potential_balance_deduction")
            return EvidenceVerdict.CONSISTENT, reason_codes
        elif txn.status == "completed":
            reason_codes.append("transaction_actually_completed")
            return EvidenceVerdict.INCONSISTENT, reason_codes
        reason_codes.append("payment_failed")
        return EvidenceVerdict.CONSISTENT, reason_codes

    # 3. DUPLICATE_PAYMENT: Check for multiple identical transactions
    if case_type == "duplicate_payment":
        duplicates = [
            t for t in all_transactions
            if (abs(t.amount - txn.amount) < 1 and
                t.counterparty == txn.counterparty and
                t.type == txn.type and
                t.transaction_id != txn.transaction_id)
        ]
        if len(duplicates) >= 1:
            reason_codes.append("duplicate_payment")
            reason_codes.append("biller_verification_required")
            return EvidenceVerdict.CONSISTENT, reason_codes
        reason_codes.append("no_duplicate_found")
        return EvidenceVerdict.INSUFFICIENT_DATA, reason_codes

    # 4. MERCHANT_SETTLEMENT_DELAY: Check pending status
    if case_type == "merchant_settlement_delay":
        if txn.status == "pending":
            reason_codes.append("merchant_settlement")
            reason_codes.append("delay")
            reason_codes.append("pending")
            return EvidenceVerdict.CONSISTENT, reason_codes
        reason_codes.append("settlement_not_pending")
        return EvidenceVerdict.INCONSISTENT, reason_codes

    # 5. AGENT_CASH_IN_ISSUE: Check pending status
    if case_type == "agent_cash_in_issue":
        if txn.status == "pending":
            reason_codes.append("agent_cash_in")
            reason_codes.append("pending_transaction")
            reason_codes.append("agent_ops")
            return EvidenceVerdict.CONSISTENT, reason_codes
        reason_codes.append("agent_cash_in")
        return EvidenceVerdict.CONSISTENT, reason_codes

    # 6. REFUND_REQUEST: Consistent if transaction exists
    if case_type == "refund_request":
        reason_codes.append("refund_request")
        if "change" in complaint_lower and "mind" in complaint_lower:
            reason_codes.append("merchant_policy_dependent")
        return EvidenceVerdict.CONSISTENT, reason_codes

    # 7. PHISHING: No transaction needed
    if case_type == "phishing_or_social_engineering":
        reason_codes.append("phishing")
        reason_codes.append("credential_protection")
        return EvidenceVerdict.INSUFFICIENT_DATA, reason_codes

    # Default: if we have a match, it's consistent
    reason_codes.append("transaction_matches_complaint")
    return EvidenceVerdict.CONSISTENT, reason_codes


# ============== CASE CLASSIFICATION ==============

def classify_case_type(
    complaint: str,
    matched_txn: Optional[TransactionEntry],
    all_transactions: List[TransactionEntry]
) -> Tuple[CaseType, float]:
    """
    Classify the complaint into a case type.
    Uses keyword matching with confidence scoring.

    Returns case type and confidence score (0-1).
    """
    complaint_lower = complaint.lower()
    scores = {}

    for case_type, keywords in CASE_TYPE_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            # Check for whole word matches
            if keyword.lower() in complaint_lower:
                score += 1
            elif keyword in complaint:  # For Bangla script
                score += 1
        if score > 0:
            scores[case_type] = score

    # Special case: Detect duplicate payments from transaction data
    if matched_txn and all_transactions:
        duplicates = [
            t for t in all_transactions
            if (t.transaction_id != matched_txn.transaction_id and
                abs(t.amount - matched_txn.amount) < 1 and
                t.counterparty == matched_txn.counterparty and
                t.type == matched_txn.type)
        ]
        if duplicates and "duplicate" not in scores:
            scores["duplicate_payment"] = scores.get("duplicate_payment", 0) + 2
        elif duplicates:
            scores["duplicate_payment"] = scores.get("duplicate_payment", 0) + 3

    # Special case: Merchant settlement for merchants
    if "settlement" in complaint_lower and "merchant" in complaint_lower:
        scores["merchant_settlement_delay"] = scores.get("merchant_settlement_delay", 0) + 3

    # Special case: Agent cash-in
    if any(kw in complaint_lower for kw in ["cash in", "agent", "এজেন্ট"]):
        if any(kw in complaint_lower for kw in ["balance", "not reflected", "আসেনি"]):
            scores["agent_cash_in_issue"] = scores.get("agent_cash_in_issue", 0) + 3

    if not scores:
        return CaseType.OTHER, 0.5

    # Get highest scoring case type
    best_case = max(scores, key=scores.get)
    best_score = scores[best_case]

    # Calculate confidence
    total_score = sum(scores.values())
    confidence = best_score / total_score if total_score > 0 else 0.5

    # Boost confidence for strong signals
    if best_case == "phishing_or_social_engineering" and best_score >= 2:
        confidence = max(confidence, 0.9)

    return CaseType(best_case), confidence


# ============== ROUTING & SEVERITY ==============

def determine_department(case_type: CaseType) -> Department:
    """Route case to appropriate department."""
    dept_str = CASE_TO_DEPARTMENT.get(case_type.value, "customer_support")
    return Department(dept_str)


def determine_severity(
    case_type: CaseType,
    matched_txn: Optional[TransactionEntry],
    evidence_verdict: EvidenceVerdict,
    user_type: str
) -> Severity:
    """
    Determine severity level.
    Considers case type, transaction value, evidence, and user type.
    """
    base = CASE_TYPE_BASE_SEVERITY.get(case_type.value, "low")

    # Critical: phishing is always critical
    if case_type.value == "phishing_or_social_engineering":
        return Severity.CRITICAL

    # High-value transaction escalation
    if matched_txn and matched_txn.amount >= HIGH_VALUE_THRESHOLD:
        if base == "low":
            base = "medium"
        elif base == "medium":
            base = "high"

    # Inconsistent evidence increases severity (potential fraud)
    if evidence_verdict == EvidenceVerdict.INCONSISTENT:
        if base == "low":
            base = "medium"

    # Merchant complaints from merchant portal have business impact
    if user_type == "merchant" and case_type.value == "merchant_settlement_delay":
        base = "medium"  # At least medium for merchants

    return Severity(base)


def determine_human_review_required(
    case_type: CaseType,
    severity: Severity,
    evidence_verdict: EvidenceVerdict,
    confidence: float
) -> bool:
    """
    Determine if human review is required.

    Rules:
    - Always review disputes and phishing
    - Review high/critical severity
    - Review when evidence is inconsistent
    - Review when confidence is low (< 0.7) for serious cases
    """
    if case_type.value in ALWAYS_REVIEW_CASE_TYPES:
        return True

    if severity.value in REQUIRE_REVIEW_SEVERITIES:
        return True

    if evidence_verdict == EvidenceVerdict.INCONSISTENT:
        return True

    if confidence < 0.7 and severity.value in ["high", "critical"]:
        return True

    return False


# ============== LANGUAGE DETECTION ==============

def detect_language(complaint: str, declared_language: Optional[str] = None) -> str:
    """
    Detect the language of the complaint.
    Returns: 'en', 'bn', or 'mixed'
    """
    # If explicitly declared, use that as hint
    if declared_language in ["bn", "en", "mixed"]:
        # But still verify with content analysis
        pass

    has_bangla = contains_bangla_script(complaint)
    has_english = bool(re.search(r'[a-zA-Z]', complaint))

    if has_bangla and has_english:
        return "mixed"
    elif has_bangla:
        return "bn"
    elif has_english:
        return "en"

    # Default to declared or english
    return declared_language if declared_language in ["en", "bn", "mixed"] else "en"


# ============== RESPONSE GENERATION ==============

def generate_responses(
    ticket_id: str,
    case_type: CaseType,
    evidence_verdict: EvidenceVerdict,
    matched_txn: Optional[TransactionEntry],
    complaint: str,
    language: str,
    confidence: float,
    reason_codes: List[str]
) -> Dict[str, str]:
    """
    Generate agent_summary, recommended_next_action, and customer_reply.
    Uses templates for reliability and speed.
    """
    lang = language if language in ["en", "bn", "mixed"] else "en"

    # Determine template key
    template_key = case_type.value

    # Handle special template variants
    if case_type.value == "wrong_transfer" and evidence_verdict == EvidenceVerdict.INCONSISTENT:
        template_key = "wrong_transfer_inconsistent"
    elif case_type.value == "refund_request":
        # Check if it's a merchant refund (change of mind) vs service failure
        complaint_lower = complaint.lower()
        if any(kw in complaint_lower for kw in ["change my mind", "don\'t want", "merchant"]):
            template_key = "refund_request_merchant"
        else:
            template_key = "refund_request_service"
    elif case_type.value == "payment_failed":
        if matched_txn and matched_txn.status == "failed":
            template_key = "payment_failed"
        else:
            template_key = "payment_failed_simple"

    # Prepare template variables
    txn_id = matched_txn.transaction_id if matched_txn else "N/A"
    amount = int(matched_txn.amount) if matched_txn else 0
    counterparty = matched_txn.counterparty if matched_txn else ""
    txn_type = matched_txn.type.value if matched_txn else ""
    status = matched_txn.status.value if matched_txn else ""
    official_ch = OFFICIAL_CHANNEL_REFERENCE.get(lang, "")
    complaint_snippet = complaint[:50] + "..." if len(complaint) > 50 else complaint

    # Generate agent_summary
    summary_template = AGENT_SUMMARY_TEMPLATES.get(
        template_key,
        AGENT_SUMMARY_TEMPLATES.get("other", "")
    )
    try:
        agent_summary = summary_template.format(
            txn_id=txn_id,
            amount=amount,
            counterparty=counterparty,
            txn_type=txn_type,
            status=status,
            complaint_snippet=complaint_snippet
        )
    except KeyError:
        # Fallback
        agent_summary = f"Customer reports issue with transaction {txn_id} ({amount} BDT). Case type: {case_type.value}."

    # Generate recommended_next_action
    action_template = NEXT_ACTION_TEMPLATES.get(
        template_key,
        NEXT_ACTION_TEMPLATES.get("other", "")
    )
    try:
        recommended_next_action = action_template.format(
            txn_id=txn_id,
            amount=amount,
            counterparty=counterparty
        )
    except KeyError:
        recommended_next_action = f"Review case {ticket_id} and take appropriate action per policy."

    # Generate customer_reply
    lang_templates = CUSTOMER_REPLY_TEMPLATES.get(lang, CUSTOMER_REPLY_TEMPLATES["en"])
    reply_template = lang_templates.get(
        template_key,
        lang_templates.get("other", "Thank you for reaching out. We will review your case.")
    )
    try:
        customer_reply = reply_template.format(
            txn_id=txn_id,
            official_channel=official_ch
        )
    except KeyError:
        customer_reply = "Thank you for reaching out. We have noted your concern and our team will review it."

    # Add safety footer (unless it's phishing case which already has safety messaging)
    if case_type.value != "phishing_or_social_engineering":
        safety_footer = SAFETY_FOOTERS.get(lang, SAFETY_FOOTERS["en"])
        # Only add if not already present
        if safety_footer.strip() not in customer_reply:
            customer_reply += safety_footer

    return {
        "agent_summary": agent_summary,
        "recommended_next_action": recommended_next_action,
        "customer_reply": customer_reply,
    }


# ============== MAIN INVESTIGATION PIPELINE ==============

def investigate_ticket(
    ticket_id: str,
    complaint: str,
    language: Optional[str],
    user_type: Optional[str],
    transaction_history: Optional[List[TransactionEntry]]
) -> Dict:
    """
    Main investigation pipeline.
    Runs the complete analysis and returns all fields for the response.
    """
    transactions = transaction_history or []
    user_type = user_type or "customer"

    # Step 1: Detect language
    detected_language = detect_language(complaint, language)

    # Step 2: Find relevant transaction
    matched_txn, match_score, all_scores = find_relevant_transaction(complaint, transactions)

    # Step 3: Classify case type
    case_type, classification_confidence = classify_case_type(complaint, matched_txn, transactions)

    # Step 4: Analyze evidence
    evidence_verdict, reason_codes = analyze_evidence(
        complaint, matched_txn, transactions, case_type.value, match_score
    )

    # Step 5: Determine department
    department = determine_department(case_type)

    # Step 6: Determine severity
    severity = determine_severity(case_type, matched_txn, evidence_verdict, user_type)

    # Step 7: Determine human review requirement
    # Combine classification confidence and match confidence
    overall_confidence = (classification_confidence * 0.5) + (min(match_score / 100, 1.0) * 0.5)
    human_review_required = determine_human_review_required(
        case_type, severity, evidence_verdict, overall_confidence
    )

    # Step 8: Generate responses
    responses = generate_responses(
        ticket_id=ticket_id,
        case_type=case_type,
        evidence_verdict=evidence_verdict,
        matched_txn=matched_txn,
        complaint=complaint,
        language=detected_language,
        confidence=overall_confidence,
        reason_codes=reason_codes,
    )

    # Build final result dict
    result = {
        "ticket_id": ticket_id,
        "relevant_transaction_id": matched_txn.transaction_id if matched_txn else None,
        "evidence_verdict": evidence_verdict.value,
        "case_type": case_type.value,
        "severity": severity.value,
        "department": department.value,
        "agent_summary": responses["agent_summary"],
        "recommended_next_action": responses["recommended_next_action"],
        "customer_reply": responses["customer_reply"],
        "human_review_required": human_review_required,
        "confidence": round(overall_confidence, 2),
        "reason_codes": reason_codes,
    }

    return result
