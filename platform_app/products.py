"""CSV product imports backed by a local-file PIM stand-in."""

import csv
from dataclasses import asdict, dataclass
import math
from pathlib import Path
from typing import Mapping

from platform_app.storage import DataError, load_json, save_json


FIELDS = ("sku", "name", "voltage_v", "power_w", "lifecycle")
LIFECYCLES = {"new", "active", "end_of_life"}


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    voltage_v: float
    power_w: float
    lifecycle: str


@dataclass(frozen=True)
class RowError:
    row: int
    reasons: list[str]


class ImportValidationError(DataError):
    def __init__(self, errors: list[RowError]) -> None:
        super().__init__("Product import rejected; catalog unchanged")
        self.errors = errors


def _validate_product(values: Mapping[str, object]) -> tuple[Product | None, list[str]]:
    reasons = []
    text = {}
    for field in ("sku", "name", "lifecycle"):
        value = values.get(field)
        text[field] = value.strip() if isinstance(value, str) else ""
    for field in ("sku", "name"):
        if not text[field]:
            reasons.append(f"{field} must be nonempty")
    numbers = {}
    for field in ("voltage_v", "power_w"):
        value = values.get(field)
        try:
            number = float(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else math.nan
        except (ValueError, OverflowError):
            number = math.nan
        if not math.isfinite(number) or number <= 0:
            reasons.append(f"{field} must be a finite positive number")
        numbers[field] = number
    if text["lifecycle"] not in LIFECYCLES:
        reasons.append("lifecycle must be new, active or end_of_life")
    if reasons:
        return None, reasons
    return Product(
        text["sku"], text["name"], numbers["voltage_v"], numbers["power_w"], text["lifecycle"],
    ), []


def import_products(source: Path, catalog: Path) -> list[Product]:
    products = []
    errors: dict[int, list[str]] = {}
    sku_rows: dict[str, list[int]] = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, None)
        except csv.Error as error:
            raise ImportValidationError([RowError(1, [f"Invalid CSV: {error}"])]) from error
        if header is None or len(header) != len(FIELDS) or set(header) != set(FIELDS):
            raise ImportValidationError([RowError(1, [
                "Headers must be exactly sku, name, voltage_v, power_w, lifecycle (in any order)",
            ])])
        while True:
            row_number = reader.line_num + 1
            try:
                row = next(reader)
            except StopIteration:
                break
            except csv.Error as error:
                errors.setdefault(row_number, []).append(f"Invalid CSV: {error}")
                break
            values = dict(zip(header, row))
            product, reasons = _validate_product(values)
            if len(row) != len(FIELDS):
                reasons.insert(0, f"Expected {len(FIELDS)} columns, got {len(row)}")
            sku = values.get("sku", "").strip()
            if sku:
                sku_rows.setdefault(sku, []).append(row_number)
            if reasons:
                errors[row_number] = reasons
            elif product is not None:
                products.append(product)
    for sku, rows in sku_rows.items():
        if len(rows) > 1:
            reason = f"Duplicate SKU {sku!r} in rows {', '.join(map(str, rows))}"
            for row_number in rows:
                errors.setdefault(row_number, []).append(reason)
    if errors:
        raise ImportValidationError([RowError(row, reasons) for row, reasons in sorted(errors.items())])
    save_json(catalog, [asdict(product) for product in products])
    return products


def list_products(catalog: Path) -> list[Product]:
    if not catalog.exists():
        return []
    value = load_json(catalog)
    if not isinstance(value, list):
        raise DataError(f"Catalog {catalog} must contain a JSON list")
    products = []
    skus = set()
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise DataError(f"Catalog item {index} must be an object")
        product, reasons = _validate_product(item)
        if product is None:
            raise DataError(f"Invalid catalog item {index}: {'; '.join(reasons)}")
        if product.sku in skus:
            raise DataError(f"Duplicate SKU {product.sku!r} in catalog")
        skus.add(product.sku)
        products.append(product)
    return products
