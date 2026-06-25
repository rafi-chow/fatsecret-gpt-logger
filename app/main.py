import os
from datetime import date
from typing import List, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .fatsecret_client import FatSecretClient, choose_serving

load_dotenv()

app = FastAPI(
    title="ChatGPT to FatSecret Logger",
    version="0.1.0",
    description="Backend for a Custom GPT Action that logs estimated food-photo meals to FatSecret.",
)

MealType = Literal["breakfast", "lunch", "dinner", "other"]


class MealItem(BaseModel):
    name: str = Field(..., description="Food name to search in FatSecret, e.g. grilled chicken breast")
    portion: Optional[str] = Field(None, description="Human portion hint, e.g. 1 cup, 2 slices, palm-sized")
    grams: Optional[float] = Field(None, description="Estimated grams when visible/known")
    notes: Optional[str] = Field(None, description="Any relevant visual clues, sauce/oil, brand, restaurant, etc.")


class LogMealRequest(BaseModel):
    meal: MealType
    eaten_on: date = Field(..., description="Date eaten in YYYY-MM-DD")
    items: List[MealItem]
    confidence: Optional[int] = Field(None, ge=0, le=100, description="GPT confidence in the photo estimate")
    source: Optional[str] = Field("chatgpt_photo", description="Where this log came from")


class MatchResult(BaseModel):
    requested_name: str
    matched_food_name: str
    food_id: str
    serving_id: str
    serving_description: str
    number_of_units: float
    match_reason: str
    will_log: bool = True


def require_api_key(x_action_key: Optional[str]) -> None:
    expected = os.getenv("ACTION_API_KEY")
    if not expected:
        raise HTTPException(status_code=500, detail="Server missing ACTION_API_KEY")
    if x_action_key != expected:
        raise HTTPException(status_code=401, detail="Invalid action key")


def match_item(client: FatSecretClient, item: MealItem) -> MatchResult:
    results = client.search_foods(item.name, max_results=8)
    if not results:
        raise HTTPException(status_code=404, detail=f"No FatSecret match found for: {item.name}")

    # Simple strategy: prefer Generic over Brand unless GPT included a brand/restaurant clue.
    search_text = f"{item.name} {item.notes or ''}".lower()
    wants_brand = any(token in search_text for token in ["brand", "restaurant", "mcdonald", "chipotle", "chick", "starbucks", "taco bell"])
    chosen = None
    if not wants_brand:
        chosen = next((f for f in results if str(f.get("food_type", "")).lower() == "generic"), None)
    chosen = chosen or results[0]

    food = client.get_food(str(chosen["food_id"]))
    serving, units, reason = choose_serving(food, grams=item.grams, portion_hint=item.portion)

    return MatchResult(
        requested_name=item.name,
        matched_food_name=food.get("food_name") or chosen.get("food_name") or item.name,
        food_id=str(food.get("food_id") or chosen.get("food_id")),
        serving_id=str(serving.get("serving_id")),
        serving_description=str(serving.get("serving_description") or serving.get("measurement_description") or "serving"),
        number_of_units=round(float(units), 3),
        match_reason=reason,
    )


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/preview-meal")
def preview_meal(req: LogMealRequest, x_action_key: Optional[str] = Header(None)):
    require_api_key(x_action_key)
    client = FatSecretClient(region=os.getenv("DEFAULT_REGION", "US"))
    matches = [match_item(client, item) for item in req.items]
    return {
        "meal": req.meal,
        "eaten_on": req.eaten_on.isoformat(),
        "confidence": req.confidence,
        "matches": [m.model_dump() for m in matches],
        "logged": False,
    }


@app.post("/log-meal")
def log_meal(req: LogMealRequest, x_action_key: Optional[str] = Header(None)):
    require_api_key(x_action_key)
    client = FatSecretClient(region=os.getenv("DEFAULT_REGION", "US"))
    matches = [match_item(client, item) for item in req.items]

    logged = []
    for item, m in zip(req.items, matches):
        entry_name = item.name if not item.portion else f"{item.name} ({item.portion})"
        data = client.create_food_entry(
            food_id=m.food_id,
            serving_id=m.serving_id,
            number_of_units=m.number_of_units,
            meal=req.meal,
            eaten_on=req.eaten_on,
            food_entry_name=entry_name,
        )
        logged.append({"match": m.model_dump(), "fatsecret_response": data})

    return {
        "meal": req.meal,
        "eaten_on": req.eaten_on.isoformat(),
        "confidence": req.confidence,
        "logged_count": len(logged),
        "logged": logged,
    }
