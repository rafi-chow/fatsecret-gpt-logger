import os
from datetime import date
from typing import List, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .fatsecret_client import FatSecretClient, choose_serving, servings_for

load_dotenv()

app = FastAPI(
    title="ChatGPT to FatSecret Logger",
    version="0.1.0",
    description="Backend for a Custom GPT Action that logs estimated food-photo meals to FatSecret.",
)

MealType = Literal["breakfast", "lunch", "dinner", "other"]
LogMode = Literal["database", "custom_food"]


class NutritionEstimate(BaseModel):
    calories: float = Field(..., ge=0, description="Estimated calories for this item/portion")
    fat: float = Field(..., ge=0, description="Estimated fat grams for this item/portion")
    carbohydrate: float = Field(..., ge=0, description="Estimated carbohydrate grams for this item/portion")
    protein: float = Field(..., ge=0, description="Estimated protein grams for this item/portion")


class MealItem(BaseModel):
    name: str = Field(..., description="Food name to search in FatSecret, e.g. grilled chicken breast")
    portion: Optional[str] = Field(None, description="Human portion hint, e.g. 1 cup, 2 slices, palm-sized")
    grams: Optional[float] = Field(None, description="Estimated grams when visible/known")
    notes: Optional[str] = Field(None, description="Any relevant visual clues, sauce/oil, brand, restaurant, etc.")
    nutrition: Optional[NutritionEstimate] = Field(
        None,
        description="Required only for log_mode=custom_food. Nutrition estimate for this exact item/portion.",
    )


class LogMealRequest(BaseModel):
    meal: MealType
    eaten_on: date = Field(..., description="Date eaten in YYYY-MM-DD")
    items: List[MealItem]
    confidence: Optional[int] = Field(None, ge=0, le=100, description="GPT confidence in the photo estimate")
    source: Optional[str] = Field("chatgpt_photo", description="Where this log came from")
    log_mode: LogMode = Field(
        "database",
        description="Use database to match existing FatSecret foods, or custom_food to create one custom food per item.",
    )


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


def custom_serving_size(item: MealItem) -> str:
    if item.portion:
        return item.portion
    if item.grams:
        return f"{item.grams:g} g"
    return "1 serving"


def custom_food_preview(item: MealItem) -> dict:
    missing = []
    if item.nutrition is None:
        missing.append("nutrition")
    return {
        "requested_name": item.name,
        "serving_size": custom_serving_size(item),
        "grams": item.grams,
        "nutrition": item.nutrition.model_dump() if item.nutrition else None,
        "will_create_custom_food": not missing,
        "missing_required_fields": missing,
    }


def create_and_log_custom_food(client: FatSecretClient, item: MealItem, req: LogMealRequest) -> dict:
    if item.nutrition is None:
        raise HTTPException(
            status_code=422,
            detail=f"Custom food logging requires nutrition calories/fat/carbohydrate/protein for: {item.name}",
        )

    try:
        food_id = client.create_food(
            food_name=item.name,
            serving_size=custom_serving_size(item),
            serving_amount=item.grams,
            serving_amount_unit="g",
            calories=item.nutrition.calories,
            fat=item.nutrition.fat,
            carbohydrate=item.nutrition.carbohydrate,
            protein=item.nutrition.protein,
        )
        food = client.get_food(food_id)
        servings = servings_for(food)
        if not servings:
            raise RuntimeError(f"No servings returned for custom food_id={food_id}")
        serving = next((s for s in servings if str(s.get("is_default", "")).lower() == "true"), servings[0])
        serving_id = str(serving.get("serving_id"))
        data = client.create_food_entry(
            food_id=food_id,
            serving_id=serving_id,
            number_of_units=1,
            meal=req.meal,
            eaten_on=req.eaten_on,
            food_entry_name=item.name,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"FatSecret custom food creation/logging failed: {exc}",
        ) from exc

    return {
        "requested_name": item.name,
        "created_food_id": food_id,
        "serving_id": serving_id,
        "serving_size": custom_serving_size(item),
        "number_of_units": 1,
        "nutrition": item.nutrition.model_dump(),
        "fatsecret_response": data,
    }


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/preview-meal")
def preview_meal(req: LogMealRequest, x_action_key: Optional[str] = Header(None)):
    require_api_key(x_action_key)
    if req.log_mode == "custom_food":
        return {
            "meal": req.meal,
            "eaten_on": req.eaten_on.isoformat(),
            "confidence": req.confidence,
            "log_mode": req.log_mode,
            "custom_foods": [custom_food_preview(item) for item in req.items],
            "logged": False,
        }

    client = FatSecretClient(region=os.getenv("DEFAULT_REGION", "US"))
    matches = [match_item(client, item) for item in req.items]
    return {
        "meal": req.meal,
        "eaten_on": req.eaten_on.isoformat(),
        "confidence": req.confidence,
        "log_mode": req.log_mode,
        "matches": [m.model_dump() for m in matches],
        "logged": False,
    }


@app.post("/log-meal")
def log_meal(req: LogMealRequest, x_action_key: Optional[str] = Header(None)):
    require_api_key(x_action_key)
    client = FatSecretClient(region=os.getenv("DEFAULT_REGION", "US"))

    if req.log_mode == "custom_food":
        logged_custom_foods = [create_and_log_custom_food(client, item, req) for item in req.items]
        return {
            "meal": req.meal,
            "eaten_on": req.eaten_on.isoformat(),
            "confidence": req.confidence,
            "log_mode": req.log_mode,
            "logged_count": len(logged_custom_foods),
            "logged": logged_custom_foods,
        }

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
        "log_mode": req.log_mode,
        "logged_count": len(logged),
        "logged": logged,
    }
