"""Cost calculation engine with documented priority and landed cost adders."""

from __future__ import annotations
from datetime import date
from typing import Dict, List, Optional, Tuple

from margin_guard.schema import (
    ProductCostInfo,
    ProductMatch,
    PurchaseLine,
    SalesLine,
    SourceTrace,
)


class CostEngine:
    """Computes true cost for each product according to documented priority."""

    def __init__(
        self,
        supplier_price_list: Optional[List[PurchaseLine]] = None,
        purchase_invoices: Optional[List[PurchaseLine]] = None,
        cargo_pct: float = 0.02,
        returns_pct: float = 0.01,
        payment_terms_pct: float = 0.02,
        default_margin_for_fallback: float = 0.20,
    ):
        self.cargo_pct = cargo_pct
        self.returns_pct = returns_pct
        self.payment_terms_pct = payment_terms_pct
        self.total_markup_pct = cargo_pct + returns_pct + payment_terms_pct
        self.default_margin_for_fallback = default_margin_for_fallback

        # Index supplier price list by product_code
        self.price_list_by_code: Dict[str, PurchaseLine] = {}
        if supplier_price_list:
            for item in supplier_price_list:
                if item.product_code:
                    self.price_list_by_code[item.product_code] = item

        # Index purchase invoices chronologically by product_code
        self.purchases_by_code: Dict[str, List[PurchaseLine]] = {}
        if purchase_invoices:
            for item in purchase_invoices:
                if item.product_code:
                    self.purchases_by_code.setdefault(item.product_code, []).append(item)

            for code in self.purchases_by_code:
                # Sort by date ascending (None dates first or last)
                self.purchases_by_code[code].sort(
                    key=lambda p: (p.date is not None, p.date or date.min)
                )

    def calculate_true_cost(self, base_cost: float) -> float:
        """Apply landed cost markups (cargo, returns, financing)."""
        return base_cost * (1.0 + self.total_markup_pct)

    def get_cost_for_product(
        self,
        sales_code: str,
        match: Optional[ProductMatch] = None,
        as_of_date: Optional[date] = None,
        fallback_unit_price: Optional[float] = None
    ) -> ProductCostInfo:
        """
        Determine cost with priority:
          1. Current supplier price list
          2. Most recent purchase invoice (on or before as_of_date, or overall latest)
          3. Fallback cost
        """
        matched_code = match.matched_code if match else sales_code

        # Priority 1: Current supplier price list
        if matched_code in self.price_list_by_code:
            item = self.price_list_by_code[matched_code]
            base_cost = item.unit_cost
            true_cost = self.calculate_true_cost(base_cost)
            return ProductCostInfo(
                product_code=sales_code,
                matched_cost_code=matched_code,
                base_cost=round(base_cost, 4),
                true_cost=round(true_cost, 4),
                cost_source="supplier_price_list",
                cost_date=item.date,
                supplier=item.supplier,
                markup_pcts={
                    "cargo_pct": self.cargo_pct,
                    "returns_pct": self.returns_pct,
                    "payment_terms_pct": self.payment_terms_pct,
                },
                source_trace=item.source_trace,
            )

        # Priority 2: Most recent purchase invoice
        if matched_code in self.purchases_by_code:
            history = self.purchases_by_code[matched_code]
            selected_purchase: Optional[PurchaseLine] = None

            if as_of_date:
                # Find most recent on or before as_of_date
                prior_purchases = [p for p in history if p.date and p.date <= as_of_date]
                if prior_purchases:
                    selected_purchase = prior_purchases[-1]

            if not selected_purchase and history:
                # Take latest overall purchase
                selected_purchase = history[-1]

            if selected_purchase:
                base_cost = selected_purchase.unit_cost
                true_cost = self.calculate_true_cost(base_cost)
                return ProductCostInfo(
                    product_code=sales_code,
                    matched_cost_code=matched_code,
                    base_cost=round(base_cost, 4),
                    true_cost=round(true_cost, 4),
                    cost_source="recent_purchase",
                    cost_date=selected_purchase.date,
                    supplier=selected_purchase.supplier,
                    markup_pcts={
                        "cargo_pct": self.cargo_pct,
                        "returns_pct": self.returns_pct,
                        "payment_terms_pct": self.payment_terms_pct,
                    },
                    source_trace=selected_purchase.source_trace,
                )

        # Priority 3: User-provided fallback cost (or derived from sales price)
        if fallback_unit_price and fallback_unit_price > 0:
            base_cost = fallback_unit_price * (1.0 - self.default_margin_for_fallback)
        else:
            base_cost = 0.0

        true_cost = self.calculate_true_cost(base_cost)
        return ProductCostInfo(
            product_code=sales_code,
            matched_cost_code=matched_code,
            base_cost=round(base_cost, 4),
            true_cost=round(true_cost, 4),
            cost_source="fallback",
            cost_date=None,
            supplier=None,
            markup_pcts={
                "cargo_pct": self.cargo_pct,
                "returns_pct": self.returns_pct,
                "payment_terms_pct": self.payment_terms_pct,
            },
            source_trace=None,
        )

    def get_purchase_history(self, matched_code: str) -> List[PurchaseLine]:
        """Return chronological purchase invoices for a product."""
        return self.purchases_by_code.get(matched_code, [])
