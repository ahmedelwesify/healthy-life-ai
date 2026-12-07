"""Barcode validation: EAN-8, UPC-A, EAN-13 and GTIN-14 all use the same checksum."""

from __future__ import annotations


def is_valid_barcode(raw: str) -> bool:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) not in {8, 12, 13, 14}:
        return False
    body, check = digits[:-1], int(digits[-1])
    total = 0
    for index, char in enumerate(reversed(body)):
        weight = 3 if index % 2 == 0 else 1
        total += int(char) * weight
    return (10 - total % 10) % 10 == check


def normalise(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isdigit())
