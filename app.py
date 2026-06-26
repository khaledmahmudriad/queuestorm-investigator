"""
QueueStorm Investigator - FastAPI Application

Main API service exposing:
- GET /health  → Health check
- POST /analyze-ticket  → Ticket investigation

Design priorities (in order):
1. Schema correctness (15% of score) - exact field names, types, enum values
2. Safety (20% of score) - multi-layer safety guardrails
3. Evidence reasoning (35% of score) - robust transaction matching & analysis
4. Performance (10% of score) - fast, reliable, handles edge cases
5. Response quality (10% of score) - clear, useful, professional text
"""

import os
import time
import traceback
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from models import (
    AnalyzeTicketRequest,
    AnalyzeTicketResponse,
    HealthResponse,
    TransactionEntry,
)
from engine import investigate_ticket, detect_language
from safety import (
    validate_request_data,
    detect_prompt_injection,
    sanitize_input,
    apply_safety_fixes,
    validate_full_response,
    check_safety_only_case,
)

# ============== APP CONFIGURATION ==============

# Environment-based configuration
APP_NAME = "QueueStorm Investigator"
APP_VERSION = "1.0.0"
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Request tracking
request_count = 0
error_count = 0


# ============== LIFESPAN MANAGEMENT ==============

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management."""
    # Startup
    print(f"🚀 {APP_NAME} v{APP_VERSION} starting...")
    print(f"   Environment: {ENVIRONMENT}")
    yield
    # Shutdown
    print(f"👋 {APP_NAME} shutting down...")


# ============== FASTAPI APP ==============

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="AI-powered support ticket investigation API for digital finance",
    docs_url="/docs" if ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if ENVIRONMENT != "production" else None,
    lifespan=lifespan,
)


# ============== MIDDLEWARE ==============

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    # Don't expose server info
    try:
        del response.headers["server"]
    except KeyError:
        pass
    return response


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log request timing for performance monitoring."""
    global request_count
    start_time = time.time()
    request_count += 1

    try:
        response = await call_next(request)
        duration = time.time() - start_time

        # Log slow requests
        if duration > 5:
            print(f"⚠️ Slow request: {request.method} {request.url.path} took {duration:.2f}s")

        response.headers["X-Response-Time"] = f"{duration:.3f}s"
        return response
    except Exception as e:
        duration = time.time() - start_time
        print(f"❌ Error in {request.method} {request.url.path}: {str(e)} (took {duration:.2f}s)")
        raise


# ============== HEALTH ENDPOINT ==============

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.
    Must return {"status":"ok"} within 60 seconds of service start.
    """
    return HealthResponse(status="ok")


# ============== MAIN ANALYSIS ENDPOINT ==============

@app.post("/analyze-ticket", response_model=AnalyzeTicketResponse)
async def analyze_ticket(request: Request):
    """
    Main ticket analysis endpoint.

    Accepts a customer complaint with optional transaction history,
    investigates the case, and returns a structured analysis.

    Critical requirements:
    - Must respond within 30 seconds
    - Must return exact schema with all required fields
    - Must never ask for PIN/OTP/password
    - Must never promise refunds without authority
    - Must handle malformed input gracefully
    """
    global error_count
    start_time = time.time()

    try:
        # === STEP 1: Parse and validate request body ===
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(
                status_code=400,
                detail={"error": "Invalid JSON in request body"}
            )

        # === STEP 2: Validate required fields ===
        is_valid, error_msg = validate_request_data(body)
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail={"error": error_msg}
            )

        # === STEP 3: Sanitize inputs ===
        ticket_id = body.get("ticket_id", "")
        complaint_raw = body.get("complaint", "")
        complaint = sanitize_input(complaint_raw)

        # Detect and log prompt injection attempts (but continue processing)
        is_injection, injection_patterns = detect_prompt_injection(complaint_raw)
        if is_injection:
            print(f"⚠️ Prompt injection detected in ticket {ticket_id}: {injection_patterns}")
            # Use sanitized version but don't reject - system must be robust

        language = body.get("language")
        channel = body.get("channel")
        user_type = body.get("user_type", "customer")
        campaign_context = body.get("campaign_context")
        transaction_history_raw = body.get("transaction_history", []) or []
        metadata = body.get("metadata")

        # === STEP 4: Parse transaction history ===
        transaction_history = []
        for txn_raw in transaction_history_raw:
            try:
                txn = TransactionEntry(**txn_raw)
                transaction_history.append(txn)
            except ValidationError as ve:
                # Log but skip malformed transactions rather than failing
                print(f"⚠️ Skipping malformed transaction in {ticket_id}: {ve.errors()}")
                continue
            except Exception as e:
                print(f"⚠️ Skipping unparseable transaction in {ticket_id}: {str(e)}")
                continue

        # === STEP 5: Run investigation engine ===
        try:
            result = investigate_ticket(
                ticket_id=ticket_id,
                complaint=complaint,
                language=language,
                user_type=user_type,
                transaction_history=transaction_history,
            )
        except Exception as e:
            print(f"❌ Engine error for {ticket_id}: {str(e)}")
            traceback.print_exc()
            # Return safe fallback rather than crashing
            result = generate_safe_fallback(ticket_id, complaint, language)

        # === STEP 6: Apply safety guardrails ===
        customer_reply = result.get("customer_reply", "")
        recommended_next_action = result.get("recommended_next_action", "")
        case_type = result.get("case_type", "other")

        # Apply hard safety fixes
        fixed_reply, fixed_action, safety_fixes = apply_safety_fixes(
            customer_reply=customer_reply,
            recommended_next_action=recommended_next_action,
            case_type=case_type,
        )

        result["customer_reply"] = fixed_reply
        result["recommended_next_action"] = fixed_action

        # Final validation check
        is_safe, violations = validate_full_response(fixed_reply, fixed_action, case_type)
        if not is_safe:
            print(f"⚠️ Safety violations in {ticket_id}: {[v['type'] for v in violations]}")
            # Apply emergency fallback if still unsafe
            emergency_reply = "Thank you for reaching out. We have noted your concern and our team will review it through official channels. Please do not share your PIN or OTP with anyone."
            result["customer_reply"] = emergency_reply

        # === STEP 7: Build and return response ===
        try:
            response = AnalyzeTicketResponse(**result)
        except ValidationError as ve:
            print(f"❌ Response validation error: {ve.errors()}")
            # Return safe fallback
            fallback = generate_safe_fallback(ticket_id, complaint, language)
            response = AnalyzeTicketResponse(**fallback)

        # Performance check
        duration = time.time() - start_time
        if duration > 25:
            print(f"⚠️ Request took {duration:.2f}s, approaching 30s timeout")

        return response

    except HTTPException:
        raise
    except Exception as e:
        error_count += 1
        print(f"❌ Unhandled error in analyze_ticket: {str(e)}")
        traceback.print_exc()

        # Return safe error response
        raise HTTPException(
            status_code=500,
            detail={"error": "Internal processing error. Please try again."}
        )


# ============== SAFE FALLBACK GENERATOR ==============

def generate_safe_fallback(ticket_id: str, complaint: str, language: Optional[str]) -> dict:
    """
    Generate a completely safe fallback response when the engine fails.
    This ensures we never crash and always return valid JSON.
    """
    # Detect language for appropriate response
    detected = detect_language(complaint, language)

    if detected == "bn":
        customer_reply = "আপনার উদ্বেগের বিষয়টি আমরা নোট করেছি। আমাদের টিম এই বিষয়টি পর্যালোচনা করবে এবং আপনাকে অফিসিয়াল চ্যানেলের মাধ্যমে জানাবে। অনুগ্রহ করে কারো সাথে আপনার পিন বা ওটিপি শেয়ার করবেন না।"
        agent_summary = "গ্রাহক একটি সমস্যা রিপোর্ট করেছেন। বিস্তারিত তথ্যের অভাব।"
        next_action = "গ্রাহকের কাছ থেকে অতিরিক্ত তথ্য চান: লেনদেন আইডি, অ্যামাউন্ট এবং সমস্যার বিবরণ।"
    else:
        customer_reply = "Thank you for reaching out. We have noted your concern and our team will review it through official support channels. Please do not share your PIN or OTP with anyone."
        agent_summary = "Customer reported an issue. Insufficient detail to identify specific transaction."
        next_action = "Request additional details from customer: transaction ID, amount, and description of the issue."

    return {
        "ticket_id": ticket_id,
        "relevant_transaction_id": None,
        "evidence_verdict": "insufficient_data",
        "case_type": "other",
        "severity": "low",
        "department": "customer_support",
        "agent_summary": agent_summary,
        "recommended_next_action": next_action,
        "customer_reply": customer_reply,
        "human_review_required": False,
        "confidence": 0.3,
        "reason_codes": ["engine_fallback", "insufficient_data"],
    }


# ============== GLOBAL EXCEPTION HANDLERS ==============

@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError):
    """Handle Pydantic validation errors."""
    return JSONResponse(
        status_code=400,
        content={
            "error": "Schema validation failed",
            "details": exc.errors()
        }
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    """Handle 404 errors."""
    return JSONResponse(
        status_code=404,
        content={"error": "Endpoint not found. Use POST /analyze-ticket or GET /health"}
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc):
    """Handle 500 errors - never expose stack traces."""
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"}
    )


# ============== RUNNER ==============

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        workers=1,
    )
