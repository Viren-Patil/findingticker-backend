from typing import Any, Dict, Optional
import time
import random
import re

import requests


class FinnhubClient:
    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.base_url = "https://finnhub.io/api/v1"
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json"})
        self._last_request_time = 0
        self._min_interval = 0.1  # Minimum 100ms between requests

    def _rate_limit_delay(self) -> None:
        """Ensure minimum interval between requests to respect rate limits"""
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_time = time.time()

    def _get(self, path: str, params: Dict[str, Any], max_retries: int = 3) -> Optional[Dict[str, Any]]:
        url = f"{self.base_url}{path}"
        params = {**params, "token": self.api_key}
        
        for attempt in range(max_retries + 1):
            self._rate_limit_delay()
            
            try:
                resp = self._session.get(url, params=params, timeout=10)
                
                if resp.status_code == 200:
                    return resp.json()
                elif resp.status_code == 429:  # Rate limited
                    if attempt < max_retries:
                        # Exponential backoff with jitter
                        delay = (2 ** attempt) + random.uniform(0, 1)
                        time.sleep(delay)
                        continue
                    return None
                else:
                    return None
                    
            except requests.exceptions.RequestException:
                if attempt < max_retries:
                    delay = (2 ** attempt) + random.uniform(0, 1)
                    time.sleep(delay)
                    continue
                return None
        
        return None

    def get_company_profile(self, symbol: str) -> Optional[Dict[str, Any]]:
        symbol = symbol.strip().upper()
        data = self._get("/stock/profile2", {"symbol": symbol})
        if not data or (not data.get("ticker") and not data.get("name")):
            return None
        # Ensure ticker key exists
        if "ticker" not in data and symbol:
            data["ticker"] = symbol
        return data

    def search_by_name(self, query: str) -> Optional[Dict[str, Any]]:
        # Clean up the query first
        # query = re.sub(r'inc\.?|co\.?|class [abc]|\.$', '', query.lower())
        query = re.sub(r'\b(inc|co)\.', r'\1', query.lower())
        query = re.sub(r'^[^a-zA-Z]+|[^a-zA-Z]+$', '', query)
        q = query.strip()
        if not q:
            return None
        
        # Try progressively shorter queries if "q too long" error occurs
        words = q.split()
        max_attempts = min(len(words), 3)  # Limit to 3 attempts to prevent rate limiting
        
        for i in range(len(words), max(1, len(words) - max_attempts + 1), -1):
            test_query = ' '.join(words[:i])
            if len(test_query) < 3:  # Too short to be useful
                break
                
            data = self._get("/search", {"q": test_query})
            
            # Check for "q too long" error
            if data and data.get("error") == "q too long":
                # Add extra delay for "q too long" to avoid rapid retries
                time.sleep(0.3)
                continue  # Try shorter query
            
            if not data or not data.get("result"):
                continue  # Try shorter query if no results
            
            # pick the first best match that looks like an equity
            for item in data["result"]:
                symbol = (item.get("symbol") or "").upper()
                description = item.get("description") or ""
                if symbol and description:
                    return {"symbol": symbol, "description": description}
        
        return None

    def get_quote(self, symbol: str) -> Optional[Dict[str, Any]]:
        symbol = symbol.strip().upper()
        data = self._get("/quote", {"symbol": symbol})
        return data

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:
            pass


