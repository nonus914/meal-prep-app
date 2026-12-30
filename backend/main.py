"""FastAPI backend for the French Meal-Prep application."""

from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from ai_engine import GenerateRecipesRequest, GenerateRecipesResponse, generate_recipes
from database import (
    DEFAULT_DB_PATH,
    get_ingredient_by_id,
    get_store_multiplier,
    get_stores,
    list_ingredients,
    update_ingredient_price,
)

DB_PATH = DEFAULT_DB_PATH

app = FastAPI(title="MealPrep FR API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UpdatePriceRequest(BaseModel):
    avg_price_per_kg: float = Field(..., gt=0, le=500)


class ShoppingRecipeIngredientInput(BaseModel):
    ingredient_id: int = Field(..., ge=1)
    grams_per_portion: float = Field(..., gt=0)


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
            ing = get_ingredient_by_id(ing_input.ingredient_id, db_path=DB_PATH)
            if ing is None:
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
