"""Realistic fake messy data generator for Turkish ERP exports with injected margin leaks."""

from __future__ import annotations
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill


def generate_sample_dataset(output_dir: str = "sample_data") -> Dict[str, Any]:
    """Generate sales_invoices.xlsx, purchases_and_costs.xlsx, target_margins.xlsx, and ground_truth.json."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    random.seed(42)

    categories = [
        "Elektrik & Elektronik",
        "Hırdavat & El Aletleri",
        "Yapı Malzemeleri",
        "Boya & Kimyasallar"
    ]

    cat_target_margins = {
        "Elektrik & Elektronik": 0.25,
        "Hırdavat & El Aletleri": 0.22,
        "Yapı Malzemeleri": 0.18,
        "Boya & Kimyasallar": 0.20
    }

    # Generate 40 realistic Turkish customer names
    customers = [
        f"Marmara Teknik Hırdavat Ltd. Şti.",
        f"Anadolu Toptan Yapı Malzemeleri A.Ş.",
        f"Ege Boya ve Kimya Pazarlama",
        f"Başkent Elektrik Market",
        f"Akdeniz İnşaat Taahhüt Tic.",
        f"Karadeniz Hırdavat Sanayi",
        f"Bursa Endüstriyel Malzemeler",
        f"Güneş Yapı Marketleri A.Ş.",
        f"Yıldız Elektrik Malzemeleri",
        f"Çözüm Hırdavat Toptan",
    ] + [f"Müşteri Firma {i:02d} Ltd. Şti." for i in range(11, 41)]

    # 3 Special Customers for Excessive Discount
    excessive_discount_customers = [
        "Marmara Teknik Hırdavat Ltd. Şti.",
        "Müşteri Firma 15 Ltd. Şti.",
        "Müşteri Firma 28 Ltd. Şti."
    ]

    # Suppliers
    suppliers = [
        "Bosch Elektrikli El Aletleri A.Ş.",
        "Filli Boya Sanayi ve Tic. A.Ş.",
        "Schneider Electric Turkey",
        "Knauf Yapı Çözümleri A.Ş.",
        "Kale Kilit ve Güvenlik Sistemleri",
        "Dyo Boya Fabrikaları A.Ş."
    ]

    # Generate 300 base products
    products = []
    for i in range(1, 301):
        cat = categories[(i - 1) % len(categories)]
        code = f"STK-{i:04d}"
        base_name = f"Ürün {i:03d} {cat.split()[0]}"
        base_cost = round(random.uniform(50.0, 1500.0), 2)
        target_m = cat_target_margins[cat]
        normal_price = round(base_cost / (1.0 - target_m), 2)

        products.append({
            "code": code,
            "name": base_name,
            "category": cat,
            "base_cost": base_cost,
            "normal_price": normal_price,
            "supplier": suppliers[(i - 1) % len(suppliers)]
        })

    # Injected Leaks definition:
    # 1. 15 Below Target / Negative Margin Products
    below_target_products = [products[i]["code"] for i in range(0, 15)]

    # 2. 10 Stale Price Products
    stale_price_products = [products[i]["code"] for i in range(15, 25)]

    ground_truth = {
        "below_target_products": below_target_products,
        "stale_price_products": stale_price_products,
        "excessive_discount_customers": excessive_discount_customers,
        "total_products": len(products),
        "total_customers": len(customers),
    }

    # Save Ground Truth
    with open(out_path / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(ground_truth, f, ensure_ascii=False, indent=2)

    # -------------------------------------------------------------
    # 1. Target Margins Excel
    # -------------------------------------------------------------
    wb_targets = openpyxl.Workbook()
    ws_tgt = wb_targets.active
    ws_tgt.title = "Hedef Marjlar"
    # ERP header banner
    ws_tgt.append(["ŞİRKET MERKEZİ - KATEGORİ HEDEF MARJ TABLOSU"])
    ws_tgt.append(["Tarih: 01.01.2024"])
    ws_tgt.append([])
    ws_tgt.append(["Kategori Adı", "Hedef Kar Marjı %"])
    for cat, m in cat_target_margins.items():
        ws_tgt.append([cat, f"%{m * 100:.0f}"])
    wb_targets.save(out_path / "target_margins.xlsx")

    # -------------------------------------------------------------
    # 2. Purchases & Supplier Costs Excel (Two sheets)
    # -------------------------------------------------------------
    wb_purchases = openpyxl.Workbook()
    # Sheet 1: Supplier Price List
    ws_pl = wb_purchases.active
    ws_pl.title = "Fiyat Listesi"
    ws_pl.append(["TEDARİKÇİ GÜNCEL FİYAT LİSTESİ - 2024"])
    ws_pl.append(["Yürürlük Tarihi: 01.01.2024"])
    ws_pl.append([])
    ws_pl.append(["Tedarikçi", "Malzeme Kodu", "Malzeme Adı", "Liste Alış Fiyatı"])

    for p in products:
        # Format Turkish number: e.g. "1.250,50"
        cost_str = f"{p['base_cost']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ws_pl.append([p["supplier"], p["code"], p["name"], cost_str])

    # Sheet 2: Purchase Invoices (with date history to demonstrate cost increases for stale prices)
    ws_pi = wb_purchases.create_sheet(title="Alış Faturaları")
    ws_pi.append(["NETSİS ERP - ALIŞ FATURA SATIRLARI DÖKÜMÜ"])
    ws_pi.append(["Tarih Aralığı: 01.01.2024 - 31.12.2024"])
    ws_pi.append([])
    ws_pi.append(["İşlem Tarihi", "Fatura No", "Tedarikçi Firma", "Stok Kodu", "Malzeme Açıklaması", "Miktar", "Birim Alış Fiyatı"])

    p_inv_count = 1000
    for p in products:
        p_code = p["code"]
        cost = p["base_cost"]

        # Date 1: early in year
        d1 = date(2024, 1, 15)
        d1_str = d1.strftime("%d.%m.%Y")
        c1_str = f"{cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        p_inv_count += 1
        ws_pi.append([d1_str, f"ALIS-{p_inv_count}", p["supplier"], p_code, p["name"], 50, c1_str])

        # If this is one of the stale price products, inject a big supplier cost rise in mid-year
        if p_code in stale_price_products:
            d2 = date(2024, 6, 1)
            d2_str = d2.strftime("%d.%m.%Y")
            new_cost = cost * 1.35  # 35% cost jump
            c2_str = f"{new_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            p_inv_count += 1
            ws_pi.append([d2_str, f"ALIS-{p_inv_count}", p["supplier"], p_code, p["name"], 60, c2_str])
        else:
            # Normal slight inflation
            d2 = date(2024, 7, 10)
            d2_str = d2.strftime("%d.%m.%Y")
            c2_str = f"{(cost * 1.03):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            p_inv_count += 1
            ws_pi.append([d2_str, f"ALIS-{p_inv_count}", p["supplier"], p_code, p["name"], 40, c2_str])

    wb_purchases.save(out_path / "purchases_and_costs.xlsx")

    # -------------------------------------------------------------
    # 3. Sales Invoices Excel (Messy Turkish ERP export)
    # -------------------------------------------------------------
    wb_sales = openpyxl.Workbook()
    ws_sales = wb_sales.active
    ws_sales.title = "Satış Faturaları"

    # Logo/Netsis banner header
    ws_sales.append(["LOGO YAZILIM TİGİT A.Ş. - AYRINTILI SATIŞ FATURA LİSTESİ"])
    ws_sales.append(["Rapor Tarihi: 12.10.2024 | Filtreler: 01.01.2024 - 31.12.2024"])
    ws_sales.append(["Tüm Şubeler - TL Bazında Net Satışlar"])
    ws_sales.append([])  # Blank row 4
    # Header at Row 5
    headers = [
        "Fatura No", "Fatura Tarihi", "Cari Ünvan", "Stok Kodu", "Ürün Açıklaması",
        "Kategori", "Miktar", "Birim Fiyat", "İskonto %", "Satır Tutarı"
    ]
    ws_sales.append(headers)

    start_date = date(2024, 1, 1)
    sales_lines_generated = 0
    invoice_num = 50000

    for day_offset in range(0, 360, 4):  # sample across 12 months
        current_date = start_date + timedelta(days=day_offset)

        # Mix date formatting
        if day_offset % 3 == 0:
            date_cell = current_date.strftime("%d.%m.%Y")  # 15.03.2024
        elif day_offset % 3 == 1:
            date_cell = current_date.strftime("%Y-%m-%d")  # 2024-03-15
        else:
            # Excel serial number
            date_cell = (datetime(current_date.year, current_date.month, current_date.day) - datetime(1899, 12, 30)).days

        # Each day, pick 8-12 transactions
        num_trans = random.randint(8, 14)
        for _ in range(num_trans):
            sales_lines_generated += 1
            invoice_num += 1
            inv_str = f"FAT-2024-{invoice_num}"
            cust = random.choice(customers)
            p = random.choice(products)
            p_code = p["code"]
            p_name = p["name"]
            cat = p["category"]
            qty = random.randint(1, 20)
            base_cost = p["base_cost"]
            unit_price = p["normal_price"]

            # Intentional code variations between sales & purchase files
            p_idx = int(p_code.split("-")[1])
            if 200 <= p_idx < 240:
                # Code variation: spaces or lowercase
                sales_code = p_code.replace("-", " ")
            elif 240 <= p_idx < 280:
                # Fuzzy name variation
                sales_code = p_code + "-A"
                sales_name = f"{cat.split()[0]} {p_name}"
            else:
                sales_code = p_code
                sales_name = p_name

            # Check if this customer gets excessive discounts
            if cust in excessive_discount_customers:
                discount_pct = random.uniform(0.24, 0.35)  # 24% - 35% discount (well above 15%)
            else:
                discount_pct = random.choice([0.0, 0.05, 0.08, 0.10, 0.12])

            # Injected Leak 1: Below Target / Negative Margin
            if p_code in below_target_products:
                # Force price below cost or very low margin
                if p_idx % 2 == 0:
                    unit_price = base_cost * 0.90  # Selling at 10% below cost (Negative Margin)
                else:
                    unit_price = base_cost * 1.05  # Selling at 5% margin (Below target 18-25%)
                discount_pct = 0.0

            # Injected Leak 2: Stale Price (Supplier cost rose on 2024-06-01, but sales price never updated)
            elif p_code in stale_price_products:
                # Keep unit_price at the original pre-cost-increase level throughout the whole year!
                unit_price = p["normal_price"]

            net_price = unit_price * (1.0 - discount_pct)
            line_total = qty * net_price

            # Format Turkish numbers
            price_str = f"{unit_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            total_str = f"{line_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            disc_str = f"%{discount_pct * 100:.1f}"

            ws_sales.append([
                inv_str, date_cell, cust, sales_code, sales_name,
                cat, qty, price_str, disc_str, total_str
            ])

            # Injected Messy ERP Subtotal row every ~45 lines
            if sales_lines_generated % 45 == 0:
                ws_sales.append([
                    "", "", "", "", "Ara Toplam",
                    "", 150, "", "", "185.450,00"
                ])

    # Ensure EVERY injected stale price product has sales before AND after the cost increase date (2024-06-01)
    stale_prod_objs = [p for p in products if p["code"] in stale_price_products]
    # Before June 1
    for p in stale_prod_objs:
        invoice_num += 1
        qty = random.randint(5, 15)
        u_price = p["normal_price"]
        l_total = qty * u_price
        p_str = f"{u_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        t_str = f"{l_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ws_sales.append([
            f"FAT-2024-{invoice_num}", "15.03.2024", random.choice(customers),
            p["code"], p["name"], p["category"], qty, p_str, "%0.0", t_str
        ])
    # After June 1 (stale price persists!)
    for p in stale_prod_objs:
        invoice_num += 1
        qty = random.randint(8, 20)
        u_price = p["normal_price"]  # Price did not increase despite 35% cost increase!
        l_total = qty * u_price
        p_str = f"{u_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        t_str = f"{l_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        ws_sales.append([
            f"FAT-2024-{invoice_num}", "15.08.2024", random.choice(customers),
            p["code"], p["name"], p["category"], qty, p_str, "%0.0", t_str
        ])

    # End of report grand total line
    ws_sales.append([
        "", "", "", "", "Genel Toplam",
        "", 15000, "", "", "12.450.850,00"
    ])

    wb_sales.save(out_path / "sales_invoices.xlsx")

    return ground_truth


if __name__ == "__main__":
    gt = generate_sample_dataset()
    print(f"Generated sample datasets successfully. Injected leaks: {len(gt['below_target_products'])} below target, {len(gt['stale_price_products'])} stale price, {len(gt['excessive_discount_customers'])} excessive discount customers.")
