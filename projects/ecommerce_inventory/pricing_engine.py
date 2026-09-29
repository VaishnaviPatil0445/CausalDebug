"""
pricing_engine.py
=================
Core pricing calculation engine for Ecommerce Inventory.
"""

def calculate_discounted_price(base_price: float, promo_code_data: dict) -> float:
    """
    Calculates the final price after applying discount from promo_code_data.
    
    Bug: Directly subscripts promo_code_data['discount_rate']. If the promo code 
    only contains metadata (e.g. {'code': 'FREESHIP'}) without an explicit rate,
    it raises KeyError: 'discount_rate'.
    """
    rate = promo_code_data.get("discount_rate", 0.0)
    return round(base_price * (1.0 - rate), 2)
