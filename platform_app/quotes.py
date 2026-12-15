"""Synthetic quote intake and routing backed by a local fake CRM."""

from dataclasses import asdict, dataclass
from pathlib import Path
import re
from typing import Mapping
import uuid

from platform_app.products import list_products
from platform_app.storage import DataError, load_json, require_text, save_json


COUNTRY_CODES = set("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ
BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ
CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ
DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR
GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY
HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP
KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY
MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ
NA NC NE NF NG NI NL NO NP NR NU NZ OM
PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW
SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ
TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ
VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())
EMAIL_PATTERN = re.compile(
    r"[A-Z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+test",
    re.IGNORECASE | re.ASCII,
)


@dataclass(frozen=True)
class QuotePayload:
    company: str
    email: str
    country: str
    sku: str
    quantity: int
    consent: bool


@dataclass(frozen=True)
class QuoteRequest:
    id: str
    team: str
    payload: QuotePayload
    idempotency_key: str | None


class IdempotencyConflict(DataError):
    """A previously used key identifies a different request payload."""


def _payload(values: Mapping[str, object]) -> QuotePayload:
    company = require_text(values.get("company"), "company")
    email = require_text(values.get("email"), "email").lower()
    if (not EMAIL_PATTERN.fullmatch(email) or len(email) > 254
            or len(email.partition("@")[0]) > 64):
        raise DataError("email must be a valid synthetic .test address")
    country = require_text(values.get("country"), "country").upper()
    if country not in COUNTRY_CODES:
        raise DataError("country must be an assigned two-letter ISO 3166-1 code")
    sku = require_text(values.get("sku"), "sku")
    quantity = values.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise DataError("quantity must be a positive integer")
    if values.get("consent") is not True:
        raise DataError("Explicit consent is required")
    return QuotePayload(company, email, country, sku, quantity, True)


def _key(value: object) -> str | None:
    return None if value is None else require_text(value, "idempotency key")


def _team(country: str) -> str:
    if country in {"DE", "AT", "CH"}:
        return "DACH"
    if country in {"US", "CA"}:
        return "North America"
    return "Global"


def list_requests(crm: Path) -> list[QuoteRequest]:
    if not crm.exists():
        return []
    value = load_json(crm)
    if not isinstance(value, list):
        raise DataError(f"Fake CRM {crm} must contain a JSON list")
    requests = []
    ids = set()
    keys = set()
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict) or not isinstance(item.get("payload"), dict):
            raise DataError(f"Invalid fake CRM request {index}: expected an object with a payload")
        payload = _payload(item["payload"])
        identifier = require_text(item.get("id"), "Stored request ID")
        key = _key(item.get("idempotency_key"))
        team = _team(payload.country)
        if item.get("team") != team:
            raise DataError(f"Invalid routing team in fake CRM request {identifier}")
        if identifier in ids or (key is not None and key in keys):
            raise DataError("Duplicate request ID or idempotency key in fake CRM")
        ids.add(identifier)
        if key is not None:
            keys.add(key)
        requests.append(QuoteRequest(identifier, team, payload, key))
    return requests


def submit_request(
    catalog: Path, crm: Path, values: Mapping[str, object], idempotency_key: str | None = None,
) -> tuple[QuoteRequest, bool]:
    payload = _payload(values)
    key = _key(idempotency_key)
    requests = list_requests(crm)
    if key is not None:
        for request in requests:
            if request.idempotency_key == key:
                if request.payload != payload:
                    raise IdempotencyConflict("Idempotency conflict: key already used with a different payload")
                return request, False
    if payload.sku not in {product.sku for product in list_products(catalog)}:
        raise DataError(f"Unknown product SKU: {payload.sku}")
    request = QuoteRequest("QR-" + uuid.uuid4().hex, _team(payload.country), payload, key)
    requests.append(request)
    save_json(crm, [asdict(item) for item in requests])
    return request, True


def inspect_request(crm: Path, identifier: str) -> QuoteRequest:
    for request in list_requests(crm):
        if request.id == identifier:
            return request
    raise DataError(f"Unknown quote request ID: {identifier}")
