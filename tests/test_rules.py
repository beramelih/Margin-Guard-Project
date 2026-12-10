"""Unit tests for margin rules in rules.py."""

from datetime import date
import pytest

from margin_guard.costing import CostEngine
from margin_guard.rules import (
    rule_below_target_margin,
    rule_discount_above_policy,
    rule_negative_margin,
    rule_stale_price,
    rule_thin_customer,
)
from margin_guard.schema import (
    FindingType,
    ProductMatch,
    PurchaseLine,
    SalesLine,
    Severity,
    SourceTrace,
    TargetMargin,
)


def make_trace(row: int = 10) -> SourceTrace:
    return SourceTrace(file_name="test.xlsx", sheet_name="Sheet1", row_number=row)


def make_sales_line(
    product_code: str = "P1",
    product_name: str = "Test Ürün",
    quantity: float = 10.0,
    unit_price: float = 100.0,
    discount_pct: float = 0.0,
    customer: str = "Müşteri A",
    line_date: date = date(2024, 6, 1),
    category: str = "Genel",
    row_num: int = 1
) -> SalesLine:
    net_p = unit_price * (1.0 - discount_pct)
    return SalesLine(
        line_id=f"test:{row_num}",
        date=line_date,
        invoice_no="INV-100",
        customer=customer,
        product_code=product_code,
        product_name=product_name,
        quantity=quantity,
        unit_price=unit_price,
        discount_pct=discount_pct,
        line_total=quantity * net_p,
        category=category,
        source_trace=make_trace(row_num)
    )


class TestRules:
    def test_negative_margin_rule(self):
        # Base cost 100 TL, markups 5% -> True cost = 105 TL
        cost_engine = CostEngine(
            supplier_price_list=[
                PurchaseLine(
                    line_id="c1",
                    supplier="Tedarikçi X",
                    product_code="P1",
                    product_name="Test Ürün",
                    unit_cost=100.0,
                    source_trace=make_trace(1)
                )
            ],
            cargo_pct=0.02,
            returns_pct=0.01,
            payment_terms_pct=0.02
        )

        # Sold at 90 TL (below true cost 105 TL)
        line = make_sales_line(product_code="P1", unit_price=90.0, quantity=5.0)
        findings = rule_negative_margin([line], cost_engine, {})

        assert len(findings) == 1
        f = findings[0]
        assert f.type == FindingType.NEGATIVE_MARGIN
        assert f.severity == Severity.CRITICAL
        assert f.impact_tl == (105.0 - 90.0) * 5.0
        assert f.evidence["loss_per_unit"] == 15.0

    def test_below_target_margin_rule(self):
        # True cost = 100 TL. Target margin = 20% -> Target price = 100 / (1 - 0.20) = 125 TL
        cost_engine = CostEngine(
            supplier_price_list=[
                PurchaseLine(
                    line_id="c1",
                    supplier="Tedarikçi X",
                    product_code="P1",
                    product_name="Test Ürün",
                    unit_cost=100.0,
                    source_trace=make_trace(1)
                )
            ],
            cargo_pct=0.0,
            returns_pct=0.0,
            payment_terms_pct=0.0
        )

        targets = [TargetMargin(category_or_code="Genel", target_margin_pct=0.20)]

        # Sold at 110 TL (actual margin = 10 / 110 = 9.09% < 20%)
        line = make_sales_line(product_code="P1", unit_price=110.0, quantity=10.0)
        findings = rule_below_target_margin([line], cost_engine, {}, targets)

        assert len(findings) == 1
        f = findings[0]
        assert f.type == FindingType.BELOW_TARGET_MARGIN
        assert f.impact_tl == round((125.0 - 110.0) * 10.0, 2)

    def test_discount_above_policy_rule(self):
        # Max policy discount 15%, invoice gave 25%
        line = make_sales_line(product_code="P1", unit_price=100.0, discount_pct=0.25, quantity=10.0)
        findings = rule_discount_above_policy([line], max_discount_pct=0.15)

        assert len(findings) == 1
        f = findings[0]
        assert f.type == FindingType.DISCOUNT_ABOVE_POLICY
        # Excess discount 10% on 1000 TL = 100 TL
        assert f.impact_tl == 100.0

    def test_stale_price_rule(self):
        # Product cost rose by 30% on June 1, but sales price did not adjust
        p_purchases = [
            PurchaseLine(
                line_id="p1", date=date(2024, 1, 15), supplier="Sup",
                product_code="P1", product_name="Test Ürün", unit_cost=100.0,
                source_trace=make_trace(1)
            ),
            PurchaseLine(
                line_id="p2", date=date(2024, 6, 1), supplier="Sup",
                product_code="P1", product_name="Test Ürün", unit_cost=130.0,
                source_trace=make_trace(2)
            ),
        ]
        cost_engine = CostEngine(
            purchase_invoices=p_purchases,
            cargo_pct=0.0, returns_pct=0.0, payment_terms_pct=0.0
        )

        sales = [
            # Sold before June 1 at 125 TL
            make_sales_line(product_code="P1", unit_price=125.0, line_date=date(2024, 3, 1), row_num=10),
            # Sold after June 1 STILL at 125 TL
            make_sales_line(product_code="P1", unit_price=125.0, line_date=date(2024, 7, 1), row_num=11),
        ]

        targets = [TargetMargin(category_or_code="Genel", target_margin_pct=0.20)]
        findings = rule_stale_price(sales, cost_engine, {}, targets, cost_increase_threshold_pct=0.10)

        assert len(findings) == 1
        f = findings[0]
        assert f.type == FindingType.STALE_PRICE
        assert f.evidence["old_cost"] == 100.0
        assert f.evidence["new_cost"] == 130.0

    def test_thin_customer_rule(self):
        cost_engine = CostEngine(
            supplier_price_list=[
                PurchaseLine(
                    line_id="c1", supplier="Sup", product_code="P1",
                    product_name="P1", unit_cost=95.0, source_trace=make_trace(1)
                )
            ],
            cargo_pct=0.0, returns_pct=0.0, payment_terms_pct=0.0
        )

        # Customer buys 100 units at 100 TL -> Revenue = 10,000 TL, Cost = 9,500 TL -> Margin = 5% (< 12%)
        line = make_sales_line(
            product_code="P1", unit_price=100.0, quantity=100.0, customer="Müşteri Düşük Marj"
        )
        findings = rule_thin_customer(
            [line], cost_engine, {}, thin_customer_threshold_pct=0.12, target_margin_pct=0.20
        )

        assert len(findings) == 1
        f = findings[0]
        assert f.type == FindingType.THIN_CUSTOMER
        assert f.evidence["actual_margin_pct"] == 0.05
