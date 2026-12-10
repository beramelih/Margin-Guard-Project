"""Unit tests for clean.py: number parsing, date parsing, header detection, subtotal removal, Turkish normalization."""

import math
from datetime import date
import pandas as pd
import pytest

from margin_guard.clean import (
    classify_sheet,
    detect_date_format_in_series,
    detect_header_row,
    detect_number_pattern_in_series,
    is_subtotal_row,
    normalize_code,
    normalize_text,
    parse_date_value,
    parse_number_value,
    turkish_lower,
    turkish_upper,
)
from margin_guard.schema import SheetType


class TestTurkishNormalization:
    def test_turkish_casing(self):
        # Upper 'İ' -> lower 'i'
        assert turkish_lower("İSTANBUL") == "istanbul"
        # Upper 'I' (dotless) -> lower 'ı' (dotless)
        assert turkish_lower("IRMAK") == "ırmak"
        # Lower 'ı' -> upper 'I'
        assert turkish_upper("ılık") == "ILIK"
        # Lower 'i' -> upper 'İ'
        assert turkish_upper("inci") == "İNCİ"

    def test_normalize_text(self):
        text = "  İSKONTO    Oranı %15  "
        assert normalize_text(text) == "iskonto oranı %15"

    def test_normalize_code(self):
        # Strips spaces, dashes, dots, leading zeros, and lowercases
        assert normalize_code("  STK-00123-A ") == "stk123a"
        assert normalize_code("000456") == "456"
        assert normalize_code("000") == "000"
        assert normalize_code("PRD_99/01") == "prd991"


class TestNumberParsing:
    def test_turkish_number_parsing(self):
        assert parse_number_value("1.250,50", "turkish") == 1250.50
        assert parse_number_value("250,75", "turkish") == 250.75
        assert parse_number_value("-1.250,50", "turkish") == -1250.50
        assert parse_number_value("(1.250,50)", "turkish") == -1250.50
        assert parse_number_value("1.250,50 TL", "turkish") == 1250.50
        assert parse_number_value("%15", "turkish") == 15.0

    def test_english_number_parsing(self):
        assert parse_number_value("1,250.50", "english") == 1250.50
        assert parse_number_value("250.75", "english") == 250.75
        assert parse_number_value("-1,250.50", "english") == -1250.50
        assert parse_number_value("(1,250.50)", "english") == -1250.50

    def test_detect_number_pattern_majority(self):
        tr_series = pd.Series(["1.250,50", "340,20", "15.000,00", "50,00"])
        assert detect_number_pattern_in_series(tr_series) == "turkish"

        en_series = pd.Series(["1,250.50", "340.20", "15,000.00", "50.00"])
        assert detect_number_pattern_in_series(en_series) == "english"


class TestDateParsing:
    def test_parse_date_strings(self):
        assert parse_date_value("15.03.2024", day_first=True) == date(2024, 3, 15)
        assert parse_date_value("2024-03-15", day_first=True) == date(2024, 3, 15)
        assert parse_date_value("15/03/2024", day_first=True) == date(2024, 3, 15)

    def test_parse_excel_serial_number(self):
        # 45350 is 2024-02-28
        parsed = parse_date_value(45350)
        assert isinstance(parsed, date)
        assert parsed.year == 2024

    def test_detect_date_day_first(self):
        s = pd.Series(["25.04.2024", "18.05.2024", "02.06.2024"])
        day_first, desc = detect_date_format_in_series(s)
        assert day_first is True
        assert "day_first" in desc


class TestHeaderDetection:
    def test_detect_header_row_with_banner(self):
        raw_data = [
            ["ABC DAĞITIM A.Ş. SATIŞ LİSTESİ", None, None, None, None],
            ["Tarih: 2024-01-01", None, None, None, None],
            [None, None, None, None, None],
            ["Fatura No", "Tarih", "Müşteri Adı", "Stok Kodu", "Tutar"],  # Real header at index 3
            ["FAT-001", "15.01.2024", "Müşteri 1", "STK-01", "1.500,00"],
            ["FAT-002", "16.01.2024", "Müşteri 2", "STK-02", "2.500,00"],
        ]
        df = pd.DataFrame(raw_data)
        detected_idx = detect_header_row(df)
        assert detected_idx == 3


class TestSubtotalRemoval:
    def test_is_subtotal_row(self):
        row_normal = pd.Series(["FAT-01", "15.01.2024", "Müşteri A", "STK-01", 100.0])
        row_subtotal = pd.Series(["", "", "", "Ara Toplam", 1500.0])
        row_grand = pd.Series(["Genel Toplam", "", "", "", 25000.0])

        assert not is_subtotal_row(row_normal)
        assert is_subtotal_row(row_subtotal)
        assert is_subtotal_row(row_grand)


class TestSheetClassification:
    def test_classify_sheet_types(self):
        sales_cols = ["Fatura No", "Tarih", "Müşteri", "Stok Kodu", "Birim Fiyat", "İskonto %"]
        purchase_cols = ["Tarih", "Tedarikçi", "Malzeme Kodu", "Birim Alış Fiyatı", "Miktar"]
        price_list_cols = ["Tedarikçi Firma", "Stok Kodu", "Ürün Adı", "Liste Fiyatı"]
        margin_cols = ["Kategori", "Hedef Marj %"]

        assert classify_sheet(sales_cols) == SheetType.SALES_LINES
        assert classify_sheet(purchase_cols) == SheetType.PURCHASE_LINES
        assert classify_sheet(price_list_cols) == SheetType.SUPPLIER_PRICE_LIST
        assert classify_sheet(margin_cols) == SheetType.TARGET_MARGINS
