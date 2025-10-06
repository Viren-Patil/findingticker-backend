import csv
import io
from typing import Any, Dict, List


EXPECTED_HEADERS = ["Name", "Symbol", "Price", "# of Shares", "Market Value"]


def _normalize_header(header: str) -> str:
    key = header.strip().lower()
    # unify common variants
    mapping = {
        "name": "name",
        "company": "name",
        "company name": "name",
        "symbol": "symbol",
        "ticker": "symbol",
        "price": "price",
        "last": "price",
        "shares": "# of shares",
        "# of shares": "# of shares",
        "quantity": "# of shares",
        "qty": "# of shares",
        "market value": "market value",
        "value": "market value",
    }
    return mapping.get(key, key)


def parse_csv_bytes(content: bytes) -> List[Dict[str, Any]]:
    text = content.decode("utf-8-sig", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))

    normalized_fieldnames = [_normalize_header(h) for h in (reader.fieldnames or [])]
    rows: List[Dict[str, Any]] = []
    for row in reader:
        normalized_row: Dict[str, Any] = {}
        for orig_key, value in row.items():
            normalized_key = _normalize_header(orig_key)
            normalized_row[normalized_key] = value.strip() if isinstance(value, str) else value
        rows.append(normalized_row)
    return rows


def build_csv_bytes(rows: List[Dict[str, Any]]) -> bytes:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=EXPECTED_HEADERS)
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "Name": row.get("Name", ""),
            "Symbol": row.get("Symbol", ""),
            "Price": row.get("Price", ""),
            "# of Shares": row.get("# of Shares", ""),
            "Market Value": row.get("Market Value", ""),
        })
    return output.getvalue().encode("utf-8")


