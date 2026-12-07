import os
import unittest


os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("MAIL_POLL_ENABLED", "false")
os.environ.setdefault("RULE_POLL_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from backend.auth import hash_password, verify_password  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.main import app  # noqa: E402


class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "Guvenli-Test-123!"
        settings.erpilot_auth_username = "admin@example.com"
        settings.erpilot_auth_password_hash = hash_password(cls.password)
        settings.erpilot_session_secret = "s" * 64
        settings.erpilot_auth_cookie_secure = False
        settings.erpilot_api_key = "integration-api-key"
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def tearDown(self):
        self.client.post("/auth/logout")

    def test_password_hash_round_trip(self):
        encoded = hash_password("Ornek-Parola-123!")
        self.assertTrue(verify_password("Ornek-Parola-123!", encoded))
        self.assertFalse(verify_password("yanlis", encoded))

    def test_health_and_login_page_are_public(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        root = self.client.get("/")
        self.assertEqual(root.status_code, 200)
        self.assertIn("text/html", root.headers.get("content-type", ""))

    def test_inventory_is_closed_without_session(self):
        response = self.client.get("/inventory")
        self.assertEqual(response.status_code, 401)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            "/auth/login",
            json={
                "username": "admin@example.com",
                "password": "yanlis-parola",
            },
        )
        self.assertEqual(response.status_code, 401)

    def test_login_session_and_logout(self):
        login = self.client.post(
            "/auth/login",
            json={
                "username": "admin@example.com",
                "password": self.password,
            },
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn("httponly", login.headers.get("set-cookie", "").lower())

        session = self.client.get("/auth/session").json()
        self.assertTrue(session["authenticated"])
        self.assertEqual(
            session["user"]["username"],
            "admin@example.com",
        )
        self.assertEqual(self.client.get("/inventory").status_code, 200)

        self.client.post("/auth/logout")
        self.assertEqual(self.client.get("/inventory").status_code, 401)

    def test_existing_api_key_integration_still_works(self):
        response = self.client.get(
            "/inventory",
            headers={"X-ERPilot-Key": "integration-api-key"},
        )
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
