#!/usr/bin/env python3
"""Send an explicitly requested WhatsApp Cloud API test message.

Run only after Meta credentials, recipient allow-listing, and public setup are
complete. The default is Meta's ``hello_world`` template; ``--dry-run`` never
opens a network connection.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

# Support direct execution from a source checkout without requiring editable install.
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zuban_ai.config import get_settings  # noqa: E402
from zuban_ai.outbound import build_template_payload, build_text_payload  # noqa: E402
from zuban_ai.whatsapp_client import WhatsAppAPIError, WhatsAppCloudAPIClient  # noqa: E402

PHONE_RE = re.compile(r"^\+?[1-9]\d{7,14}$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a controlled WhatsApp Cloud API test message")
    parser.add_argument("--to", required=True, help="Approved recipient number in international format")
    parser.add_argument("--text", help="Optional free-form text (only within an open service window)")
    parser.add_argument("--template", default="hello_world", help="Template name; default: hello_world")
    parser.add_argument("--language", default="en_US", help="Template language; default: en_US")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print payload without network access")
    return parser.parse_args()


async def send(args: argparse.Namespace) -> int:
    recipient = args.to.strip()
    if not PHONE_RE.fullmatch(recipient):
        print("Invalid recipient format. Use country code and digits, with optional leading +.", file=sys.stderr)
        return 2
    recipient = recipient.removeprefix("+")
    payload = (
        build_text_payload(recipient, args.text)
        if args.text
        else build_template_payload(recipient, args.template, args.language)
    )
    if args.dry_run:
        print(json.dumps({"dry_run": True, "payload": payload}, indent=2))
        return 0

    settings = get_settings()
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        print("Missing WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID in the environment.", file=sys.stderr)
        return 2
    try:
        message_id = await WhatsAppCloudAPIClient(settings).send_message(payload)
    except WhatsAppAPIError as exc:
        print(
            "WhatsApp test send failed: "
            f"status={exc.status_code}, error_code={exc.error_code}, attempts={exc.attempts}",
            file=sys.stderr,
        )
        return 1
    print(f"WhatsApp test message accepted by Meta. Message ID: {message_id or 'not returned'}")
    return 0


def main() -> int:
    args = parse_args()
    return asyncio.run(send(args))


if __name__ == "__main__":
    raise SystemExit(main())
