import json
import re
import unittest

from backend.ai_engine.decision_engine import make_decision
from backend.api.operations import _price_cause_insight
from backend.mail_listener.email_parser import (
    extract_email_information,
)
from backend.models.supplier_message import SupplierMessage


class SupplierEmailDecisionTests(unittest.TestCase):
    def test_price_insight_explains_likely_cause_in_two_sentences(self) -> None:
        message = SupplierMessage(
            sender_email="supplier@example.com",
            subject="PO-2026-99103 birim fiyat güncellemesi",
            body_text=(
                "Elektronik bileşen ve navlun maliyetlerindeki artış nedeniyle "
                "birim fiyatı güncelliyoruz."
            ),
            event_type="SupplierPriceIncrease",
            parsed_payload_json=json.dumps(
                {
                    "event_type": "SupplierPriceIncrease",
                    "purchase_order": "PO-2026-99103",
                    "product": "Gaming Headset",
                    "old_price": 1000,
                    "new_price": 1250,
                    "currency": "TRY",
                }
            ),
        )

        insight = _price_cause_insight(message)

        self.assertIsNotNone(insight)
        self.assertIn("lojistik", insight)
        self.assertIn("Yüzde 25.0", insight)
        self.assertEqual(
            len(re.findall(r"[.!?](?:\s|$)", insight or "")),
            2,
        )

    def test_delivery_delay_email_creates_mitigation(self) -> None:
        decision = make_decision(
            {
                "event_type": "SupplierDeliveryDelay",
                "purchase_order": "PO-2026-99001",
                "product": "Supplier Delay Demo Product",
                "supplier": "Demo Supplier",
                "quantity": 120,
                "old_delivery_date": "2026-07-01",
                "new_delivery_date": "2026-07-08",
            }
        )

        self.assertEqual(
            decision["action"],
            "UpdateDeliveryDateAndMitigateRisk",
        )
        self.assertEqual(decision["delay_days"], 7)
        self.assertEqual(decision["priority"], "High")

    def test_price_increase_email_holds_purchase_order(self) -> None:
        decision = make_decision(
            {
                "event_type": "SupplierPriceIncrease",
                "purchase_order": "PO-2026-99103",
                "product": "Price Anomaly Demo Product",
                "supplier": "Demo Supplier",
                "old_price": 1050,
                "new_price": 1800,
                "currency": "TRY",
                "effective_date": "2026-08-01",
            }
        )

        self.assertEqual(
            decision["action"],
            "HoldPurchaseOrderAndRequestApproval",
        )
        self.assertEqual(decision["priority"], "Critical")
        self.assertAlmostEqual(
            decision["increase_percentage"],
            71.43,
        )

    def test_turkish_confirmed_delay_email_is_parsed(self) -> None:
        body = """
Merhaba,

Sipariş numarası: PO-2026-99201
Ürün: ERPilot Email Delay Test Product
Sipariş miktarı: 50 adet
Planlanan eski teslimat tarihi: 2026-07-29
Kesin yeni teslimat tarihi: 2026-08-05
Gecikme süresi: 7 gün
Gecikme nedeni: Üretim hattındaki teknik arıza
Durum: Teslimat 7 gün gecikecektir.
""".strip()
        information = extract_email_information(
            "Kesin Teslimat Tarihi Güncellemesi - PO-2026-99201",
            body,
        )
        decision = make_decision(information)

        self.assertEqual(
            information["event_type"],
            "SupplierDeliveryDelay",
        )
        self.assertEqual(
            information["old_delivery_date"],
            "2026-07-29",
        )
        self.assertEqual(
            information["new_delivery_date"],
            "2026-08-05",
        )
        self.assertEqual(
            decision["action"],
            "UpdateDeliveryDateAndMitigateRisk",
        )
        self.assertEqual(decision["delay_days"], 7)


if __name__ == "__main__":
    unittest.main()
