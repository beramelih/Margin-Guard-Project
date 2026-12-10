"""Deterministic margin leak detection rules engine."""

from __future__ import annotations
from datetime import date
from typing import Any, Dict, List, Optional

from margin_guard.costing import CostEngine
from margin_guard.schema import (
    Finding,
    FindingType,
    ProductCostInfo,
    ProductMatch,
    SalesLine,
    Severity,
    SourceTrace,
    TargetMargin,
)


def get_target_margin_pct(
    product_code: str,
    category: Optional[str],
    targets: List[TargetMargin],
    default_target: float = 0.20
) -> float:
    """Resolve target margin by product code, category, or default fallback."""
    # Check exact product code
    for t in targets:
        if not t.is_category and t.category_or_code.strip() == product_code.strip():
            return t.target_margin_pct

    # Check category
    if category:
        cat_clean = category.strip().lower()
        for t in targets:
            if t.category_or_code.strip().lower() == cat_clean:
                return t.target_margin_pct

    return default_target


def rule_negative_margin(
    sales_lines: List[SalesLine],
    cost_engine: CostEngine,
    matches: Dict[str, ProductMatch]
) -> List[Finding]:
    """Flag invoice lines where net unit selling price is below true cost."""
    findings: List[Finding] = []

    for line in sales_lines:
        match = matches.get(line.product_code)
        cost_info = cost_engine.get_cost_for_product(
            sales_code=line.product_code,
            match=match,
            as_of_date=line.date,
            fallback_unit_price=line.unit_price
        )

        true_cost = cost_info.true_cost
        net_price = line.net_unit_price

        if true_cost > 0 and net_price < true_cost:
            loss_per_unit = true_cost - net_price
            impact_tl = round(loss_per_unit * line.quantity, 2)
            margin_pct = round((net_price - true_cost) / net_price, 4) if net_price > 0 else -1.0

            findings.append(Finding(
                id=f"NEG-{line.line_id}",
                type=FindingType.NEGATIVE_MARGIN,
                entity_type="product",
                entity_id=line.product_code,
                entity_name=line.product_name,
                title=f"Negatif Marj: {line.product_name} maliyetin altında satıldı",
                description=(
                    f"{line.customer} müşterisine satılan {line.product_code} ürününün net satış fiyatı "
                    f"({net_price:,.2f} TL), nihai maliyetin ({true_cost:,.2f} TL) altında kalmıştır."
                ),
                severity=Severity.CRITICAL,
                impact_tl=impact_tl,
                evidence={
                    "invoice_no": line.invoice_no,
                    "date": line.date.isoformat(),
                    "customer": line.customer,
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "discount_pct": line.discount_pct,
                    "net_unit_price": net_price,
                    "base_cost": cost_info.base_cost,
                    "true_cost": true_cost,
                    "cost_source": cost_info.cost_source,
                    "margin_pct": margin_pct,
                    "loss_per_unit": round(loss_per_unit, 2),
                },
                rule_name="NEGATIVE_MARGIN",
                thresholds={"min_permitted_margin": 0.0},
                source_traces=[line.source_trace],
            ))

    return findings


def rule_below_target_margin(
    sales_lines: List[SalesLine],
    cost_engine: CostEngine,
    matches: Dict[str, ProductMatch],
    targets: List[TargetMargin],
    default_target: float = 0.20
) -> List[Finding]:
    """Flag invoice lines where margin is below the target threshold."""
    findings: List[Finding] = []

    for line in sales_lines:
        match = matches.get(line.product_code)
        cost_info = cost_engine.get_cost_for_product(
            sales_code=line.product_code,
            match=match,
            as_of_date=line.date,
            fallback_unit_price=line.unit_price
        )

        true_cost = cost_info.true_cost
        net_price = line.net_unit_price
        target_pct = get_target_margin_pct(line.product_code, line.category, targets, default_target)

        if net_price <= 0 or true_cost <= 0:
            continue

        actual_margin = (net_price - true_cost) / net_price

        # If below target and not already negative (or if negative, keep positive difference to target price)
        if actual_margin < target_pct:
            target_unit_price = true_cost / (1.0 - target_pct) if target_pct < 1.0 else true_cost * 1.2
            impact_tl = round(max(0.0, (target_unit_price - net_price) * line.quantity), 2)

            severity = Severity.HIGH if actual_margin < (target_pct * 0.5) else Severity.MEDIUM

            findings.append(Finding(
                id=f"BTM-{line.line_id}",
                type=FindingType.BELOW_TARGET_MARGIN,
                entity_type="product",
                entity_id=line.product_code,
                entity_name=line.product_name,
                title=f"Hedef Marj Altında: {line.product_name} (%{actual_margin * 100:.1f} < %{target_pct * 100:.1f})",
                description=(
                    f"{line.product_code} ürünü %{actual_margin * 100:.1f} gerçekleşen marj ile satıldı "
                    f"(Hedef: %{target_pct * 100:.1f})."
                ),
                severity=severity,
                impact_tl=impact_tl,
                evidence={
                    "invoice_no": line.invoice_no,
                    "date": line.date.isoformat(),
                    "customer": line.customer,
                    "quantity": line.quantity,
                    "net_unit_price": round(net_price, 2),
                    "true_cost": round(true_cost, 2),
                    "actual_margin_pct": round(actual_margin, 4),
                    "target_margin_pct": round(target_pct, 4),
                    "target_unit_price": round(target_unit_price, 2),
                    "price_gap_per_unit": round(target_unit_price - net_price, 2),
                },
                rule_name="BELOW_TARGET_MARGIN",
                thresholds={"target_margin_pct": target_pct},
                source_traces=[line.source_trace],
            ))

    return findings


def rule_stale_price(
    sales_lines: List[SalesLine],
    cost_engine: CostEngine,
    matches: Dict[str, ProductMatch],
    targets: List[TargetMargin],
    cost_increase_threshold_pct: float = 0.10,
    default_target: float = 0.20
) -> List[Finding]:
    """
    Flag products where supplier cost increased by >= threshold%, but the
    distributor did not adjust their selling price afterward.
    """
    findings: List[Finding] = []

    # Group sales lines by product
    sales_by_product: Dict[str, List[SalesLine]] = {}
    for line in sales_lines:
        sales_by_product.setdefault(line.product_code, []).append(line)

    for p_code, p_sales in sales_by_product.items():
        match = matches.get(p_code)
        matched_code = match.matched_code if match else p_code
        purchases = cost_engine.get_purchase_history(matched_code)

        if len(purchases) < 2:
            continue

        # Look for significant purchase cost increase
        for i in range(len(purchases) - 1):
            p_old = purchases[i]
            p_new = purchases[i + 1]

            if not p_old.date or not p_new.date:
                continue

            old_cost = p_old.unit_cost
            new_cost = p_new.unit_cost

            if old_cost <= 0:
                continue

            increase_pct = (new_cost - old_cost) / old_cost
            if increase_pct >= cost_increase_threshold_pct:
                # Check sales prices before vs after p_new.date
                sales_before = [s for s in p_sales if s.date < p_new.date]
                sales_after = [s for s in p_sales if s.date >= p_new.date]

                if not sales_after:
                    continue

                avg_price_before = (
                    sum(s.net_unit_price * s.quantity for s in sales_before) /
                    sum(s.quantity for s in sales_before)
                ) if sales_before else 0.0

                avg_price_after = (
                    sum(s.net_unit_price * s.quantity for s in sales_after) /
                    sum(s.quantity for s in sales_after)
                )

                target_pct = get_target_margin_pct(p_code, p_sales[0].category, targets, default_target)
                if avg_price_before > 0:
                    baseline_price = avg_price_before
                else:
                    old_true_cost = cost_engine.calculate_true_cost(old_cost)
                    baseline_price = old_true_cost / (1.0 - target_pct) if target_pct < 1.0 else old_true_cost * 1.2

                expected_min_price = baseline_price * (1.0 + (increase_pct * 0.8))

                if avg_price_after < expected_min_price:
                    new_true_cost = cost_engine.calculate_true_cost(new_cost)
                    suggested_price = new_true_cost / (1.0 - target_pct) if target_pct < 1.0 else new_true_cost * 1.2
                    total_post_qty = sum(s.quantity for s in sales_after)
                    impact_tl = round(max(0.0, (suggested_price - avg_price_after) * total_post_qty), 2)

                    traces = [p_new.source_trace] + [s.source_trace for s in sales_after[:3]]

                    findings.append(Finding(
                        id=f"STALE-{p_code}-{p_new.date.isoformat()}",
                        type=FindingType.STALE_PRICE,
                        entity_type="product",
                        entity_id=p_code,
                        entity_name=p_sales[0].product_name,
                        title=f"Maliyet Artışı Yansıtılmadı (Eski Fiyat): {p_sales[0].product_name}",
                        description=(
                            f"{p_new.date.strftime('%d.%m.%Y')} tarihinde alış maliyeti %{increase_pct * 100:.1f} "
                            f"artmasına rağmen ({old_cost:,.2f} TL -> {new_cost:,.2f} TL), ortalama satış fiyatı "
                            f"artırılmamıştır ({avg_price_before:,.2f} TL -> {avg_price_after:,.2f} TL)."
                        ),
                        severity=Severity.HIGH,
                        impact_tl=impact_tl,
                        evidence={
                            "old_cost": round(old_cost, 2),
                            "new_cost": round(new_cost, 2),
                            "cost_increase_pct": round(increase_pct, 4),
                            "increase_date": p_new.date.isoformat(),
                            "avg_sales_price_before": round(avg_price_before, 2),
                            "avg_sales_price_after": round(avg_price_after, 2),
                            "units_sold_after_increase": round(total_post_qty, 2),
                            "suggested_price": round(suggested_price, 2),
                        },
                        rule_name="STALE_PRICE",
                        thresholds={"cost_increase_threshold_pct": cost_increase_threshold_pct},
                        source_traces=traces,
                    ))
                break  # flag latest significant increase

    return findings


def rule_discount_above_policy(
    sales_lines: List[SalesLine],
    max_discount_pct: float = 0.15
) -> List[Finding]:
    """Flag transactions where line discount exceeds allowed company policy."""
    findings: List[Finding] = []

    for line in sales_lines:
        if line.discount_pct > max_discount_pct:
            excess_pct = line.discount_pct - max_discount_pct
            base_total = line.unit_price * line.quantity
            impact_tl = round(base_total * excess_pct, 2)

            severity = Severity.HIGH if line.discount_pct > (max_discount_pct + 0.10) else Severity.MEDIUM

            findings.append(Finding(
                id=f"DISC-{line.line_id}",
                type=FindingType.DISCOUNT_ABOVE_POLICY,
                entity_type="customer",
                entity_id=line.customer,
                entity_name=line.customer,
                title=f"Yetki Aşımı İskonto: {line.customer} (%{line.discount_pct * 100:.1f} > %{max_discount_pct * 100:.1f})",
                description=(
                    f"{line.invoice_no} numaralı faturada {line.product_name} için uygulanan "
                    f"%{line.discount_pct * 100:.1f} iskonto, izin verilen azami %{max_discount_pct * 100:.1f} "
                    f"oranının üzerindedir."
                ),
                severity=severity,
                impact_tl=impact_tl,
                evidence={
                    "invoice_no": line.invoice_no,
                    "date": line.date.isoformat(),
                    "customer": line.customer,
                    "product_code": line.product_code,
                    "product_name": line.product_name,
                    "quantity": line.quantity,
                    "list_unit_price": line.unit_price,
                    "discount_pct": round(line.discount_pct, 4),
                    "max_allowed_discount_pct": round(max_discount_pct, 4),
                    "excess_discount_pct": round(excess_pct, 4),
                    "line_total": round(line.line_total, 2),
                },
                rule_name="DISCOUNT_ABOVE_POLICY",
                thresholds={"max_allowed_discount_pct": max_discount_pct},
                source_traces=[line.source_trace],
            ))

    return findings


def rule_thin_customer(
    sales_lines: List[SalesLine],
    cost_engine: CostEngine,
    matches: Dict[str, ProductMatch],
    thin_customer_threshold_pct: float = 0.12,
    target_margin_pct: float = 0.20
) -> List[Finding]:
    """Flag customers whose overall aggregate gross margin is below threshold."""
    findings: List[Finding] = []

    # Group lines by customer
    cust_data: Dict[str, Dict[str, Any]] = {}
    for line in sales_lines:
        match = matches.get(line.product_code)
        cost_info = cost_engine.get_cost_for_product(
            sales_code=line.product_code,
            match=match,
            as_of_date=line.date,
            fallback_unit_price=line.unit_price
        )
        line_cost = cost_info.true_cost * line.quantity

        data = cust_data.setdefault(line.customer, {
            "total_revenue": 0.0,
            "total_cost": 0.0,
            "total_lines": 0,
            "traces": [],
            "invoices": set()
        })
        data["total_revenue"] += line.line_total
        data["total_cost"] += line_cost
        data["total_lines"] += 1
        data["invoices"].add(line.invoice_no)
        if len(data["traces"]) < 3:
            data["traces"].append(line.source_trace)

    for cust_name, data in cust_data.items():
        rev = data["total_revenue"]
        cost = data["total_cost"]

        if rev > 1000.0:  # Only evaluate customers with meaningful turnover
            overall_margin = (rev - cost) / rev
            if overall_margin < thin_customer_threshold_pct:
                # Impact: difference to achieve target margin
                target_rev = cost / (1.0 - target_margin_pct) if target_margin_pct < 1.0 else cost * 1.2
                impact_tl = round(max(0.0, target_rev - rev), 2)

                severity = Severity.CRITICAL if overall_margin <= 0.02 else Severity.HIGH

                findings.append(Finding(
                    id=f"THIN-{cust_name}",
                    type=FindingType.THIN_CUSTOMER,
                    entity_type="customer",
                    entity_id=cust_name,
                    entity_name=cust_name,
                    title=f"Düşük Karlı Müşteri (Thin Customer): {cust_name} (%{overall_margin * 100:.1f})",
                    description=(
                        f"{cust_name} müşterisinin toplam {rev:,.2f} TL cirosu üzerinden sağlanan brüt kar marjı "
                        f"(%{overall_margin * 100:.1f}), firma eşiği olan %{thin_customer_threshold_pct * 100:.1f} "
                        f"seviyesinin altındadır."
                    ),
                    severity=severity,
                    impact_tl=impact_tl,
                    evidence={
                        "customer": cust_name,
                        "total_revenue": round(rev, 2),
                        "total_cost": round(cost, 2),
                        "actual_margin_pct": round(overall_margin, 4),
                        "threshold_margin_pct": round(thin_customer_threshold_pct, 4),
                        "target_margin_pct": round(target_margin_pct, 4),
                        "invoice_count": len(data["invoices"]),
                        "line_count": data["total_lines"],
                    },
                    rule_name="THIN_CUSTOMER",
                    thresholds={"thin_customer_threshold_pct": thin_customer_threshold_pct},
                    source_traces=data["traces"],
                ))

    return findings


def execute_all_rules(
    sales_lines: List[SalesLine],
    cost_engine: CostEngine,
    matches: Dict[str, ProductMatch],
    targets: List[TargetMargin],
    config_thresholds: Dict[str, Any]
) -> List[Finding]:
    """Execute all 5 deterministic margin rules and return unranked findings."""
    all_findings: List[Finding] = []

    default_target = config_thresholds.get("default_target_margin_pct", 0.20)
    max_discount = config_thresholds.get("max_allowed_discount_pct", 0.15)
    stale_cost_inc = config_thresholds.get("stale_price_cost_increase_pct", 0.10)
    thin_cust_thresh = config_thresholds.get("thin_customer_margin_pct", 0.12)

    # 1. Negative margin
    all_findings.extend(rule_negative_margin(sales_lines, cost_engine, matches))

    # 2. Below target margin
    all_findings.extend(rule_below_target_margin(
        sales_lines, cost_engine, matches, targets, default_target=default_target
    ))

    # 3. Stale price
    all_findings.extend(rule_stale_price(
        sales_lines, cost_engine, matches, targets,
        cost_increase_threshold_pct=stale_cost_inc,
        default_target=default_target
    ))

    # 4. Discount above policy
    all_findings.extend(rule_discount_above_policy(sales_lines, max_discount_pct=max_discount))

    # 5. Thin customer
    all_findings.extend(rule_thin_customer(
        sales_lines, cost_engine, matches,
        thin_customer_threshold_pct=thin_cust_thresh,
        target_margin_pct=default_target
    ))

    return all_findings
