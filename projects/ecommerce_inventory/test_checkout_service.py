"""
test_checkout_service.py
========================
Unit tests for checkout_service.py.
"""
import unittest
from checkout_service import apply_cart_promo

class TestCheckoutService(unittest.TestCase):
    def test_cart_promo_standard(self):
        # 10% discount on $200 -> $180
        total = apply_cart_promo(200.0, {"code": "SAVE10", "discount_rate": 0.10})
        self.assertEqual(total, 180.0)

    def test_cart_promo_missing_rate(self):
        # When rate is omitted, should safely default to 0.0 -> $200
        total = apply_cart_promo(200.0, {"code": "WELCOME"})
        self.assertEqual(total, 200.0)

if __name__ == "__main__":
    unittest.main()
