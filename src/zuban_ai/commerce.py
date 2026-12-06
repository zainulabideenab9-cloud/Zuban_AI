"""Small typed commerce repository/service layer."""
import hashlib
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from zuban_ai.models import Complaint, Customer, Order, Product, Refund, ReturnRequest


@dataclass(frozen=True)
class ServiceResult:
    found: bool
    data: dict[str, object] | None = None
    message: str = ""

def hash_sender(sender_id: str) -> str:
    return hashlib.sha256(sender_id.encode("utf-8")).hexdigest()

def get_order_status(session: Session, order_id: str) -> ServiceResult:
    row = session.scalar(select(Order).where(Order.order_id == order_id))
    if row is None:
        return ServiceResult(False, message="Order record nahi mila.")
    return ServiceResult(True, {"order_id": row.order_id, "status": row.status}, "Order mil gaya.")

def get_refund_status(session: Session, order_id: str) -> ServiceResult:
    row = session.scalar(select(Refund).where(Refund.order_id == order_id))
    if row is None:
        return ServiceResult(False, message="Is order ka refund record nahi mila.")
    return ServiceResult(True, {"refund_id": row.refund_id, "order_id": row.order_id,
                                "status": row.status, "amount": row.amount}, "Refund record mil gaya.")

def _redact_phone_numbers(value: str) -> str:
    # Redact phone-like digit sequences before any free-text persistence.
    return re.sub(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)", "[redacted-number]", value)

def create_return_request(session: Session, order_id: str, sender_id: str, reason: str) -> ServiceResult:
    order = session.scalar(select(Order).where(Order.order_id == order_id))
    if order is None:
        return ServiceResult(False, message="Order record nahi mila.")
    customer_hash = hash_sender(sender_id)
    row = ReturnRequest(request_id="RET-" + uuid.uuid4().hex[:10].upper(),
                        order_id=order_id, customer_hash=customer_hash,
                        reason=_redact_phone_numbers(reason[:500]) or "Reason not provided")
    session.add(row)
    session.commit()
    return ServiceResult(True, {"request_id": row.request_id, "order_id": order_id,
                                "status": row.status}, "Return request darj ho gayi.")

def get_product_info(session: Session, product_id: str | None = None, query: str | None = None) -> ServiceResult:
    stmt = select(Product)
    if product_id:
        stmt = stmt.where(Product.product_id == product_id)
    elif query and query.strip():
        stmt = stmt.where(Product.name.ilike(f"%{query.strip()[:80]}%"))
    else:
        return ServiceResult(False, message="Product ka naam ya ID dein.")
    row = session.scalar(stmt.limit(1))
    if row is None:
        return ServiceResult(False, message="Product ki maloomat nahi mili.")
    return ServiceResult(True, {"product_id": row.product_id, "name": row.name,
                                "description": row.description, "price": row.price,
                                "stock_quantity": row.stock_quantity}, "Product mil gaya.")

def create_complaint(session: Session, sender_id: str, message: str,
                     order_id: str | None = None) -> ServiceResult:
    row = Complaint(complaint_id="CMP-" + uuid.uuid4().hex[:10].upper(),
                    customer_hash=hash_sender(sender_id), order_id=order_id,
                    message=_redact_phone_numbers(message[:2000]))
    session.add(row)
    session.commit()
    return ServiceResult(True, {"complaint_id": row.complaint_id, "status": row.status},
                         "Aap ki complaint darj ho gayi.")

def seed_demo_data(session: Session) -> None:
    """Insert explicitly synthetic records
    safe to call repeatedly in tests."""
    if session.scalar(select(Order).where(Order.order_id == "DEMO-ORDER-001")):
        return
    customer = Customer(sender_hash=hash_sender("SYNTHETIC-SENDER-001"),
                        display_label="Synthetic demo customer")
    product = Product(product_id="DEMO-PROD-001", name="Demo Wireless Headphones",
                       description="Synthetic demo product; no real inventory.", price=2500.0,
                       stock_quantity=12)
    session.add_all([customer, product])
    session.flush()
    order = Order(order_id="DEMO-ORDER-001", customer_id=customer.id, status="shipped")
    session.add(order)
    session.flush()
    from zuban_ai.models import OrderItem
    session.add(OrderItem(order_id=order.id, product_id=product.id, quantity=1, unit_price=2500.0))
    session.add(Refund(refund_id="DEMO-REFUND-001", order_id=order.order_id,
                       status="processing", amount=2500.0))
    session.commit()

def extract_order_id(text: str) -> str | None:
    match = re.search(r"\b(DEMO-ORDER-[A-Z0-9-]+)\b", text.upper())
    return match.group(1) if match else None

def extract_product_id(text: str) -> str | None:
    match = re.search(r"\b(DEMO-PROD-[A-Z0-9-]+)\b", text.upper())
    return match.group(1) if match else None
