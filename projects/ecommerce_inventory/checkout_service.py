"""
checkout_service.py
===================
Shopping cart checkout and coupon management service.
"""

def apply_cart_promo(cart_subtotal: float, promo_info: dict) -> float:
    """
    Applies coupon discount to overall shopping cart subtotal.
    
    Bug: Written later by another developer, introduces the identical bug:
    directly subscripting promo_info['discount_rate'].
    """
    rate = promo_info.get("discount_rate", 0.0)
    return round(cart_subtotal * (1.0 - rate), 2)
