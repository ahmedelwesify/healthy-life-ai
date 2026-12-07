"""Open Food Facts client.

Open Food Facts is free, needs no API key, and is the only packaged-food database with
real Egyptian entries. It is also volunteer-maintained: coverage is patchy, macros are
sometimes missing, and the API occasionally rate-limits or times out. Everything here
treats the upstream as unreliable on purpose.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

FIELDS = ",".join(
    [
        "code",
        "product_name",
        "product_name_ar",
        "product_name_en",
        "brands",
        "quantity",
        "serving_size",
        "serving_quantity",
        "nutriments",
        "nutriscore_grade",
        "nova_group",
        "categories_tags",
        "image_front_small_url",
        "countries_tags",
        "states_tags",
    ]
)


class UpstreamError(RuntimeError):
    """Open Food Facts could not be reached or answered with something unusable."""


@dataclass(frozen=True)
class Product:
    barcode: str
    name: str
    name_ar: str | None
    brands: str | None
    quantity: str | None
    serving_size: str | None
    serving_quantity_g: float | None
    kcal_100g: float | None
    protein_100g: float | None
    carbs_100g: float | None
    fat_100g: float | None
    fiber_100g: float | None
    sugar_100g: float | None
    sodium_mg_100g: float | None
    nutriscore: str | None
    nova_group: int | None
    categories: list[str]
    image_url: str | None
    source_url: str


def _number(value) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def _sodium_mg(nutriments: dict) -> float | None:
    """Open Food Facts stores sodium in grams, sometimes only as salt."""

    sodium_g = _number(nutriments.get("sodium_100g"))
    if sodium_g is not None:
        return round(sodium_g * 1000.0, 1)
    salt_g = _number(nutriments.get("salt_100g"))
    if salt_g is not None:
        # salt (g) * 1000 / 2.5 = sodium (mg)
        return round(salt_g * 1000.0 / 2.5, 1)
    return None


def _energy_kcal(nutriments: dict) -> float | None:
    kcal = _number(nutriments.get("energy-kcal_100g"))
    if kcal is not None:
        return kcal
    kj = _number(nutriments.get("energy_100g"))
    if kj is not None:
        return round(kj / 4.184, 1)
    return None


def fetch_product(barcode: str, *, base_url: str, timeout: float = 6.0) -> Product | None:
    """Return the product, or None when the barcode is simply not in the database."""

    url = f"{base_url.rstrip('/')}/api/v2/product/{barcode}.json"
    try:
        response = httpx.get(
            url,
            params={"fields": FIELDS},
            timeout=timeout,
            headers={"User-Agent": "HealthyLifeAI/0.1 (graduation project)"},
        )
    except httpx.HTTPError as error:
        raise UpstreamError(f"Open Food Facts did not answer: {error}") from error

    if response.status_code == 404:
        return None
    if response.status_code == 429:
        raise UpstreamError("Open Food Facts is rate-limiting requests; try again shortly.")
    if response.status_code >= 500:
        raise UpstreamError(f"Open Food Facts returned {response.status_code}.")
    if response.status_code != 200:
        raise UpstreamError(f"Open Food Facts returned an unexpected status {response.status_code}.")

    try:
        body = response.json()
    except ValueError as error:
        raise UpstreamError("Open Food Facts returned a body that is not JSON.") from error

    if body.get("status") != 1 or not body.get("product"):
        return None

    product = body["product"]
    nutriments = product.get("nutriments") or {}
    serving_quantity = _number(product.get("serving_quantity"))
    name = (
        product.get("product_name")
        or product.get("product_name_en")
        or product.get("product_name_ar")
        or ""
    ).strip()
    return Product(
        barcode=str(product.get("code") or barcode),
        name=name or f"Product {barcode}",
        name_ar=(product.get("product_name_ar") or None),
        brands=(product.get("brands") or None),
        quantity=(product.get("quantity") or None),
        serving_size=(product.get("serving_size") or None),
        serving_quantity_g=serving_quantity,
        kcal_100g=_energy_kcal(nutriments),
        protein_100g=_number(nutriments.get("proteins_100g")),
        carbs_100g=_number(nutriments.get("carbohydrates_100g")),
        fat_100g=_number(nutriments.get("fat_100g")),
        fiber_100g=_number(nutriments.get("fiber_100g")),
        sugar_100g=_number(nutriments.get("sugars_100g")),
        sodium_mg_100g=_sodium_mg(nutriments),
        nutriscore=(product.get("nutriscore_grade") or None),
        nova_group=(int(product["nova_group"]) if str(product.get("nova_group") or "").isdigit() else None),
        categories=[tag.split(":", 1)[-1] for tag in (product.get("categories_tags") or [])][:6],
        image_url=(product.get("image_front_small_url") or None),
        source_url=f"https://world.openfoodfacts.org/product/{barcode}",
    )
