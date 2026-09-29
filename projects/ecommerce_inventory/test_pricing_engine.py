"""
test_pricing_engine.py
======================
Unit tests for pricing_engine.py.
"""
import unittest
from pricing_engine import calculate_discounted_price

class TestPricingEngine(unittest.TestCase):
    def test_standard_discount(self):
        # 20% discount on $100 -> $80
        price = calculate_discounted_price(100.0, {"code": "SPRING20", "discount_rate": 0.20})
        self.assertEqual(price, 80.0)

    def test_promo_without_explicit_rate(self):
        # Default fallback to 0.0 discount when no rate key exists -> $100
        price = calculate_discounted_price(100.0, {"code": "FREESHIP"})
        self.assertEqual(price, 100.0)

if __name__ == "__main__":
    unittest.main()
