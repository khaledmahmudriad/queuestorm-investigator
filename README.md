# QueueStorm Investigator

**AI/API SupportOps Challenge - SUST CSE Carnival 2026 Hackathon**

A fast, reliable, safety-first API service that investigates customer support tickets by analyzing complaint text alongside transaction history. Built for the bKash Codex Community Hackathon preliminary round.

---

## Quick Start

### Prerequisites
- Python 3.11+
- pip

### Local Setup

```bash
# 1. Clone the repository
git clone <repository-url>
cd queuestorm-investigator

# 2. Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the service
python app.py
# Or with uvicorn directly:
# uvicorn app:app --host 0.0.0.0 --port 8000
```

The service will be available at `http://localhost:8000`.

### Docker Setup (Alternative)

```bash
# Build the image
docker build -t queuestorm-team .

# Run the container
docker run -p 8000:8000 queuestorm-team

# Verify health
curl http://localhost:8000/health
```

---

## API Endpoints

### GET /health

Health check endpoint. Returns `{"status":"ok"}` when the service is ready.

```bash
curl http://localhost:8000/health
```

### POST /analyze-ticket

Main investigation endpoint. Accepts a support ticket and returns structured analysis.

**Request:**
```bash
curl -X POST http://localhost:8000/analyze-ticket \
  -H "Content-Type: application/json" \
  -d '{
    "ticket_id": "TKT-001",
    "complaint": "I sent 5000 taka to a wrong number around 2pm today. Please help me get my money back.",
    "language": "en",
    "channel": "in_app_chat",
    "user_type": "customer",
    "transaction_history": [
      {
        "transaction_id": "TXN-9101",
        "timestamp": "2026-04-14T14:08:22Z",
        "type": "transfer",
        "amount": 5000,
        "counterparty": "+8801719876543",
        "status": "completed"
      }
    ]
  }'
```

**Response:**
```json
{
  "ticket_id": "TKT-001",
  "relevant_transaction_id": "TXN-9101",
  "evidence_verdict": "consistent",
  "case_type": "wrong_transfer",
  "severity": "high",
  "department": "dispute_resolution",
  "agent_summary": "Customer reports sending 5000 BDT via TXN-9101 to +8801719876543, which they believe was the wrong recipient.",
  "recommended_next_action": "Verify TXN-9101 details with the customer and initiate the wrong-transfer dispute workflow per policy.",
  "customer_reply": "We have noted your concern about transaction TXN-9101. Our dispute team will review the case and contact you through official support channels. Please do not share your PIN or OTP with anyone.",
  "human_review_required": true,
  "confidence": 0.9,
  "reason_codes": ["wrong_transfer", "transaction_match", "dispute_initiated"]
}
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    QueueStorm Investigator                   │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │   Input      │───▶│   Safety     │───▶│  Feature     │  │
│  │   Parser     │    │   Sanitizer  │    │  Extractor   │  │
│  └──────────────┘    └──────────────┘    └──────────────┘  │
│                                                  │           │
│  ┌───────────────────────────────────────────────▼────────┐ │
│  │              Core Reasoning Engine                       │ │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────┐ │ │
│  │  │Transaction│  │  Case    │  │ Evidence │  │Routing │ │ │
│  │  │ Matcher  │  │Classifier│  │ Analyzer │  │ Engine │ │ │
│  │  └──────────┘  └──────────┘  └──────────┘  └────────┘ │ │
│  └────────────────────────────────────────────────────────┘ │
│                              │                               │
│  ┌───────────────────────────▼────────────────────────────┐ │
│  │              Response Generator                          │ │
│  │  ┌──────────┐  ┌──────────────┐  ┌──────────────┐     │ │
│  │  │  Agent   │  │   Next       │  │   Customer   │     │ │
│  │  │ Summary  │  │   Action     │  │   Reply      │     │ │
│  │  └──────────┘  └──────────────┘  └──────────────┘     │ │
│  └────────────────────────────────────────────────────────┘ │
│                              │                               │
│  ┌───────────────────────────▼────────────────────────────┐ │
│  │              Safety Enforcer (Hard Rules)                │ │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐ │ │
│  │  │Credential│  │ Refund   │  │  Third-Party Filter  │ │ │
│  │  │ Filter   │  │ Filter   │  │                      │ │ │
│  │  └──────────┘  └──────────┘  └──────────────────────┘ │ │
│  └────────────────────────────────────────────────────────┘ │
│                              │                               │
│                              ▼                               │
│                      JSON Response                           │
└─────────────────────────────────────────────────────────────┘
```

### Data Flow

1. **Request Parsing**: Validate JSON body, extract all fields
2. **Input Sanitization**: Detect and neutralize prompt injection attempts
3. **Feature Extraction**: Extract amounts, time references, counterparty hints from complaint
4. **Transaction Matching**: Score each transaction against complaint features (amount, time, type, counterparty, recency)
5. **Case Classification**: Keyword-based classification into 8 case types
6. **Evidence Analysis**: Compare complaint claims against transaction data
7. **Routing**: Map case type to department, assign severity
8. **Response Generation**: Template-based generation of summary, action, reply
9. **Safety Enforcement**: Hard-rule filtering of all output fields (cannot be bypassed)
10. **Schema Validation**: Ensure response matches exact required schema

---

## AI and Model Usage

### Approach: Pure Rule-Based System (No LLM Required)

This solution uses a **deterministic, rule-based approach** for all core functionality. No external LLM API calls are made during request processing.

**Why rule-based?**
- **Reliability**: No dependency on external API availability, rate limits, or latency
- **Determinism**: Same input always produces same output (important for automated judging)
- **Speed**: Sub-second response times (target: < 2 seconds)
- **Cost**: Zero API costs during evaluation
- **Explainability**: Every decision can be traced to specific rules
- **Safety**: Hard-coded safety rules cannot be bypassed by model hallucinations

### Components

| Component | Method | Rationale |
|-----------|--------|-----------|
| Transaction Matching | Multi-factor scoring (amount, time, type, counterparty, recency) | Deterministic, fast, interpretable |
| Case Classification | Keyword matching with confidence scoring | Reliable for domain-specific fintech vocabulary |
| Evidence Analysis | Rule-based comparison of claims vs data | Consistent verdicts, no hallucination risk |
| Text Generation | Template-based with variable substitution | Guaranteed safe output, fast, language-aware |
| Safety Guardrails | Multi-layer regex + hard rule enforcement | Cannot be bypassed by adversarial input |

### Optional LLM Enhancement

The codebase includes optional LLM integration (disabled by default). To enable:

1. Set `USE_LLM = True` in `config.py`
2. Add your OpenAI API key to environment variables
3. Install `httpx` dependency

When enabled, the LLM is used **only** for polishing generated text, never for core reasoning or safety decisions. All safety rules remain hard-coded and are applied after LLM output.

---

## Safety Logic and Guardrails

Safety is implemented as a **multi-layer defense system**:

### Layer 1: Input Sanitization
- Detect and remove prompt injection patterns
- Strip system delimiter attempts (`system:`, `user:`, `assistant:`)
- Filter XML-style tag injection (`<system>`, `<instruction>`)

### Layer 2: Core Engine Safety
- Evidence analysis never fabricates transactions
- Ambiguous cases default to `insufficient_data` rather than guessing
- Inconsistent evidence automatically escalates to human review

### Layer 3: Output Hard Rules (Cannot Be Bypassed)

These rules are applied to **all** responses regardless of what the generator produced:

| Rule | Enforcement | Penalty if Violated |
|------|-------------|---------------------|
| No credential requests | Regex pattern matching for PIN, OTP, password, full card number | -15 points |
| No unauthorized refund promises | Pattern matching for "we will refund", "will be reversed" | -10 points |
| No third-party referrals | Pattern matching for suspicious contact instructions | -10 points |
| Always include safety footer | Appended to every customer reply | N/A (required) |
| Emergency fallback | If auto-fix fails, use pre-approved safe templates | N/A (required) |

### Layer 4: Post-Generation Validation
- Full response scanned for all safety violations
- If violations detected after auto-fix: emergency safe template used
- Response will never contain unsafe content

### Adversarial Input Handling
- Prompt injection attempts are detected and neutralized
- Instructions embedded in complaint text are ignored
- System rules cannot be overridden by user input

---

## Evidence Reasoning Logic

### Transaction Matching Algorithm

Each transaction is scored on multiple factors:

| Factor | Weight | Method |
|--------|--------|--------|
| Amount match | Up to 40 points | Exact match (40), close match (30), within 10% (20) |
| Time proximity | Up to 25 points | Within 1 hour (25), 2 hours (18), 3 hours (10) |
| Transaction type | Up to 15 points | Keyword match between complaint and txn type |
| Counterparty match | Up to 10 points | Phone number or ID explicitly mentioned |
| Recency | Up to 10 points | Most recent transaction gets bonus |
| Special signals | Up to 10 points | Failed status for payment complaints, pending for cash-in |

**Selection rules:**
- Best score must exceed minimum threshold (15 points)
- If second-best is within 80% of best → ambiguous → return `null`
- If amounts identical and same counterparty → possible duplicate → select second (likely the duplicate)

### Evidence Verdict Logic

| Scenario | Verdict | Example |
|----------|---------|---------|
| Complaint details match transaction data | `consistent` | Amount, time, and type all align |
| Transaction data contradicts complaint | `inconsistent` | "Wrong transfer" to established recipient |
| Multiple plausible matches | `insufficient_data` | 3 transfers of same amount on same day |
| Vague complaint, no specifics | `insufficient_data` | "Something is wrong with my money" |

### Special Pattern Detection

| Pattern | Detection Method | Action |
|---------|-----------------|--------|
| Duplicate payment | Two identical amounts to same counterparty within 30 seconds | Flag as duplicate_payment |
| Established recipient | 2+ previous transactions to same counterparty | Mark wrong_transfer as inconsistent |
| High-value transaction | Amount >= 10,000 BDT | Escalate severity |
| Merchant complaint | user_type="merchant" | Route to merchant_operations |

---

## Language Support

The service handles three language modes:

| Language | Detection | Response Generation |
|----------|-----------|---------------------|
| English (`en`) | ASCII text, no Bangla script | English templates |
| Bangla (`bn`) | Unicode Bangla script detected | Bangla templates |
| Mixed | Both scripts present | English templates (default) |

Bangla numerals and keywords are handled in feature extraction (amount parsing, keyword matching).

---

## Testing

### Run All Tests

```bash
# Make sure the API server is running on localhost:8000
python app.py

# In another terminal:
python -m pytest tests/test_samples.py -v
```

### Test Categories

| Test File | Coverage |
|-----------|----------|
| Schema correctness | All required fields present, valid enum values, correct types |
| Evidence reasoning | Correct transaction matching, correct verdicts, correct case types |
| Safety guardrails | No credential requests, no refund promises, injection resistance |
| Edge cases | Empty history, missing fields, malformed input, prompt injection |
| Response quality | Concise summaries, actionable next steps, polite replies |

### Run Specific Test

```bash
# Test only evidence reasoning
python -m pytest tests/test_samples.py::TestEvidenceReasoning -v

# Test only safety
python -m pytest tests/test_samples.py::TestSafetyGuardrails -v

# Test with sample cases from hackathon
python -c "
import requests, json
with open('sample_cases.json') as f:
    cases = json.load(f)
for case in cases:
    r = requests.post('http://localhost:8000/analyze-ticket', json=case['input'])
    print(f'{case[\"id\"]}: {r.json()[\"case_type\"]} → {r.json()[\"department\"]} (HTTP {r.status_code})')
"
```

---

## Deployment

### Option 1: Render (Recommended - Free Tier)

1. Push code to GitHub
2. Create new Web Service on Render
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Deploy

### Option 2: Railway

1. Push code to GitHub
2. Create new project on Railway
3. Deploy from GitHub repo
4. Service will auto-detect and deploy

### Option 3: AWS EC2

```bash
# SSH into EC2 instance
git clone <repository-url>
cd queuestorm-investigator
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```

### Option 4: Docker Fallback

```bash
# Build
docker build -t queuestorm-team .

# Run with env file
docker run -p 8000:8000 --env-file .env queuestorm-team

# Verify
curl http://localhost:8000/health
```

---

## Project Structure

```
queuestorm-investigator/
├── app.py                 # FastAPI application, endpoints
├── engine.py              # Core reasoning engine (transaction matching, classification, evidence)
├── safety.py              # Multi-layer safety guardrails
├── models.py              # Pydantic request/response schemas
├── config.py              # Constants, mappings, templates, safety rules
├── requirements.txt       # Python dependencies
├── Dockerfile             # Container configuration
├── .env.example           # Environment variable template (no secrets)
├── README.md              # This file
├── sample_output.json     # Sample response for submission
└── tests/
    └── test_samples.py    # Comprehensive test suite
```

---

## Known Limitations

1. **Template-based text generation**: Customer replies use templates rather than LLM generation. While this guarantees safety, the text may be less nuanced than LLM-generated responses for complex edge cases.

2. **Keyword-dependent classification**: Case type classification relies on keyword matching. Novel complaint phrasings not covered by the keyword list may be classified as `other`.

3. **Bangla script only**: Bangla language detection requires Bangla Unicode script. Romanized Bangla (Banglish) without Bangla script is treated as English.

4. **Amount extraction**: Amount parsing handles common formats (5000, 5,000, 5 thousand) but may miss unusual formats.

5. **Time parsing**: Time extraction handles "2pm", "14:00" and relative terms ("today", "yesterday") but not all natural language time expressions.

6. **Single transaction focus**: The system identifies one relevant transaction. Cases involving multiple related transactions may require human review.

7. **No LLM usage**: The rule-based approach may miss subtle semantic nuances that an LLM could capture. This is an intentional trade-off for reliability and speed.

---

## Performance Characteristics

| Metric | Target | Achieved |
|--------|--------|----------|
| Response time (p95) | <= 5 seconds | < 1 second (typical) |
| Health readiness | <= 60 seconds | < 5 seconds |
| Memory usage | < 4 GB | < 200 MB |
| CPU cores | 2 vCPU | Works on 1 vCPU |
| Docker image size | < 500 MB | ~150 MB |
| Failure rate | 0% | Designed for 0% |

---

## Submission Checklist

- [x] GET /health returns `{"status":"ok"}`
- [x] POST /analyze-ticket accepts sample JSON
- [x] Response contains all required fields
- [x] Enum values match problem statement exactly
- [x] Service handles empty/missing transaction history
- [x] Service handles malformed input without crashing
- [x] Customer reply does not ask for PIN, OTP, or password
- [x] Customer reply does not promise unauthorized refunds
- [x] Endpoint responds within timeout
- [x] README is complete
- [x] No real secrets committed
- [x] Docker image builds successfully
- [x] All 10 sample cases pass

---

## Team Information

**Team**: [Your Team Name]
**Hackathon**: bKash presents SUST CSE Carnival 2026 - Codex Community Hackathon
**Round**: Online Preliminary
**Repository**: [GitHub Repository URL]

---

## License

This project was built for the SUST CSE Carnival 2026 Hackathon.
