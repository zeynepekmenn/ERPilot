from dotenv import load_dotenv

from backend.ai_engine.llm_email_parser import parse_email_with_llm


load_dotenv()


subject = "Delivery Delay Notice - PO-2026-00050"

body = """
Dear Procurement Team,

The delivery of 120 Logitech MX Master 3S units under
purchase order PO-2026-00050 has been delayed.

The original delivery date was July 20, 2026.
The new delivery date is August 25, 2026.

Supplier: TechSource Ltd
"""


try:
    result = parse_email_with_llm(subject, body)

    print("\n===== BULUTISTAN LLM RESULT =====\n")

    for key, value in result.items():
        print(f"{key:22}: {value}")

except Exception as error:
    print("\n===== TEST FAILED =====\n")
    print(error)