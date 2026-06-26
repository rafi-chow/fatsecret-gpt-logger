import base64
import hashlib
import hmac
import os
import re
import time
import secrets
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests


BASE = "https://platform.fatsecret.com/rest"
AUTH_BASE = "https://authentication.fatsecret.com/oauth"


def pct(value: Any) -> str:
    return quote(str(value), safe="")


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


class FatSecretClient:
    """Small FatSecret OAuth 1.0 client for search/get/log diary entries.

    Why OAuth 1.0?
    FatSecret's profile/diary write methods require signed + delegated OAuth1 requests.
    Food search/get can be done with OAuth1 too, so this keeps one auth path.
    """

    def __init__(
        self,
        consumer_key: Optional[str] = None,
        consumer_secret: Optional[str] = None,
        access_token: Optional[str] = None,
        access_secret: Optional[str] = None,
        region: str = "US",
    ) -> None:
        self.consumer_key = consumer_key or os.getenv("FATSECRET_CONSUMER_KEY", "")
        self.consumer_secret = consumer_secret or os.getenv("FATSECRET_CONSUMER_SECRET", "")
        self.access_token = access_token or os.getenv("FATSECRET_ACCESS_TOKEN", "")
        self.access_secret = access_secret or os.getenv("FATSECRET_ACCESS_SECRET", "")
        self.region = region or os.getenv("DEFAULT_REGION", "US")
        if not self.consumer_key or not self.consumer_secret:
            raise RuntimeError("Missing FATSECRET_CONSUMER_KEY or FATSECRET_CONSUMER_SECRET")

    def _oauth_params(self, token: Optional[str] = None) -> Dict[str, str]:
        params = {
            "oauth_consumer_key": self.consumer_key,
            "oauth_nonce": secrets.token_urlsafe(16),
            "oauth_signature_method": "HMAC-SHA1",
            "oauth_timestamp": str(int(time.time())),
            "oauth_version": "1.0",
        }
        if token:
            params["oauth_token"] = token
        return params

    def _signature(self, method: str, url: str, params: Dict[str, Any], token_secret: str = "") -> str:
        # OAuth 1.0 requires encoded, lexicographically sorted parameters.
        encoded_pairs = [(pct(k), pct(v)) for k, v in params.items() if v is not None]
        encoded_pairs.sort()
        normalized = "&".join(f"{k}={v}" for k, v in encoded_pairs)
        base_string = "&".join([method.upper(), pct(url), pct(normalized)])
        signing_key = f"{pct(self.consumer_secret)}&{pct(token_secret)}"
        digest = hmac.new(signing_key.encode(), base_string.encode(), hashlib.sha1).digest()
        return base64.b64encode(digest).decode()

    def _request_oauth1(
        self,
        method: str,
        url: str,
        params: Dict[str, Any],
        token: Optional[str] = None,
        token_secret: str = "",
    ) -> Dict[str, Any]:
        oauth_params = self._oauth_params(token=token)
        signed = {**params, **oauth_params}
        signed["oauth_signature"] = self._signature(method, url, signed, token_secret=token_secret)

        if method.upper() == "GET":
            resp = requests.get(url, params=signed, timeout=30)
        else:
            resp = requests.post(url, data=signed, timeout=30)

        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}
        if not resp.ok:
            raise RuntimeError(f"FatSecret HTTP {resp.status_code}: {data}")
        if isinstance(data, dict) and "error" in data:
            raise RuntimeError(f"FatSecret API error: {data['error']}")
        return data

    def search_foods(self, search_expression: str, max_results: int = 8) -> List[Dict[str, Any]]:
        url = f"{BASE}/foods/search/v1"
        params = {
            "search_expression": search_expression,
            "max_results": min(max_results, 50),
            "page_number": 0,
            "format": "json",
            "region": self.region,
        }
        data = self._request_oauth1("GET", url, params)
        foods = data.get("foods", {}).get("food") if isinstance(data, dict) else None
        return as_list(foods)

    def get_food(self, food_id: str) -> Dict[str, Any]:
        url = f"{BASE}/food/v5"
        params = {
            "food_id": food_id,
            "format": "json",
            "flag_default_serving": "true",
            "region": self.region,
        }
        data = self._request_oauth1("GET", url, params)
        return data.get("food", data)

    def create_food_entry(
        self,
        *,
        food_id: str,
        serving_id: str,
        number_of_units: float,
        meal: str,
        eaten_on: date,
        food_entry_name: str,
    ) -> Dict[str, Any]:
        if not self.access_token or not self.access_secret:
            raise RuntimeError("Missing FATSECRET_ACCESS_TOKEN or FATSECRET_ACCESS_SECRET")
        url = f"{BASE}/food-entries/v1"
        params = {
            "food_id": food_id,
            "serving_id": serving_id,
            "number_of_units": round(float(number_of_units), 3),
            "meal": meal,
            "date": (eaten_on - date(1970, 1, 1)).days,
            "food_entry_name": food_entry_name,
            "format": "json",
        }
        return self._request_oauth1(
            "POST",
            url,
            params,
            token=self.access_token,
            token_secret=self.access_secret,
        )

    def create_food(
        self,
        *,
        food_name: str,
        serving_size: str,
        calories: float,
        fat: float,
        carbohydrate: float,
        protein: float,
        serving_amount: Optional[float] = None,
        serving_amount_unit: str = "g",
        brand_name: str = "Custom GPT Estimate",
    ) -> str:
        """Create a profile custom food and return its FatSecret food_id.

        FatSecret exposes food creation as a profile/Premier method. The
        resulting food still needs to be logged with create_food_entry.
        """
        if not self.access_token or not self.access_secret:
            raise RuntimeError("Missing FATSECRET_ACCESS_TOKEN or FATSECRET_ACCESS_SECRET")

        url = f"{BASE}/food/v2"
        params: Dict[str, Any] = {
            "brand_type": "manufacturer",
            "brand_name": brand_name,
            "food_name": food_name,
            "serving_size": serving_size,
            "calories": round(float(calories), 2),
            "fat": round(float(fat), 2),
            "carbohydrate": round(float(carbohydrate), 2),
            "protein": round(float(protein), 2),
            "format": "json",
            "region": self.region,
        }
        if serving_amount is not None:
            params["serving_amount"] = round(float(serving_amount), 2)
            params["serving_amount_unit"] = serving_amount_unit

        data = self._request_oauth1(
            "POST",
            url,
            params,
            token=self.access_token,
            token_secret=self.access_secret,
        )
        food_id = data.get("food_id") if isinstance(data, dict) else None
        if isinstance(food_id, dict):
            food_id = food_id.get("value")
        if not food_id:
            raise RuntimeError(f"FatSecret custom food response did not include food_id: {data}")
        return str(food_id)


def servings_for(food: Dict[str, Any]) -> List[Dict[str, Any]]:
    return as_list(food.get("servings", {}).get("serving"))


_PORTION_STOPWORDS = {
    "a",
    "about",
    "an",
    "approximately",
    "around",
    "one",
    "roughly",
    "size",
    "sized",
    "the",
}

_PORTION_ALIASES = {
    "cups": "cup",
    "grams": "g",
    "gram": "g",
    "lbs": "lb",
    "pounds": "lb",
    "pound": "lb",
    "ounces": "oz",
    "ounce": "oz",
    "pieces": "piece",
    "servings": "serving",
    "slices": "slice",
    "tablespoons": "tablespoon",
    "tbsp": "tablespoon",
    "teaspoons": "teaspoon",
    "tsp": "teaspoon",
}


def portion_words(value: str) -> set[str]:
    """Return normalized whole words for safe portion-description matching."""
    words = re.findall(r"[a-z0-9]+", value.lower())
    return {
        _PORTION_ALIASES.get(word, word)
        for word in words
        if not word.isdigit() and word not in _PORTION_STOPWORDS
    }


def serving_metric_grams(serving: Dict[str, Any]) -> Optional[float]:
    if str(serving.get("metric_serving_unit") or "").lower() != "g":
        return None
    try:
        amount = float(serving.get("metric_serving_amount"))
    except (TypeError, ValueError):
        return None
    return amount if amount > 0 else None


def scaled_units_for_grams(serving: Dict[str, Any], grams: float) -> Optional[float]:
    """Convert target grams into FatSecret's measurement units for a serving."""
    base_grams = serving_metric_grams(serving)
    if base_grams is None:
        return None
    try:
        base_units = float(serving.get("number_of_units") or 1)
    except (TypeError, ValueError):
        base_units = 1
    return base_units * float(grams) / base_grams


def choose_serving(food: Dict[str, Any], grams: Optional[float] = None, portion_hint: Optional[str] = None) -> Tuple[Dict[str, Any], float, str]:
    """Pick a reasonable FatSecret serving and units.

    For generic foods, if grams are provided, prefer a gram-based serving and scale units.
    For brand foods, FatSecret generally requires number_of_units=1, so this returns 1.
    """
    servings = servings_for(food)
    if not servings:
        raise RuntimeError(f"No servings returned for food_id={food.get('food_id')}")

    food_type = (food.get("food_type") or "").lower()
    hint_words = portion_words(portion_hint or "")

    # Default serving if FatSecret flags one.
    default = next((s for s in servings if str(s.get("is_default", "")).lower() == "true"), None)

    # Match whole normalized words, never substrings ("one" must not match "boneless").
    portion_match = None
    if hint_words:
        scored = []
        for index, serving in enumerate(servings):
            serving_words = portion_words(
                f"{serving.get('serving_description') or ''} "
                f"{serving.get('measurement_description') or ''}"
            )
            score = len(hint_words & serving_words)
            if score:
                scored.append((score, -index, serving))
        if scored:
            portion_match = max(scored, key=lambda item: (item[0], item[1]))[2]

    if grams and food_type == "generic":
        # Preserve a meaningful portion choice such as "cup", but scale it to
        # the supplied gram estimate.
        if portion_match is not None:
            units = scaled_units_for_grams(portion_match, grams)
            if units is not None:
                base_grams = serving_metric_grams(portion_match)
                return portion_match, units, f"matched portion_hint; scaled from {base_grams:g} g"

        gram_servings = [
            (serving_metric_grams(s), s)
            for s in servings
            if serving_metric_grams(s) is not None
        ]
        if gram_servings:
            # Prefer a gram-denominated serving, then 100 g, then the closest
            # metric serving. number_of_units is a measurement amount: a
            # "100 g" serving has 100 units, so 150 g must log as 150, not 1.5.
            gram_servings.sort(
                key=lambda item: (
                    0 if portion_words(str(item[1].get("measurement_description") or "")) == {"g"} else 1,
                    0 if abs(item[0] - 100) < 0.01 else 1,
                    abs(item[0] - grams),
                )
            )
            base_grams, chosen = gram_servings[0]
            units = scaled_units_for_grams(chosen, grams)
            return chosen, units, f"scaled from {base_grams:g} g serving"

    if portion_match is not None:
        return portion_match, float(portion_match.get("number_of_units") or 1), "matched portion_hint"

    # Fall back to default, then first serving.
    chosen = default or servings[0]
    units = float(chosen.get("number_of_units") or 1)
    return chosen, units, "default/first serving"
