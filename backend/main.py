"""FastAPI backend for the French Meal-Prep application."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from ai_engine import (
    FridgeRecipesRequest,
    FridgeRecipesResponse,
    GenerateRecipesRequest,
    GenerateRecipesResponse,
    MAX_AUDIO_BYTES,
    MissingApiKeyError,
    VoiceFridgeResponse,
    VoicePreferencesResponse,
    generate_fridge_recipes,
    generate_recipes,
    normalize_audio_mime_type,
    parse_voice_fridge,
    parse_voice_preferences,
)
from database import (
    DEFAULT_DB_PATH,
    clear_fridge_items,
    create_profile,
    delete_favorite,
    delete_fridge_item,
    delete_profile,
    get_ingredient_by_id,
    get_store_multiplier,
    get_stores,
    init_favorites_table,
    init_fridge_table,
    init_profiles_table,
    list_favorites,
    list_fridge_items,
    list_ingredients,
    list_profiles,
    save_favorite,
    update_fridge_item,
    update_ingredient_price,
    update_profile,
    upsert_fridge_items,
)
from seed import seed_database

DB_PATH = DEFAULT_DB_PATH


def ensure_database_seeded(db_path: Path) -> None:
    """Seed SQLite automatically at startup if the database file or ingredients table is empty."""
    needs_seed = not db_path.exists()
    if not needs_seed:
        try:
            with sqlite3.connect(str(db_path)) as conn:
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='ingredients'"
                ).fetchone()
                if row is None:
                    needs_seed = True
                else:
                    count = conn.execute("SELECT COUNT(*) FROM ingredients").fetchone()[0]
                    needs_seed = int(count) == 0
        except sqlite3.Error:
            needs_seed = True
    if needs_seed:
        seed_database(db_path=db_path)


def _parse_allowed_origins() -> List[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if raw:
        return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return ["http://localhost:5173", "http://127.0.0.1:5173"]


app = FastAPI(title="MealPrep FR API", version="2.2.0")
ensure_database_seeded(DB_PATH)
init_profiles_table(db_path=DB_PATH)
init_favorites_table(db_path=DB_PATH)
init_fridge_table(db_path=DB_PATH)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_allowed_origins(),
    allow_origin_regex=r"https://.*\.pages\.dev",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UpdatePriceRequest(BaseModel):
    avg_price_per_kg: float = Field(..., gt=0, le=500)


class ProfilePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    config: Dict[str, Any] = Field(default_factory=dict)


class ShoppingRecipeIngredientInput(BaseModel):
    ingredient_id: int = Field(default=0, ge=0)
    grams_per_portion: float = Field(..., gt=0)
    name: Optional[str] = None
    aisle: Optional[str] = None
    cost_per_portion: Optional[float] = None


class FavoritePayload(BaseModel):
    recipe: Dict[str, Any]


class FridgeItemPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    quantity: Optional[str] = Field(default=None, max_length=60)
    zone: str = Field(default="frais")


class FridgeBatchPayload(BaseModel):
    name: Optional[str] = None
    quantity: Optional[str] = None
    zone: Optional[str] = None
    items: Optional[List[FridgeItemPayload]] = None


class FridgeUpdatePayload(BaseModel):
    name: Optional[str] = None
    quantity: Optional[str] = None
    zone: Optional[str] = None


class ShoppingRecipeInput(BaseModel):
    recipe_id: str
    title: str
    portions: int = Field(default=1, ge=1)
    ingredients: List[ShoppingRecipeIngredientInput] = Field(default_factory=list)


class ShoppingListRequest(BaseModel):
    store: str = Field(default="Leclerc", min_length=1)
    servings: int = Field(default=2, ge=1, le=12)
    persons: Optional[int] = Field(default=None, ge=1, le=12)
    weekly_budget: float = Field(default=60.0, gt=0)
    selected_recipes: List[ShoppingRecipeInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _sync_persons_and_servings(self) -> "ShoppingListRequest":
        if self.persons is not None:
            self.servings = self.persons
        else:
            self.persons = self.servings
        return self


class ShoppingItem(BaseModel):
    ingredient_id: int
    name: str
    aisle: str
    image_url: str
    total_grams: float
    estimated_cost: float


class RecipeShoppingBreakdown(BaseModel):
    recipe_id: str
    title: str
    portions: int
    subtotal_cost: float
    items: List[ShoppingItem]


class AisleShoppingGroup(BaseModel):
    aisle: str
    subtotal_cost: float
    items: List[ShoppingItem]


class ShoppingListResponse(BaseModel):
    store: str
    price_multiplier: float
    servings: int
    persons: int
    weekly_budget: float
    total_cost: float
    remaining_budget: float
    is_over_budget: bool
    by_recipe: List[RecipeShoppingBreakdown]
    by_aisle: List[AisleShoppingGroup]


@app.get("/api/health")
def health_check() -> dict:
    return {"status": "ok"}


@app.get("/api/stores")
def api_get_stores() -> dict:
    return {"stores": get_stores(db_path=DB_PATH)}


@app.get("/api/ingredients")
def api_get_ingredients(
    aisle: Optional[str] = Query(default=None),
    diet: Optional[List[str]] = Query(default=None),
    search: Optional[str] = Query(default=None),
) -> dict:
    items = list_ingredients(db_path=DB_PATH, aisle=aisle, diets=diet, search=search)
    return {"count": len(items), "ingredients": items}


@app.put("/api/ingredients/{ingredient_id}/price")
def api_update_ingredient_price(ingredient_id: int, body: UpdatePriceRequest) -> dict:
    updated = update_ingredient_price(
        ingredient_id=ingredient_id,
        avg_price_per_kg=body.avg_price_per_kg,
        db_path=DB_PATH,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Ingrédient {ingredient_id} introuvable.")
    return {"ingredient": updated}


@app.post("/api/generate-recipes", response_model=GenerateRecipesResponse)
def api_generate_recipes(body: GenerateRecipesRequest) -> GenerateRecipesResponse:
    try:
        return generate_recipes(body, db_path=DB_PATH)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/fridge-recipes", response_model=FridgeRecipesResponse)
def api_fridge_recipes(body: FridgeRecipesRequest) -> FridgeRecipesResponse:
    try:
        return generate_fridge_recipes(body, db_path=DB_PATH)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/profiles")
def api_list_profiles() -> dict:
    return {"profiles": list_profiles(db_path=DB_PATH)}


@app.post("/api/profiles", status_code=201)
def api_create_profile(body: ProfilePayload) -> dict:
    return {"profile": create_profile(body.name, body.config, db_path=DB_PATH)}


@app.put("/api/profiles/{profile_id}")
def api_update_profile(profile_id: int, body: ProfilePayload) -> dict:
    updated = update_profile(profile_id, body.name, body.config, db_path=DB_PATH)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Profil {profile_id} introuvable.")
    return {"profile": updated}


@app.delete("/api/profiles/{profile_id}")
def api_delete_profile(profile_id: int) -> dict:
    deleted = delete_profile(profile_id, db_path=DB_PATH)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Profil {profile_id} introuvable.")
    return {"deleted": True, "id": profile_id}


@app.post("/api/shopping-list", response_model=ShoppingListResponse)
def api_shopping_list(body: ShoppingListRequest) -> ShoppingListResponse:
    multiplier = get_store_multiplier(body.store, db_path=DB_PATH)
    if multiplier is None:
        raise HTTPException(status_code=400, detail=f"Enseigne inconnue : {body.store}")

    persons = body.persons or body.servings
    by_recipe: List[RecipeShoppingBreakdown] = []
    aggregated: Dict[int, Dict[str, object]] = {}

    for rec in body.selected_recipes:
        rec_items: List[ShoppingItem] = []
        rec_subtotal = 0.0
        total_portions = rec.portions * persons

        for ing_input in rec.ingredients:
            ing = (
                get_ingredient_by_id(ing_input.ingredient_id, db_path=DB_PATH)
                if ing_input.ingredient_id > 0
                else None
            )
            if ing is None:
                if ing_input.name:
                    # Handle favorited / Mon Frigo ingredients not in SQLite catalog
                    grams = round(ing_input.grams_per_portion * total_portions, 1)
                    unit_cost = (
                        float(ing_input.cost_per_portion)
                        if ing_input.cost_per_portion is not None
                        else round((ing_input.grams_per_portion / 1000.0) * 5.0 * multiplier, 2)
                    )
                    cost = round(unit_cost * total_portions, 2)
                    aisle_name = ing_input.aisle or "Épicerie"
                    synth_id = ing_input.ingredient_id if ing_input.ingredient_id > 0 else -abs(hash(ing_input.name.lower()) % 100000) - 1
                    rec_subtotal += cost
                    rec_items.append(
                        ShoppingItem(
                            ingredient_id=synth_id,
                            name=ing_input.name,
                            aisle=aisle_name,
                            image_url="",
                            total_grams=grams,
                            estimated_cost=cost,
                        )
                    )
                    if synth_id not in aggregated:
                        aggregated[synth_id] = {
                            "ingredient_id": synth_id,
                            "name": ing_input.name,
                            "aisle": aisle_name,
                            "image_url": "",
                            "total_grams": 0.0,
                            "avg_price_per_kg": round((unit_cost / max(0.001, ing_input.grams_per_portion / 1000.0)) / max(0.1, multiplier), 2),
                        }
                    aggregated[synth_id]["total_grams"] = float(aggregated[synth_id]["total_grams"]) + grams
                    continue
                raise HTTPException(
                    status_code=404,
                    detail=f"Ingrédient {ing_input.ingredient_id} introuvable.",
                )

            grams = round(ing_input.grams_per_portion * total_portions, 1)
            cost = round((grams / 1000.0) * ing["avg_price_per_kg"] * multiplier, 2)
            rec_subtotal += cost

            rec_items.append(
                ShoppingItem(
                    ingredient_id=ing["id"],
                    name=ing["name"],
                    aisle=ing["aisle"],
                    image_url=ing.get("image_url") or "",
                    total_grams=grams,
                    estimated_cost=cost,
                )
            )

            if ing["id"] not in aggregated:
                aggregated[ing["id"]] = {
                    "ingredient_id": ing["id"],
                    "name": ing["name"],
                    "aisle": ing["aisle"],
                    "image_url": ing.get("image_url") or "",
                    "total_grams": 0.0,
                    "avg_price_per_kg": ing["avg_price_per_kg"],
                }
            aggregated[ing["id"]]["total_grams"] = float(aggregated[ing["id"]]["total_grams"]) + grams

        by_recipe.append(
            RecipeShoppingBreakdown(
                recipe_id=rec.recipe_id,
                title=rec.title,
                portions=total_portions,
                subtotal_cost=round(rec_subtotal, 2),
                items=rec_items,
            )
        )

    aisle_map: Dict[str, List[ShoppingItem]] = {}
    total_cost = 0.0
    for entry in aggregated.values():
        grams = round(float(entry["total_grams"]), 1)
        cost = round((grams / 1000.0) * float(entry["avg_price_per_kg"]) * multiplier, 2)
        total_cost += cost
        item = ShoppingItem(
            ingredient_id=int(entry["ingredient_id"]),
            name=str(entry["name"]),
            aisle=str(entry["aisle"]),
            image_url=str(entry["image_url"]),
            total_grams=grams,
            estimated_cost=cost,
        )
        aisle_map.setdefault(item.aisle, []).append(item)

    aisle_order = [
        "Fruits & Légumes",
        "Boucherie/Poissonnerie",
        "Frais",
        "Épicerie",
        "Surgelés",
    ]
    sorted_aisles = sorted(
        aisle_map.keys(),
        key=lambda a: (aisle_order.index(a) if a in aisle_order else 99, a),
    )

    by_aisle: List[AisleShoppingGroup] = []
    for aisle in sorted_aisles:
        items_sorted = sorted(aisle_map[aisle], key=lambda x: x.name)
        subtotal = round(sum(i.estimated_cost for i in items_sorted), 2)
        by_aisle.append(
            AisleShoppingGroup(aisle=aisle, subtotal_cost=subtotal, items=items_sorted)
        )

    total_cost = round(total_cost, 2)
    remaining_budget = round(body.weekly_budget - total_cost, 2)

    return ShoppingListResponse(
        store=body.store,
        price_multiplier=multiplier,
        servings=persons,
        persons=persons,
        weekly_budget=body.weekly_budget,
        total_cost=total_cost,
        remaining_budget=remaining_budget,
        is_over_budget=total_cost > body.weekly_budget,
        by_recipe=by_recipe,
        by_aisle=by_aisle,
    )


async def _read_and_validate_audio(file: UploadFile) -> Tuple[bytes, str]:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Le fichier audio est vide.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Le fichier audio dépasse la limite de 10 Mo.",
        )
    try:
        mime_type = normalize_audio_mime_type(file.content_type, file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return data, mime_type


@app.post("/api/voice/parse-preferences", response_model=VoicePreferencesResponse)
async def api_voice_parse_preferences(
    file: UploadFile = File(...),
) -> VoicePreferencesResponse:
    audio_bytes, mime_type = await _read_and_validate_audio(file)
    try:
        return parse_voice_preferences(audio_bytes, mime_type, db_path=DB_PATH)
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        print(f"[MealPrep][Voice][Preferences] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise HTTPException(
            status_code=503,
            detail="Impossible d'analyser la note vocale pour le moment.",
        ) from exc


@app.post("/api/voice/parse-fridge", response_model=VoiceFridgeResponse)
async def api_voice_parse_fridge(
    file: UploadFile = File(...),
) -> VoiceFridgeResponse:
    audio_bytes, mime_type = await _read_and_validate_audio(file)
    try:
        return parse_voice_fridge(audio_bytes, mime_type, db_path=DB_PATH)
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        print(f"[MealPrep][Voice][Fridge] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise HTTPException(
            status_code=503,
            detail="Impossible d'analyser la note vocale pour le moment.",
        ) from exc


# --- Favorite Recipes (Carnet) Endpoints ---


@app.get("/api/favorites")
def api_list_favorites() -> dict:
    return {"favorites": list_favorites(db_path=DB_PATH)}


@app.post("/api/favorites", status_code=201)
def api_save_favorite(body: FavoritePayload) -> dict:
    try:
        fav = save_favorite(body.recipe, db_path=DB_PATH)
        return {"favorite": fav}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/favorites/{favorite_id}")
def api_delete_favorite(favorite_id: int) -> dict:
    deleted = delete_favorite(favorite_id, db_path=DB_PATH)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Favori {favorite_id} introuvable.")
    return {"deleted": True, "favorite_id": favorite_id}


# --- Persistent Fridge Inventory Endpoints ---


@app.get("/api/fridge")
def api_list_fridge() -> dict:
    return {"items": list_fridge_items(db_path=DB_PATH)}


@app.post("/api/fridge", status_code=201)
def api_add_fridge_items(body: FridgeBatchPayload) -> dict:
    entries: List[Dict[str, Any]] = []
    if body.items:
        entries = [it.model_dump() for it in body.items]
    elif body.name and body.name.strip():
        entries = [{"name": body.name, "quantity": body.quantity, "zone": body.zone or "frais"}]
    if not entries:
        raise HTTPException(status_code=400, detail="Aucun article à ajouter au frigo.")
    saved = upsert_fridge_items(entries, db_path=DB_PATH)
    return {"items": saved, "all_items": list_fridge_items(db_path=DB_PATH)}


@app.put("/api/fridge/{item_id}")
def api_update_fridge_item(item_id: int, body: FridgeUpdatePayload) -> dict:
    updated = update_fridge_item(
        item_id=item_id,
        quantity=body.quantity,
        zone=body.zone,
        name=body.name,
        db_path=DB_PATH,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Article {item_id} introuvable.")
    return {"item": updated}


@app.delete("/api/fridge/{item_id}")
def api_delete_fridge_item(item_id: int) -> dict:
    deleted = delete_fridge_item(item_id, db_path=DB_PATH)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Article {item_id} introuvable.")
    return {"deleted": True, "id": item_id}


@app.delete("/api/fridge")
def api_clear_fridge() -> dict:
    count = clear_fridge_items(db_path=DB_PATH)
    return {"cleared": True, "deleted_count": count}
