import pytest

from zuban_ai.router import classify_intent


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Mera order kab ayega?", "order_status"),
        ("Parcel kahan hai", "order_status"),
        ("Tracking bhej dein", "order_status"),
        ("Item return karna hai", "return"),
        ("Size exchange karna hai", "return"),
        ("Product wapas bhejna hai", "return"),
        ("Mera refund kab milega", "refund"),
        ("Paisy wapis kar dein", "refund"),
        ("Payment wapis chahiye", "refund"),
        ("Product damage aya hai", "complaint"),
        ("Mujhe shikayat hai", "complaint"),
        ("Delivery bohat late hai", "complaint"),
        ("Is ki qeemat kya hai", "product_question"),
        ("Blue color available hai?", "product_question"),
        ("Product ki details batao", "product_question"),
        ("Assalam o alaikum", "chitchat"),
        ("Shukriya", "chitchat"),
        ("Hello dost", "chitchat"),
    ],
)
def test_classifies_six_intents(message: str, expected: str) -> None:
    assert classify_intent(message) == expected


def test_empty_or_unmatched_text_defaults_to_chitchat() -> None:
    assert classify_intent("") == "chitchat"
    assert classify_intent("xyz abc") == "chitchat"
