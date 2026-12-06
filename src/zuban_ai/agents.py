"""Deterministic specialist workflow functions
no LLM or external calls."""
from sqlalchemy.orm import Session

from zuban_ai.commerce import (
    create_complaint,
    create_return_request,
    extract_order_id,
    extract_product_id,
    get_order_status,
    get_product_info,
    get_refund_status,
)
from zuban_ai.router import Intent
from zuban_ai.schemas import ParsedWhatsAppEvent, WorkflowAgentResponse

FALLBACK_MESSAGE = "Maazrat, main is waqt aap ki request confirm nahi kar saka. Main aap ko human support team tak pohanchane ki sifarish karta hoon."

def _response(intent: Intent, message: str, confidence: float = 0.9,
              handoff: bool = False, reference_id: str | None = None) -> WorkflowAgentResponse:
    return WorkflowAgentResponse(intent=intent, message=message, confidence=confidence,
                                  handoff_required=handoff, reference_id=reference_id)

def _fallback(intent: Intent) -> WorkflowAgentResponse:
    return _response(intent, FALLBACK_MESSAGE, 0.2, True)

def order_status_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    order_id = extract_order_id(event.text or "")
    if not order_id:
        return _fallback(intent)
    result = get_order_status(session, order_id)
    if not result.found:
        return _fallback(intent)
    return _response(intent, f"Aap ke order {order_id} ka status: {result.data['status']}.", reference_id=order_id)

def refund_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    order_id = extract_order_id(event.text or "")
    if not order_id:
        return _fallback(intent)
    result = get_refund_status(session, order_id)
    if not result.found:
        return _fallback(intent)
    return _response(intent, f"Order {order_id} ka refund status: {result.data['status']}.", reference_id=str(result.data["refund_id"]))

def return_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    order_id = extract_order_id(event.text or "")
    if not order_id:
        return _fallback(intent)
    result = create_return_request(session, order_id, event.sender_id, event.text or "")
    if not result.found:
        return _fallback(intent)
    return _response(intent, f"Aap ki return request darj ho gayi hai. Request ID: {result.data['request_id']}.",
                     reference_id=str(result.data["request_id"]))

def complaint_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    order_id = extract_order_id(event.text or "")
    result = create_complaint(session, event.sender_id, event.text or "", order_id)
    return _response(intent, f"Aap ki complaint darj ho gayi hai. Reference: {result.data['complaint_id']}.",
                     reference_id=str(result.data["complaint_id"]))

def product_question_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    text = event.text or ""
    product_id = extract_product_id(text)
    result = get_product_info(session, product_id=product_id) if product_id else None
    if result is None or not result.found:
        stop_words = {"what", "price", "qeemat", "available", "availability", "kya", "hai",
                      "ka", "ki", "ke", "please", "batao", "detail", "details", "product"}
        candidates = [word.strip("?!.,") for word in text.split()
                      if len(word.strip("?!.,").strip()) > 3
                      and word.strip("?!.,").lower() not in stop_words]
        result = None
        for candidate in candidates:
            candidate_result = get_product_info(session, query=candidate)
            if candidate_result.found:
                result = candidate_result
                break
    if result is None or not result.found:
        return _fallback(intent)
    data = result.data
    return _response(intent, f"{data['name']} ki qeemat Rs. {data['price']} hai. Stock: {data['stock_quantity']}.",
                     reference_id=str(data["product_id"]))

def chitchat_agent(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    return _response(intent, "Assalam-o-alaikum! Main Zuban AI support assistant hoon. Aap order, return, refund ya product ke baray mein pooch sakte hain.", 0.75)

def run_specialist(event: ParsedWhatsAppEvent, intent: Intent, session: Session) -> WorkflowAgentResponse:
    """Dispatch safely
    failures become a handoff response, never raw exceptions."""
    agents = {"order_status": order_status_agent, "refund": refund_agent, "return": return_agent,
              "complaint": complaint_agent, "product_question": product_question_agent,
              "chitchat": chitchat_agent}
    try:
        return agents[intent](event, intent, session)
    except Exception:
        session.rollback()
        return _fallback(intent)
