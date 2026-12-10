"""Product matching across sales and purchase/supplier files with multi-tier cascades."""

from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from rapidfuzz import fuzz

from margin_guard.clean import normalize_code, normalize_text
from margin_guard.schema import ConfidenceLevel, ProductMatch


class ProductMatchMemory:
    """Persistent storage for confirmed and rejected product code matches."""

    def __init__(self, memory_dir: str = "memory", memory_file: str = "matches_memory.json"):
        self.memory_dir = Path(memory_dir)
        self.memory_file = self.memory_dir / memory_file
        self.confirmed_matches: Dict[str, Dict[str, str]] = {}
        self.rejected_matches: Dict[str, List[str]] = {}
        self.load()

    def load(self) -> None:
        if self.memory_file.exists():
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.confirmed_matches = data.get("confirmed", {})
                    self.rejected_matches = data.get("rejected", {})
            except Exception:
                pass

    def save(self) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        with open(self.memory_file, "w", encoding="utf-8") as f:
            json.dump({
                "confirmed": self.confirmed_matches,
                "rejected": self.rejected_matches
            }, f, ensure_ascii=False, indent=2)

    def get_confirmed_match(self, sales_code: str) -> Optional[Dict[str, str]]:
        return self.confirmed_matches.get(sales_code)

    def confirm_match(self, sales_code: str, matched_code: str, matched_name: str) -> None:
        self.confirmed_matches[sales_code] = {
            "matched_code": matched_code,
            "matched_name": matched_name
        }
        self.save()

    def reject_match(self, sales_code: str, rejected_code: str) -> None:
        self.rejected_matches.setdefault(sales_code, []).append(rejected_code)
        self.save()


class MatchResult:
    """Container for high confidence matches and items needing human review."""
    def __init__(
        self,
        auto_matches: Dict[str, ProductMatch],      # sales_code -> ProductMatch (HIGH only)
        needs_review: List[ProductMatch],           # MEDIUM and LOW matches
        unmatched: List[Tuple[str, str]]            # sales_code, sales_name with no viable candidate
    ):
        self.auto_matches = auto_matches
        self.needs_review = needs_review
        self.unmatched = unmatched


def match_products(
    sales_products: List[Tuple[str, str]],        # List of (code, name)
    cost_products: List[Tuple[str, str]],         # List of (code, name)
    memory: Optional[ProductMatchMemory] = None,
    high_threshold: float = 88.0,
    medium_threshold: float = 70.0
) -> MatchResult:
    """
    Match sales products to cost products in strict priority:
      0. Memory of previously confirmed matches
      1. Exact product code
      2. Normalized product code (strip spaces, dashes, leading zeros, lowercase)
      3. Fuzzy name match (RapidFuzz)
    """
    if memory is None:
        memory = ProductMatchMemory()

    # Pre-index cost products
    cost_by_code: Dict[str, str] = {code: name for code, name in cost_products if code}
    cost_by_norm_code: Dict[str, Tuple[str, str]] = {}
    for code, name in cost_products:
        norm_c = normalize_code(code)
        if norm_c and norm_c not in cost_by_norm_code:
            cost_by_norm_code[norm_c] = (code, name)

    auto_matches: Dict[str, ProductMatch] = {}
    needs_review: List[ProductMatch] = []
    unmatched: List[Tuple[str, str]] = []

    # Cache normalized cost names for rapid fuzzy matching
    cost_name_index = [
        (code, name, normalize_text(name))
        for code, name in cost_products
        if name
    ]

    for sales_code, sales_name in sales_products:
        # Step 0: Check memory
        mem_entry = memory.get_confirmed_match(sales_code)
        if mem_entry:
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=mem_entry["matched_code"],
                matched_name=mem_entry.get("matched_name", ""),
                score=100.0,
                confidence=ConfidenceLevel.HIGH,
                method="confirmed_memory",
                confirmed=True
            )
            auto_matches[sales_code] = match
            continue

        # Step 1: Exact code match
        if sales_code and sales_code in cost_by_code:
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=sales_code,
                matched_name=cost_by_code[sales_code],
                score=100.0,
                confidence=ConfidenceLevel.HIGH,
                method="exact_code",
                confirmed=False
            )
            auto_matches[sales_code] = match
            continue

        # Step 2: Normalized code match
        norm_s_code = normalize_code(sales_code)
        if norm_s_code and norm_s_code in cost_by_norm_code:
            matched_code, matched_name = cost_by_norm_code[norm_s_code]
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=matched_code,
                matched_name=matched_name,
                score=95.0,
                confidence=ConfidenceLevel.HIGH,
                method="normalized_code",
                confirmed=False
            )
            auto_matches[sales_code] = match
            continue

        # Step 3: Fuzzy name match
        norm_s_name = normalize_text(sales_name)
        if not norm_s_name and not norm_s_code:
            unmatched.append((sales_code, sales_name))
            continue

        best_candidate: Optional[Tuple[str, str]] = None
        best_score = 0.0

        for c_code, c_name, norm_c_name in cost_name_index:
            # Token sort ratio handles rearranged words (e.g. "Matkap Bosch 500W" vs "Bosch 500W Matkap")
            score_sort = fuzz.token_sort_ratio(norm_s_name, norm_c_name)
            # Token set ratio handles partial substrings
            score_set = fuzz.token_set_ratio(norm_s_name, norm_c_name)
            score = max(score_sort, score_set * 0.95)

            if score > best_score:
                best_score = score
                best_candidate = (c_code, c_name)

        if best_candidate and best_score >= high_threshold:
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=best_candidate[0],
                matched_name=best_candidate[1],
                score=round(best_score, 1),
                confidence=ConfidenceLevel.HIGH,
                method="fuzzy_name",
                confirmed=False
            )
            auto_matches[sales_code] = match
        elif best_candidate and best_score >= medium_threshold:
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=best_candidate[0],
                matched_name=best_candidate[1],
                score=round(best_score, 1),
                confidence=ConfidenceLevel.MEDIUM,
                method="fuzzy_name",
                confirmed=False
            )
            needs_review.append(match)
        elif best_candidate and best_score >= 45.0:
            match = ProductMatch(
                sales_code=sales_code,
                sales_name=sales_name,
                matched_code=best_candidate[0],
                matched_name=best_candidate[1],
                score=round(best_score, 1),
                confidence=ConfidenceLevel.LOW,
                method="fuzzy_name",
                confirmed=False
            )
            needs_review.append(match)
        else:
            unmatched.append((sales_code, sales_name))

    return MatchResult(
        auto_matches=auto_matches,
        needs_review=needs_review,
        unmatched=unmatched
    )
