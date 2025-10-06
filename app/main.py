import base64
import io
import os
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles

from .finnhub_client import FinnhubClient
from .config import get_finnhub_api_key
from .csv_processor import parse_csv_bytes, build_csv_bytes


app = FastAPI(title="Portfolio Enricher", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Serve frontend static files at /static and index at /
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


@app.get("/")
def index() -> FileResponse:
    index_path = os.path.join(frontend_dir, "index.html")
    if not os.path.isfile(index_path):
        raise HTTPException(status_code=404, detail="Frontend not found")
    return FileResponse(index_path)


def get_finnhub_client() -> FinnhubClient:
    api_key = get_finnhub_api_key()
    return FinnhubClient(api_key=api_key)


@app.post("/api/enrich")
async def enrich_csv(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")

    content = await file.read()

    try:
        rows = parse_csv_bytes(content)
    except Exception as exc:  # Guardrail for malformed CSV
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")

    finnhub = get_finnhub_client()

    cleaned_rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for idx, row in enumerate(rows):
        original = dict(row)

        name: Optional[str] = row.get("name") or None
        symbol: Optional[str] = row.get("symbol") or None
        shares_str: Optional[str] = row.get("# of shares") or row.get("shares") or None

        # Parse shares
        try:
            if shares_str is None or str(shares_str).strip() == "":
                raise ValueError("Missing # of Shares")
            shares = float(str(shares_str).replace(",", "").strip())
        except Exception:
            # Provide a clearer reason per user requirement:
            # If only Symbol or only Name is present but shares are missing, mark as erroneous with explicit reason.
            if (symbol and not name) or (name and not symbol):
                reason = "Missing # of Shares; cannot enrich when only Name or Symbol is provided"
            elif not name and not symbol:
                reason = "Missing # of Shares and missing identifier (Name/Symbol)"
            else:
                reason = "Invalid or missing # of Shares"
            errors.append({
                "row_index": idx + 1,  # 1-based for UX
                "reason": reason,
                "original": original,
            })
            continue

        resolved_symbol: Optional[str] = None
        resolved_name: Optional[str] = None

        # Resolve by symbol if present
        if symbol:
            try:
                profile = await run_in_threadpool(finnhub.get_company_profile, symbol)
                if profile is None:
                    raise ValueError("Symbol not found")
                resolved_symbol = profile.get("ticker") or symbol.upper()
                resolved_name = profile.get("name") or name or ""
            except Exception:
                errors.append({
                    "row_index": idx + 1,
                    "reason": "Invalid ticker symbol",
                    "original": original,
                })
                continue
        else:
            # Try resolve by name
            if not name:
                errors.append({
                    "row_index": idx + 1,
                    "reason": "Missing both Symbol and Name",
                    "original": original,
                })
                continue
            try:
                match = await run_in_threadpool(finnhub.search_by_name, name)
                if match is None:
                    raise ValueError("No match for company name")
                resolved_symbol = match["symbol"]
                resolved_name = match.get("description") or name
            except Exception:
                errors.append({
                    "row_index": idx + 1,
                    "reason": "Company name not found",
                    "original": original,
                })
                continue

        # Fetch current quote
        try:
            quote = await run_in_threadpool(finnhub.get_quote, resolved_symbol)
            if quote is None or quote.get("c") in (None, 0):
                raise ValueError("Quote unavailable")
            price = float(quote["c"])
        except Exception:
            errors.append({
                "row_index": idx + 1,
                "reason": "Failed to fetch current price",
                "original": original,
            })
            continue

        market_value = round(price * shares, 2)

        cleaned_rows.append({
            "Name": resolved_name,
            "Symbol": resolved_symbol,
            "Price": round(price, 2),
            "# of Shares": shares,
            "Market Value": market_value,
        })

    # Build downloadable CSV
    csv_bytes = build_csv_bytes(cleaned_rows)
    csv_b64 = base64.b64encode(csv_bytes).decode("utf-8")

    return JSONResponse({
        "cleaned_rows": cleaned_rows,
        "errors": errors,
        "csv_base64": csv_b64,
        "filename": f"enriched_{os.path.splitext(file.filename)[0]}.csv",
    })


