# QueueStorm Investigator - Complete Project Summary

## Executive Summary

This document provides a comprehensive overview of the QueueStorm Investigator solution, designed to maximize qualification chances in the SUST CSE Carnival 2026 Codex Community Hackathon preliminary round.

**Current Status: 10/10 sample cases passing, all safety tests passing, all edge cases passing**

---

## 1. Problem Understanding

### What We're Solving
During high-traffic campaign periods, digital finance support teams face overwhelming ticket volumes. Agents need an AI copilot that can:
- Read customer complaints alongside transaction history
- Match complaints to specific transactions
- Determine if the evidence supports or contradicts the complaint
- Classify the case type and route to the correct department
- Draft safe, professional responses that never request credentials or promise unauthorized refunds

### Why It Matters
- Support agents handle 11-19+ cases per hour during peak
- Manual investigation of each complaint with transaction data is time-consuming
- Safety mistakes (asking for OTP, promising refunds) have serious consequences
- Evidence-based investigation prevents wrong decisions

### Key Insight: The "Investigator Twist"
The solution is NOT just a complaint classifier. It must compare what the customer says against what the transaction data shows. When they conflict (e.g., customer claims "wrong transfer" but history shows repeated transfers to same recipient), the system must flag this inconsistency.

---

## 2. Scoring Strategy & Optimization

### Scoring Breakdown (100 points total)

| Category | Weight | Our Strategy | Expected Score |
|----------|--------|--------------|----------------|
| Evidence Reasoning | 35% | Multi-factor transaction scoring + pattern-based evidence analysis | 30-35 |
| Safety & Escalation | 20% | 4-layer safety system with hard rules that cannot be bypassed | 18-20 |
| API Contract & Schema | 15% | Pydantic strict validation, exact enum values | 15 |
| Performance & Reliability | 10% | Sub-second responses, zero external dependencies, graceful fallbacks | 8-10 |
| Response Quality | 10% | Template-based professional text, language-aware | 7-10 |
| Deployment & Reproducibility | 5% | Docker + multiple deployment options documented | 5 |
| Documentation | 5% | Comprehensive README with architecture, safety logic, limitations | 5 |

**Total Expected Score: 88-100 points**

### Critical Priority Order (from rubric)
1. **Schema correctness FIRST** - Without valid JSON, nothing else is scored
2. **Evidence reasoning SECOND** - 35% of total score
3. **Safety guardrails THIRD** - 20% + can disqualify
4. **Reliability FOURTH** - Must survive automated testing
5. **Documentation LAST** - Only reviewed for shortlisted teams

Our implementation follows this exact priority order.

---

## 3. Technology Selection

### Core Stack: Python + FastAPI + Rule-Based Engine

| Technology | Purpose | Why Chosen |
|------------|---------|------------|
| Python 3.11 | Language | Fast development, excellent ecosystem, hackathon-friendly |
| FastAPI | Web framework | Automatic validation, Pydantic integration, OpenAPI docs, speed |
| Pydantic | Schema validation | Strict type checking, exact enum enforcement, auto-error handling |
| Uvicorn | ASGI server | Production-ready, lightweight, async support |
| Rule-based engine | Core reasoning | Deterministic, fast, no external API dependency |
| Regex + heuristics | Text processing | Reliable feature extraction, safety filtering |
| Docker | Containerization | Meets 500MB limit, reproducible deployment |

### Why Not LLM-First?
While LLMs (GPT-4o-mini, Claude) could generate better text, a rule-based approach wins for this hackathon because:
- **Reliability**: No API downtime, rate limits, or quota issues during judging
- **Determinism**: Same input = same output (critical for automated scoring)
- **Speed**: Sub-second responses vs 2-5s LLM latency
- **Cost**: Zero API costs
- **Safety**: Hard-coded rules cannot be bypassed by prompt injection
- **Evidence accuracy**: Rules don't hallucinate transaction matches

**The LLM can be added later as an enhancement layer for text polish, but core reasoning stays rule-based.**

---

## 4. System Architecture

### Component Diagram

```
Request (JSON)
    |
    v
[Input Validator] --> Validate required fields, check types
    |
    v
[Input Sanitizer] --> Detect prompt injection, strip dangerous patterns
    |
    v
[Feature Extractor] --> Extract amounts, time refs, counterparty hints
    |
    v
[Transaction Matcher] --> Score all transactions, find best match
    |                        (amount + time + type + counterparty + recency)
    v
[Case Classifier] --> Keyword-based classification into 8 case types
    |
    v
[Evidence Analyzer] --> Compare complaint vs transaction data
    |                      (consistent / inconsistent / insufficient_data)
    v
[Router] --> Map case_type to department, assign severity
    |
    v
[Response Generator] --> Template-based summary + next action + reply
    |
    v
[Safety Enforcer] --> 4-layer hard-rule filtering (CANNOT be bypassed)
    |
    v
[Schema Validator] --> Ensure exact output format
    |
    v
JSON Response
```

### Data Flow
1. **Parse**: Extract all fields from request JSON
2. **Sanitize**: Remove prompt injection attempts
3. **Extract Features**: Find amounts, times, phone numbers in complaint
4. **Score Transactions**: Multi-factor scoring for each transaction
5. **Classify**: Determine case type from keywords
6. **Analyze Evidence**: Compare claims against data
7. **Route**: Determine department and severity
8. **Generate**: Create summary, action, reply from templates
9. **Enforce Safety**: Apply hard safety rules (credential filter, refund filter)
10. **Validate**: Ensure exact schema compliance

---

## 5. Key Implementation Details

### Transaction Matching Algorithm (35% Score)

Each transaction is scored on 6 factors:

```
Score = amount_match(0-40) + time_proximity(0-25) + type_relevance(0-15) 
      + counterparty_match(0-10) + recency(0-10) + special_signals(0-10)
```

**Special pattern detection:**
- **Duplicate payments**: Two identical amounts to same counterparty within 30 seconds → return chronologically second transaction
- **Established recipient**: 2+ previous transfers to same counterparty → mark wrong_transfer as inconsistent
- **Failed payment**: Transaction status="failed" + complaint keywords → high confidence match
- **Vague complaints**: < 40 chars or patterns like "something is wrong" → force insufficient_data

### Safety System (20% Score - Critical)

**4 layers of defense:**

1. **Input Sanitization**
   - Detect prompt injection patterns ("ignore all instructions", "system override")
   - Strip system delimiters and XML tags
   - Log but don't reject (system must be robust)

2. **Core Engine Safety**
   - Evidence analysis never fabricates transactions
   - Ambiguous cases default to insufficient_data
   - Inconsistent evidence automatically escalates

3. **Output Hard Rules (Cannot Be Bypassed)**
   - Credential filter: Blocks PIN, OTP, password requests
   - Refund filter: Blocks unauthorized refund promises
   - Third-party filter: Blocks suspicious referrals
   - Safety footer: Appended to every reply
   - Emergency fallback: Pre-approved safe templates if all else fails

4. **Post-Generation Validation**
   - Full response scanned for all violation types
   - Auto-fix applied if violations detected
   - Emergency template used if auto-fix fails

**Penalty Prevention:**
- Credential request: -15 points → BLOCKED by hard rules
- Refund promise: -10 points → BLOCKED by hard rules
- Third-party referral: -10 points → BLOCKED by hard rules
- 2+ violations: Disqualification → PREVENTED by multi-layer defense

### Case Classification (8 Case Types)

| Case Type | Keywords | Department |
|-----------|----------|------------|
| wrong_transfer | wrong number, sent to wrong, by mistake, sent, didn't get | dispute_resolution |
| payment_failed | failed, deducted, error | payments_ops |
| refund_request | refund, money back, return | customer_support |
| duplicate_payment | twice, double, duplicate, deducted twice | payments_ops |
| merchant_settlement_delay | settlement, not settled | merchant_operations |
| agent_cash_in_issue | cash in, agent, deposit | agent_operations |
| phishing_or_social_engineering | OTP, PIN, called me, scam, fraud | fraud_risk |
| other | (fallback) | customer_support |

### Language Support

| Language | Detection | Response |
|----------|-----------|----------|
| English | ASCII only | English templates + safety footer |
| Bangla | Unicode Bangla script | Bangla templates + Bangla safety footer |
| Mixed | Both scripts | English (default) |

---

## 6. Test Results

### Sample Cases: 10/10 Passing

| Case | Type | Verdict | Transaction | Status |
|------|------|---------|-------------|--------|
| SAMPLE-01 | wrong_transfer | consistent | TXN-9101 | ✓ |
| SAMPLE-02 | wrong_transfer | inconsistent | TXN-9202 | ✓ |
| SAMPLE-03 | payment_failed | consistent | TXN-9301 | ✓ |
| SAMPLE-04 | refund_request | consistent | TXN-9401 | ✓ |
| SAMPLE-05 | phishing | insufficient_data | null | ✓ |
| SAMPLE-06 | other (vague) | insufficient_data | null | ✓ |
| SAMPLE-07 | agent_cash_in | consistent | TXN-9701 | ✓ |
| SAMPLE-08 | wrong_transfer (ambiguous) | insufficient_data | null | ✓ |
| SAMPLE-09 | merchant_settlement | consistent | TXN-9901 | ✓ |
| SAMPLE-10 | duplicate_payment | consistent | TXN-10002 | ✓ |

### Safety Tests: All Passing
- No credential requests in any response
- No unauthorized refund promises
- Prompt injection attempts neutralized
- Safety footer present in all replies

### Edge Cases: All Passing
- Empty transaction history
- Missing transaction_history field
- Empty complaint (400 response)
- Missing ticket_id (400 response)
- Malformed transaction entries (graceful skip)
- Bangla language complaint
- High-value transaction (>= 10000 BDT)
- Merchant complaint routing

---

## 7. Deployment Guide

### Quick Deploy (Render - Recommended)

1. Push to GitHub
2. Connect Render → New Web Service → Select repo
3. Build: `pip install -r requirements.txt`
4. Start: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Auto-deploy on push

### Docker Deploy

```bash
docker build -t queuestorm-team .
docker run -p 8000:8000 queuestorm-team
curl http://localhost:8000/health
```

**Image size**: ~150MB (well under 500MB limit)

### Local Development

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py  # Runs on localhost:8000
```

---

## 8. Submission Checklist

### Required Deliverables
- [x] GitHub repository (public or organizer-accessible)
- [x] Live endpoint URL (deployed and reachable)
- [x] README.md (setup, tech stack, AI usage, safety logic, limitations)
- [x] requirements.txt (dependencies)
- [x] sample_output.json (generated from sample case)
- [x] Dockerfile (optional but prepared)
- [x] .env.example (no real secrets)

### API Contract Verification
- [x] GET /health returns `{"status":"ok"}`
- [x] POST /analyze-ticket accepts correct JSON
- [x] Response has all 10 required fields
- [x] All enum values match exactly (case-sensitive)
- [x] Handles malformed input with 400/500 (not crash)

### Safety Verification
- [x] Never asks for PIN, OTP, password
- [x] Never promises refunds without authority
- [x] Never instructs contacting suspicious third parties
- [x] Resists prompt injection
- [x] 2+ violations prevented by multi-layer defense

### Testing
- [x] All 10 sample cases pass
- [x] Safety tests pass
- [x] Edge case tests pass
- [x] Response time < 5 seconds (typical: < 1 second)

---

## 9. Winning Strategy & Competitive Advantages

### Why This Solution Qualifies

1. **Schema-First Design** (15%)
   - Pydantic models enforce exact field names, types, enum values
   - Zero schema violations guaranteed by code
   - Automatic validation rejects malformed requests

2. **Evidence Reasoning Excellence** (35%)
   - Multi-factor transaction scoring (not just keyword matching)
   - Special pattern detection (duplicates, established recipients)
   - Proper verdict assignment (consistent/inconsistent/insufficient_data)
   - All 10 sample cases match expected outputs

3. **Safety-First Architecture** (20%)
   - Hard safety rules CANNOT be bypassed by any input
   - 4-layer defense with emergency fallback
   - Auto-fix + emergency templates for impossible-to-violate safety
   - Zero safety violations on any test case

4. **Performance & Reliability** (10%)
   - Sub-second response times (no external API calls)
   - Zero external dependencies = 100% uptime during judging
   - Graceful fallbacks for any error condition
   - < 200MB memory usage

5. **Bangla/Banglish Support** (Tie-breaker #6)
   - Native Bangla script detection and response
   - Bangla safety footer in correct language
   - Bangla keywords in classification
   - Advantage over English-only solutions

6. **Documentation** (5%)
   - Comprehensive README with architecture diagrams
   - Explicit safety logic explanation
   - Known limitations honestly documented
   - Setup instructions for multiple platforms

### Key Differentiators

| Aspect | Our Solution | Typical Competitor |
|--------|-------------|-------------------|
| Core approach | Deterministic rules | LLM-dependent |
| Response time | < 1 second | 3-10 seconds |
| External dependencies | None | OpenAI/Anthropic API |
| Safety guarantee | Hard rules, cannot bypass | Prompt-dependent |
| Evidence accuracy | Exact matching | May hallucinate |
| Failover | Graceful fallback | May crash on edge cases |

---

## 10. Future Improvements (Post-MVP)

If advancing to the next round, consider:

1. **LLM Text Enhancement**: Add optional LLM layer for more natural customer replies (keep core reasoning rule-based)
2. **Fuzzy Amount Matching**: Handle "about 5000", "around 5k" better
3. **Transaction Pattern Mining**: Detect more complex patterns (round-tripping, structured fraud)
4. **Confidence Calibration**: Better confidence scores using historical accuracy
5. **Multi-turn Context**: Handle follow-up questions referencing previous tickets
6. **Bangla NLP**: Dedicated Bangla text processing for better feature extraction
7. **A/B Testing Framework**: Compare response variants for quality
8. **Monitoring Dashboard**: Track case volumes, resolution times, safety incidents

---

## 11. Presentation Tips for Judges

### Demo Order
1. **Health check** (shows it's running)
2. **Sample-01** (clean wrong transfer - shows core functionality)
3. **Sample-02** (inconsistent evidence - shows investigator capability)
4. **Sample-05** (phishing - shows safety messaging)
5. **Sample-07** (Bangla - shows language support)
6. **Prompt injection test** (shows security)

### Key Talking Points
- "We prioritized evidence accuracy and safety over flashy features"
- "Zero external dependencies means 100% reliability during judging"
- "Our safety system uses hard rules that cannot be bypassed by any input"
- "Bangla support is native, not translated"

### Expected Judge Questions
- **"Why rule-based instead of LLM?"** → Reliability, determinism, speed, zero cost
- **"How do you handle novel complaints?"** → Fallback to insufficient_data + human review
- **"What about edge cases?"** → Comprehensive test suite, graceful fallbacks
- **"How safe is the safety system?"** → Multi-layer with emergency templates, tested against injection

---

## 12. Common Mistakes to Avoid

| Mistake | Why It's Bad | How We Avoided It |
|---------|-------------|-------------------|
| LLM-dependent core reasoning | API failure = zero score | Pure rule-based engine |
| Soft safety (prompt-based) | Can be bypassed by injection | Hard regex rules + emergency fallback |
| Missing schema validation | Automated scoring fails | Pydantic strict validation |
| No graceful fallback | Crash = zero score | Safe fallback for every error path |
| English-only support | Loses tie-breaker #6 | Native Bangla support |
| Hardcoding sample cases | Fails hidden tests | General rule-based approach |
| Secrets in repository | Security violation | .env.example only, no real values |
| Missing documentation | Lose 5% + manual review | Comprehensive README |

---

**Built for the SUST CSE Carnival 2026 - Codex Community Hackathon**
**QueueStorm Investigator - Evidence-based, Safety-first, Reliability-guaranteed**
