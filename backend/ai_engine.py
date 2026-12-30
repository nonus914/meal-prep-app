"""Gemini AI recipe generation engine with dynamic pool sizing, macro calibration, and auto-correction."""

from __future__ import annotations

import logging
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

from pydantic import BaseModel, Field, field_validator, model_validator

from database import get_store_multiplier, list_ingredients

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
GEMINI_MODEL = "gemini-3.5-flash-lite"


# --- Request & Slot Models ---


class MealSlot(BaseModel):
    day: str = Field(..., min_length=1)
    meal_type: str = Field(..., min_length=1)


class GenerateRecipesRequest(BaseModel):
    store: str = Field(default="Leclerc", min_length=1)
    weekly_budget: float = Field(default=60.0, gt=0)
    servings: int = Field(default=2, ge=1, le=12)
    persons: Optional[int] = Field(default=None, ge=1, le=12)
    meal_slots: List[MealSlot] = Field(default_factory=list)
    target_kcal_per_day: int = Field(default=2000, ge=800, le=6000)
    min_protein_per_day: int = Field(default=100, ge=0, le=400)
    diets: List[str] = Field(default_factory=list)
    favorite_foods: List[str] = Field(default_factory=list)
    excluded_foods: List[str] = Field(default_factory=list)

    @field_validator("diets", "favorite_foods", "excluded_foods", mode="before")
    @classmethod
    def _clean_str_list(cls, v: Any) -> List[str]:
        if not v:
            return []
        return [str(item).strip() for item in v if str(item).strip()]

    @model_validator(mode="after")
    def _sync_persons_and_servings(self) -> "GenerateRecipesRequest":
        if self.persons is not None:
            self.servings = self.persons
        else:
            self.persons = self.servings
        return self


# --- Gemini Structured Output Schema (no gt/lt for google-genai t_schema compatibility) ---


class AIRecipeIngredient(BaseModel):
    ingredient_id: int = Field(..., ge=1)
    grams_per_portion: float = Field(..., ge=1, le=2000)


class AIRecipeDraft(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    description: str = Field(..., min_length=5, max_length=300)
    meal_type: str = Field(..., min_length=2, max_length=40)
    prep_time_min: int = Field(..., ge=1, le=180)
    cook_time_min: int = Field(..., ge=0, le=240)
    ingredients: List[AIRecipeIngredient] = Field(..., min_length=2)
    steps: List[str] = Field(..., min_length=3)
    tags: List[str] = Field(default_factory=list)


class AIRecipesBatch(BaseModel):
    recipes: List[AIRecipeDraft]


# --- Enriched API Output Models ---


class RecipeIngredientDetail(BaseModel):
    ingredient_id: int
    name: str
    aisle: str
    image_url: str
    grams_per_portion: float
    total_grams: float
    kcal: float
    protein: float
    carbs: float
    fat: float
    cost_per_portion: float
    total_cost: float


class Recipe(BaseModel):
    id: str
    title: str
    description: str
    meal_type: str
    prep_time_min: int
    cook_time_min: int
    servings: int
    persons: int
    ingredients: List[RecipeIngredientDetail]
    steps: List[str]
    tags: List[str]
    kcal_per_portion: float
    protein_per_portion: float
    carbs_per_portion: float
    fat_per_portion: float
    cost_per_portion: float
    total_cost: float
    image_url: str
    youtube_url: str
    google_images_url: str


class GenerateRecipesResponse(BaseModel):
    store: str
    price_multiplier: float
    servings: int
    persons: int
    weekly_budget: float
    target_recipe_count: int
    target_kcal_per_meal: float
    min_protein_per_meal: float
    recipes: List[Recipe]
    attempts_used: int
    used_fallback: bool
    fallback_reason: Optional[str] = None
    validation_warnings: List[str] = Field(default_factory=list)


# --- Dynamic Pool & Target Calculations ---


def compute_target_recipe_count(meal_slots: List[MealSlot]) -> int:
    """Compute recipe pool size: max(20, total_slots + 6), capped at 24."""
    total_slots = len(meal_slots) if meal_slots else 14
    return min(24, max(20, total_slots + 6))


def compute_per_meal_targets(req: GenerateRecipesRequest) -> Tuple[float, float, float]:
    """Return (meals_per_day, target_kcal_per_meal, min_protein_per_meal)."""
    if req.meal_slots:
        distinct_days = max(1, len({s.day.strip().lower() for s in req.meal_slots}))
        meals_per_day = max(1.0, len(req.meal_slots) / distinct_days)
    else:
        meals_per_day = 2.0
    target_kcal_per_meal = round(req.target_kcal_per_day / meals_per_day, 1)
    min_protein_per_meal = round(req.min_protein_per_day / meals_per_day, 1)
    return meals_per_day, target_kcal_per_meal, min_protein_per_meal


def _has_breakfast_slot(meal_slots: List[MealSlot]) -> bool:
    return any("petit" in s.meal_type.lower() for s in meal_slots)


def _compute_meal_type_quotas(meal_slots: List[MealSlot], total_count: int) -> Dict[str, int]:
    if _has_breakfast_slot(meal_slots):
        base = total_count // 3
        rem = total_count % 3
        return {
            "Petit-déjeuner": base + (1 if rem > 2 else 0),
            "Déjeuner": base + (1 if rem > 0 else 0),
            "Dîner": base + (1 if rem > 1 else 0),
        }
    half = total_count // 2
    return {
        "Déjeuner": half + (total_count % 2),
        "Dîner": half,
    }


# --- Filtering & Image Mapping ---


def filter_allowed_ingredients(
    ingredients: List[Dict[str, Any]],
    diets: List[str],
    excluded_foods: List[str],
) -> List[Dict[str, Any]]:
    """Filter SQLite ingredients strictly by diet flags and case-insensitive excluded substrings."""
    normalized_diets = [d.strip().lower() for d in diets if d.strip()]
    normalized_exclusions = [e.strip().lower() for e in excluded_foods if e.strip()]

    allowed: List[Dict[str, Any]] = []
    for ing in ingredients:
        diet_ok = True
        for diet in normalized_diets:
            flag_key = f"is_{diet}"
            if flag_key in ing and not ing[flag_key]:
                diet_ok = False
                break
        if not diet_ok:
            continue

        ing_name_lower = ing["name"].lower()
        if any(excl in ing_name_lower for excl in normalized_exclusions):
            continue

        allowed.append(ing)
    return allowed


def _build_search_urls(title: str) -> Tuple[str, str]:
    query = quote_plus(f"recette {title}")
    youtube_url = f"https://www.youtube.com/results?search_query={query}"
    google_images_url = f"https://www.google.com/search?tbm=isch&q={query}"
    return youtube_url, google_images_url


RECIPE_PHOTO_BY_KEYWORD = [
    (("porridge", "avoine", "pancake", "overnight", "yaourt", "skyr", "omelette", "matin"), "https://images.unsplash.com/photo-1517673132405-a56a62b18caf?auto=format&fit=crop&w=600&h=400&q=80"),
    (("saumon", "truite", "cabillaud", "colin", "maquereau", "thon", "crevettes"), "https://images.unsplash.com/photo-1467003909585-2f8a72700288?auto=format&fit=crop&w=600&h=400&q=80"),
    (("pâtes", "spaghetti", "penne", "gnocchi", "bolognaise"), "https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?auto=format&fit=crop&w=600&h=400&q=80"),
    (("curry", "dahl", "coco", "thaï", "wok", "asiatique", "teriyaki", "soja", "sésame"), "https://images.unsplash.com/photo-1455619452474-d2be8b1e70cd?auto=format&fit=crop&w=600&h=400&q=80"),
    (("mexicain", "chili", "fajitas", "wrap", "burrito", "tacos"), "https://images.unsplash.com/photo-1565299585323-38d6b0865b47?auto=format&fit=crop&w=600&h=400&q=80"),
    (("salade", "méditerranéen", "feta", "couscous", "taboulé"), "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=600&h=400&q=80"),
    (("bowl", "buddha", "poke", "quinoa"), "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=600&h=400&q=80"),
    (("poulet", "dinde", "volaille"), "https://images.unsplash.com/photo-1598515214211-89d3c73ae83b?auto=format&fit=crop&w=600&h=400&q=80"),
    (("boeuf", "steak", "bourguignon", "agneau", "veau", "mijoté"), "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&h=400&q=80"),
]


def _resolve_recipe_image(title: str, meal_type: str, ing_names: List[str]) -> str:
    haystack = f"{title} {meal_type} {' '.join(ing_names)}".lower()
    for keywords, url in RECIPE_PHOTO_BY_KEYWORD:
        if any(kw in haystack for kw in keywords):
            return url
    return "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=600&h=400&q=80"


# --- Mathematical Macro Auto-Calibration ---


def _calc_totals(items: List[Tuple[Dict[str, Any], float]]) -> Tuple[float, float, float, float]:
    kcal = sum(ing["kcal_per_100g"] * g / 100.0 for ing, g in items)
    prot = sum(ing["protein_per_100g"] * g / 100.0 for ing, g in items)
    carbs = sum(ing["carbs_per_100g"] * g / 100.0 for ing, g in items)
    fat = sum(ing["fat_per_100g"] * g / 100.0 for ing, g in items)
    return kcal, prot, carbs, fat


def _classify_ingredient(ing: Dict[str, Any]) -> str:
    if ing["protein_per_100g"] >= 12.0:
        return "protein"
    if ing["carbs_per_100g"] >= 15.0:
        return "carb"
    if ing["fat_per_100g"] >= 15.0:
        return "fat"
    return "veg"


def calibrate_recipe_grams(
    items: List[Tuple[Dict[str, Any], float]],
    target_kcal: float,
    min_protein: float,
    allowed_by_id: Dict[int, Dict[str, Any]],
) -> List[Tuple[Dict[str, Any], float]]:
    """
    Proportionally calibrate ingredient grams per portion so the recipe lands within
    ±8% of `target_kcal` while meeting `min_protein`.
    """
    if not items:
        return items

    working: List[List[Any]] = [[ing, max(5.0, float(g))] for ing, g in items]

    def totals() -> Tuple[float, float]:
        k = sum(row[0]["kcal_per_100g"] * row[1] / 100.0 for row in working)
        p = sum(row[0]["protein_per_100g"] * row[1] / 100.0 for row in working)
        return k, p

    # 1. Ensure minimum protein first
    if min_protein > 0:
        _, curr_p = totals()
        if curr_p < min_protein:
            prot_rows = [r for r in working if _classify_ingredient(r[0]) == "protein"]
            if prot_rows:
                prot_from_sources = sum(r[0]["protein_per_100g"] * r[1] / 100.0 for r in prot_rows)
                other_prot = curr_p - prot_from_sources
                needed_from_sources = max(0.0, min_protein - other_prot)
                if prot_from_sources > 0:
                    scale = needed_from_sources / prot_from_sources
                    for r in prot_rows:
                        r[1] = min(350.0, max(15.0, r[1] * scale))

            # If still below min_protein, supplement with leanest high-protein ingredient in catalog
            _, curr_p = totals()
            if curr_p < min_protein and allowed_by_id:
                existing_ids = {r[0]["id"] for r in working}
                candidates = [
                    ing
                    for ing in allowed_by_id.values()
                    if ing["protein_per_100g"] >= 15.0 and ing["id"] not in existing_ids
                ]
                if not candidates:
                    candidates = sorted(
                        allowed_by_id.values(),
                        key=lambda x: x["protein_per_100g"] / max(1.0, x["kcal_per_100g"]),
                        reverse=True,
                    )
                if candidates:
                    best = max(
                        candidates,
                        key=lambda x: x["protein_per_100g"] / max(1.0, x["kcal_per_100g"]),
                    )
                    missing_p = min_protein - curr_p
                    add_g = min(280.0, max(25.0, (missing_p / max(1.0, best["protein_per_100g"])) * 100.0))
                    working.append([best, add_g])

    # 2. Iteratively calibrate calories to [0.92 * target_kcal, 1.08 * target_kcal]
    low_kcal = target_kcal * 0.92
    high_kcal = target_kcal * 1.08

    for _ in range(8):
        curr_kcal, curr_p = totals()
        if low_kcal <= curr_kcal <= high_kcal and curr_p >= min_protein:
            break

        if curr_kcal <= 0:
            break

        if curr_kcal > high_kcal:
            excess = curr_kcal - target_kcal
            # Prefer reducing carb & fat sources first to protect protein
            adjustable = [r for r in working if _classify_ingredient(r[0]) in ("carb", "fat")]
            adj_kcal = sum(r[0]["kcal_per_100g"] * r[1] / 100.0 for r in adjustable)
            if adj_kcal > 1.0:
                ratio = max(0.05, (adj_kcal - excess) / adj_kcal)
                for r in adjustable:
                    min_g = 5.0 if _classify_ingredient(r[0]) == "fat" else 10.0
                    r[1] = max(min_g, r[1] * ratio)
            else:
                ratio = target_kcal / curr_kcal
                for r in working:
                    min_g = 5.0 if _classify_ingredient(r[0]) == "fat" else 10.0
                    r[1] = max(min_g, r[1] * ratio)

        elif curr_kcal < low_kcal:
            deficit = target_kcal - curr_kcal
            adjustable = [r for r in working if _classify_ingredient(r[0]) in ("carb", "fat")]
            adj_kcal = sum(r[0]["kcal_per_100g"] * r[1] / 100.0 for r in adjustable)
            if adj_kcal > 10.0:
                ratio = min(3.5, (adj_kcal + deficit) / adj_kcal)
                for r in adjustable:
                    r[1] = min(400.0 if _classify_ingredient(r[0]) == "carb" else 60.0, r[1] * ratio)
            else:
                ratio = min(3.0, target_kcal / curr_kcal)
                for r in working:
                    r[1] = min(450.0, r[1] * ratio)

        # Re-check protein floor after calorie adjustment
        if min_protein > 0:
            _, curr_p = totals()
            if curr_p < min_protein:
                prot_rows = [r for r in working if _classify_ingredient(r[0]) == "protein"]
                if prot_rows:
                    p_from = sum(r[0]["protein_per_100g"] * r[1] / 100.0 for r in prot_rows)
                    if p_from > 0:
                        scale_p = (p_from + (min_protein - curr_p)) / p_from
                        for r in prot_rows:
                            r[1] = min(380.0, r[1] * scale_p)

    # 3. Final uniform nudge if still outside ±8%
    curr_kcal, curr_p = totals()
    if curr_kcal > 0 and not (low_kcal <= curr_kcal <= high_kcal):
        ratio = target_kcal / curr_kcal
        for r in working:
            r[1] = max(5.0, r[1] * ratio)

    return [(r[0], round(r[1], 1)) for r in working]


# --- Hydration & Validation ---


def hydrate_and_validate_batch(
    batch: AIRecipesBatch,
    allowed_by_id: Dict[int, Dict[str, Any]],
    price_multiplier: float,
    req: GenerateRecipesRequest,
    target_recipe_count: Optional[int] = None,
    calibrate: bool = True,
) -> Tuple[List[Recipe], List[str]]:
    """Calibrate grams, compute exact macros/costs from SQLite values, and validate constraints."""
    errors: List[str] = []
    hydrated: List[Recipe] = []
    expected_count = target_recipe_count or compute_target_recipe_count(req.meal_slots)
    _, target_kcal_per_meal, min_protein_per_meal = compute_per_meal_targets(req)
    persons = req.persons or req.servings

    if len(batch.recipes) < expected_count:
        errors.append(
            f"Le lot doit contenir au moins {expected_count} recettes (reçu : {len(batch.recipes)})."
        )

    seen_titles = set()
    for idx, draft in enumerate(batch.recipes[:expected_count], start=1):
        title_clean = draft.title.strip()
        title_key = title_clean.lower()
        if title_key in seen_titles:
            errors.append(f"Recette #{idx} ({title_clean}) : titre en double.")
        seen_titles.add(title_key)

        if len(draft.ingredients) < 2:
            errors.append(f"Recette '{title_clean}' : au moins 2 ingrédients requis.")
        if len(draft.steps) < 3:
            errors.append(f"Recette '{title_clean}' : au moins 3 étapes détaillées requises.")

        resolved_items: List[Tuple[Dict[str, Any], float]] = []
        for item in draft.ingredients:
            ing = allowed_by_id.get(item.ingredient_id)
            if ing is None:
                errors.append(
                    f"Recette '{title_clean}' : ingredient_id={item.ingredient_id} "
                    "inexistant ou interdit par les régimes/exclusions."
                )
                continue
            if item.grams_per_portion <= 0:
                errors.append(
                    f"Recette '{title_clean}' : grammage invalide ({item.grams_per_portion}g) "
                    f"pour {ing['name']}."
                )
                continue
            resolved_items.append((ing, float(item.grams_per_portion)))

        if calibrate and resolved_items and not any(
            f"'{title_clean}'" in e and "inexistant" in e for e in errors
        ):
            resolved_items = calibrate_recipe_grams(
                resolved_items,
                target_kcal=target_kcal_per_meal,
                min_protein=min_protein_per_meal,
                allowed_by_id=allowed_by_id,
            )

        ing_details: List[RecipeIngredientDetail] = []
        kcal_sum = 0.0
        protein_sum = 0.0
        carbs_sum = 0.0
        fat_sum = 0.0
        cost_portion_sum = 0.0

        for ing, grams_portion in resolved_items:
            factor = grams_portion / 100.0
            kcal = round(ing["kcal_per_100g"] * factor, 1)
            protein = round(ing["protein_per_100g"] * factor, 1)
            carbs = round(ing["carbs_per_100g"] * factor, 1)
            fat = round(ing["fat_per_100g"] * factor, 1)
            cost_portion = round(
                (grams_portion / 1000.0) * ing["avg_price_per_kg"] * price_multiplier,
                2,
            )
            total_grams = round(grams_portion * persons, 1)
            total_cost = round(cost_portion * persons, 2)

            kcal_sum += kcal
            protein_sum += protein
            carbs_sum += carbs
            fat_sum += fat
            cost_portion_sum += cost_portion

            ing_details.append(
                RecipeIngredientDetail(
                    ingredient_id=ing["id"],
                    name=ing["name"],
                    aisle=ing["aisle"],
                    image_url=ing.get("image_url") or "",
                    grams_per_portion=round(grams_portion, 1),
                    total_grams=total_grams,
                    kcal=kcal,
                    protein=protein,
                    carbs=carbs,
                    fat=fat,
                    cost_per_portion=cost_portion,
                    total_cost=total_cost,
                )
            )

        youtube_url, google_images_url = _build_search_urls(title_clean)
        image_url = _resolve_recipe_image(
            title_clean, draft.meal_type, [d.name for d in ing_details]
        )
        hydrated.append(
            Recipe(
                id=f"rec-{idx}",
                title=title_clean,
                description=draft.description.strip(),
                meal_type=draft.meal_type.strip(),
                prep_time_min=draft.prep_time_min,
                cook_time_min=draft.cook_time_min,
                servings=persons,
                persons=persons,
                ingredients=ing_details,
                steps=[s.strip() for s in draft.steps if s.strip()],
                tags=draft.tags,
                kcal_per_portion=round(kcal_sum, 1),
                protein_per_portion=round(protein_sum, 1),
                carbs_per_portion=round(carbs_sum, 1),
                fat_per_portion=round(fat_sum, 1),
                cost_per_portion=round(cost_portion_sum, 2),
                total_cost=round(cost_portion_sum * persons, 2),
                image_url=image_url,
                youtube_url=youtube_url,
                google_images_url=google_images_url,
            )
        )

    if not errors and hydrated:
        num_slots = len(req.meal_slots) if req.meal_slots else 14
        sorted_by_cost = sorted(hydrated, key=lambda r: r.total_cost)
        cheapest_subset = sorted_by_cost[: min(num_slots, len(sorted_by_cost))]
        avg_cheapest = sum(r.total_cost for r in cheapest_subset) / len(cheapest_subset)
        projected_cost = avg_cheapest * num_slots
        if projected_cost > req.weekly_budget * 1.15:
            errors.append(
                f"Coût hebdomadaire projeté trop élevé (~{projected_cost:.2f}€ pour {num_slots} repas "
                f"× {persons} pers. vs budget {req.weekly_budget:.2f}€). Privilégie des ingrédients "
                "plus économiques (poulet, oeufs, lentilles, riz, pâtes, légumes de saison)."
            )

    return hydrated, errors


# --- Prompt & Gemini Structured Call ---


def _build_prompt(
    req: GenerateRecipesRequest,
    allowed_ingredients: List[Dict[str, Any]],
    price_multiplier: float,
) -> str:
    target_count = compute_target_recipe_count(req.meal_slots)
    meals_per_day, target_kcal_per_meal, min_protein_per_meal = compute_per_meal_targets(req)
    quotas = _compute_meal_type_quotas(req.meal_slots, target_count)
    quotas_str = ", ".join(f"{k}: {v}" for k, v in quotas.items())
    persons = req.persons or req.servings

    catalog_lines = [
        (
            f"id={ing['id']} | {ing['name']} | {ing['aisle']} | "
            f"{ing['kcal_per_100g']}kcal/100g | P:{ing['protein_per_100g']}g | "
            f"G:{ing['carbs_per_100g']}g | L:{ing['fat_per_100g']}g | "
            f"prix:{ing['avg_price_per_kg'] * price_multiplier:.2f}€/kg"
        )
        for ing in allowed_ingredients
    ]
    diets_str = ", ".join(req.diets) if req.diets else "Aucun"
    favs_str = ", ".join(req.favorite_foods) if req.favorite_foods else "Aucun"
    excl_str = ", ".join(req.excluded_foods) if req.excluded_foods else "Aucune"
    slots_count = len(req.meal_slots) if req.meal_slots else 14

    return (
        "Tu es un chef cuisinier et nutritionniste expert en meal-prep français économique.\n"
        f"Génère EXACTEMENT {target_count} recettes culinaires variées, réalistes et appétissantes "
        "(cuisine française, méditerranéenne, asiatique, mexicaine, bowls, poêlées, plats mijotés).\n\n"
        "Répartition obligatoire des types de repas :\n"
        f"- {quotas_str}\n\n"
        "Contraintes utilisateur :\n"
        f"- Enseigne : {req.store} (coeff prix {price_multiplier:.2f})\n"
        f"- Budget semaine cible : {req.weekly_budget:.2f} € pour {persons} personne(s) ({slots_count} repas)\n"
        f"- Cible par repas et par personne (~{meals_per_day:.1f} repas/jour) : "
        f"~{target_kcal_per_meal:.0f} kcal et au moins {min_protein_per_meal:.0f} g de protéines\n"
        f"- Régimes stricts : {diets_str}\n"
        f"- Aliments favoris à privilégier : {favs_str}\n"
        f"- Exclusions strictes : {excl_str}\n\n"
        "Règles strictes :\n"
        "1. Utilise UNIQUEMENT les `ingredient_id` présents dans le catalogue autorisé ci-dessous.\n"
        "2. Chaque recette doit avoir un titre unique et appétissant en français, au moins 3 étapes "
        "numérotées précises, et des grammages par portion réalistes pour 1 personne.\n"
        "3. Respecte la cible calorique et protéique par repas ainsi que le budget hebdomadaire.\n\n"
        "Catalogue autorisé :\n"
        + "\n".join(catalog_lines)
    )


def call_gemini_structured(prompt: str) -> AIRecipesBatch:
    """Call Gemini with Pydantic structured output."""
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY manquante.")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AIRecipesBatch,
            temperature=0.7,
        ),
    )
    if getattr(response, "parsed", None) is not None:
        if isinstance(response.parsed, AIRecipesBatch):
            return response.parsed
        return AIRecipesBatch.model_validate(response.parsed)
    return AIRecipesBatch.model_validate_json(response.text)


# --- Deterministic Fallback Generator (24+ appetizing recipes) ---


def build_fallback_recipes(
    allowed_ingredients: List[Dict[str, Any]],
    price_multiplier: float,
    req: GenerateRecipesRequest,
) -> List[Recipe]:
    """Build target_count varied, diet-compliant, macro-calibrated recipes from SQLite catalog."""
    by_name = {ing["name"].lower(): ing for ing in allowed_ingredients}
    target_count = compute_target_recipe_count(req.meal_slots)
    include_breakfast = _has_breakfast_slot(req.meal_slots)

    def pick(preferred_names: List[str], fallback_aisle: Optional[str] = None) -> Dict[str, Any]:
        for name in preferred_names:
            for k, ing in by_name.items():
                if name.lower() in k:
                    return ing
        if fallback_aisle:
            for ing in allowed_ingredients:
                if ing["aisle"] == fallback_aisle:
                    return ing
        return allowed_ingredients[0]

    breakfast_templates = [
        ("Porridge protéiné banane & amandes", "Petit-déjeuner", ["skyr", "fromage blanc", "yaourt", "tofu soyeux"], 150, ["flocons d'avoine", "pain complet", "banane"], 60, ["banane", "fruits rouges"], 100, ["amandes", "huile"], 15),
        ("Omelette campagnarde aux champignons", "Petit-déjeuner", ["oeufs", "tofu ferme", "fromage blanc"], 180, ["pain complet", "pomme de terre"], 70, ["champignons", "épinards"], 100, ["huile d'olive", "beurre"], 10),
        ("Bowl Skyr, mangue & graines de sésame", "Petit-déjeuner", ["skyr", "yaourt", "tofu soyeux"], 200, ["flocons d'avoine", "banane"], 55, ["mangue", "pomme"], 120, ["noix de cajou", "graines de sésame"], 15),
        ("Tartines avocat, oeuf & tomates cerises", "Petit-déjeuner", ["oeufs", "houmous", "tofu ferme"], 130, ["pain complet", "patate douce"], 80, ["tomate cerise", "laitue"], 90, ["avocat", "huile d'olive"], 60),
    ]

    main_templates = [
        ("Poulet rôti provençal, riz basmati & courgettes", "Déjeuner", ["blanc de poulet", "escalope de dinde", "tofu ferme", "lentilles"], 160, ["riz basmati", "quinoa", "pomme de terre"], 80, ["courgette", "tomate"], 160, ["huile d'olive", "oignon"], 12),
        ("Wok de boeuf sauté façon asiatique & brocolis", "Dîner", ["émincé de boeuf", "steak haché", "tofu ferme", "edamame"], 150, ["riz basmati", "riz complet", "quinoa"], 80, ["brocoli", "poivron rouge"], 160, ["sauce soja", "graines de sésame", "huile de colza"], 12),
        ("Dahl crémeux de lentilles corail au lait de coco", "Dîner", ["lentilles corail", "lentilles vertes", "pois chiches"], 95, ["riz basmati", "quinoa"], 70, ["tomates concassées", "épinards"], 150, ["lait de coco", "oignon"], 70),
        ("Bowl méditerranéen poulet, feta & concombre", "Déjeuner", ["aiguillettes de poulet", "poulet", "pois chiches", "tofu"], 150, ["quinoa", "semoule", "riz complet"], 75, ["concombre", "tomate cerise"], 150, ["feta", "avocat", "huile d'olive"], 40),
        ("Pavé de saumon grillé, quinoa & épinards à l'ail", "Dîner", ["pavé de saumon", "filet de truite", "tofu ferme", "oeufs"], 145, ["quinoa", "riz basmati", "patate douce"], 75, ["épinards", "citron"], 160, ["huile d'olive", "ail"], 12),
        ("Fajitas mexicaines poulet, poivrons & haricots", "Déjeuner", ["blanc de poulet", "dinde", "haricots rouges"], 150, ["tortillas", "riz basmati", "maïs"], 80, ["poivron rouge", "oignon"], 140, ["avocat", "tomate"], 55),
        ("Spaghetti bolognaise maison au boeuf 5%", "Dîner", ["steak haché boeuf 5%", "boeuf", "lentilles vertes", "tofu"], 150, ["spaghetti", "pâtes complètes", "riz"], 85, ["coulis de tomate", "carotte"], 160, ["parmesan", "huile d'olive"], 15),
        ("Poêlée dinde, patate douce rôtie & haricots verts", "Déjeuner", ["escalope de dinde", "poulet", "tofu ferme"], 160, ["patate douce", "pomme de terre"], 220, ["haricots verts", "oignon"], 150, ["huile d'olive", "ail"], 12),
        ("Chili mexicain aux haricots rouges & maïs", "Dîner", ["haricots rouges", "steak haché", "lentilles vertes"], 160, ["riz complet", "riz basmati", "quinoa"], 75, ["tomates concassées", "poivron"], 150, ["maïs", "huile d'olive"], 60),
        ("Couscous parfumé légumes du soleil & pois chiches", "Déjeuner", ["cuisse de poulet", "poulet", "pois chiches", "tofu"], 150, ["semoule de couscous", "quinoa"], 80, ["courgette", "carotte"], 170, ["huile d'olive", "oignon"], 12),
        ("Filet de cabillaud au citron, pommes de terre & poireaux", "Dîner", ["filet de cabillaud", "colin", "tofu", "oeufs"], 170, ["pomme de terre", "patate douce"], 230, ["poireau", "carotte"], 150, ["huile d'olive", "citron"], 12),
        ("Salade niçoise express thon, oeufs & haricots verts", "Déjeuner", ["thon", "oeufs", "pois chiches"], 140, ["pomme de terre", "penne", "quinoa"], 150, ["haricots verts", "tomate"], 150, ["huile d'olive", "moutarde"], 12),
        ("Gnocchi poêlés, coulis de tomate & mozzarella fondante", "Dîner", ["mozzarella", "poulet", "tofu ferme"], 100, ["gnocchi", "pâtes complètes", "riz"], 190, ["coulis de tomate", "épinards"], 150, ["huile d'olive", "ail"], 10),
        ("Curry thaï crémeux crevettes, courgettes & riz", "Dîner", ["crevettes", "colin", "tofu ferme"], 150, ["riz basmati", "quinoa"], 80, ["courgette", "poivron vert"], 150, ["lait de coco", "gingembre"], 70),
        ("Boeuf bourguignon express, carottes & pommes de terre", "Dîner", ["boeuf à braiser", "steak haché", "lentilles vertes"], 150, ["pomme de terre", "riz"], 220, ["carotte", "champignons"], 160, ["huile de colza", "oignon"], 10),
        ("Buddha bowl tofu grillé, edamame & patate douce", "Déjeuner", ["tofu ferme", "edamame", "poulet"], 150, ["patate douce", "quinoa", "riz"], 180, ["brocoli", "carotte"], 150, ["graines de sésame", "huile de colza"], 15),
        ("Penne rigate au pesto de courgette, poulet & parmesan", "Déjeuner", ["blanc de poulet", "dinde", "pois chiches"], 150, ["penne", "pâtes complètes", "riz"], 85, ["courgette", "tomate cerise"], 150, ["parmesan", "huile d'olive"], 18),
        ("Poêlée campagnarde oeufs brouillés, lardons de dinde & légumes", "Dîner", ["oeufs", "blanc de dinde", "tofu ferme"], 160, ["pomme de terre", "pain complet"], 200, ["champignons", "poivron rouge"], 150, ["emmental", "huile d'olive"], 20),
        ("Sauté de tofu aux noix de cajou & légumes croquants", "Déjeuner", ["tofu ferme", "edamame", "poulet"], 160, ["riz basmati", "quinoa"], 75, ["brocoli", "poivron rouge"], 160, ["noix de cajou", "huile de colza"], 20),
        ("Mijoté de lentilles vertes, carottes & saucisse ou boeuf", "Dîner", ["lentilles vertes", "boeuf à braiser", "tofu"], 110, ["carotte", "pomme de terre"], 180, ["oignon", "poireau"], 100, ["huile d'olive", "bouillon"], 10),
        ("Gratin léger chou-fleur, cabillaud & béchamel allégée", "Dîner", ["filet de colin", "cabillaud", "oeufs", "tofu"], 160, ["pomme de terre", "riz"], 180, ["chou-fleur", "persil"], 180, ["emmental", "crème fraîche légère"], 25),
        ("Bowl mexicain haricots noirs/rouges, avocat & riz complet", "Déjeuner", ["haricots rouges", "poulet", "tofu"], 150, ["riz complet", "quinoa"], 75, ["tomate", "maïs"], 140, ["avocat", "citron"], 60),
        ("Poêlée méditerranéenne d'aubergines, pois chiches & feta", "Dîner", ["pois chiches", "feta", "tofu ferme"], 150, ["boulgour", "semoule", "riz"], 75, ["aubergine", "tomate"], 180, ["huile d'olive", "ail"], 12),
        ("Truite poêlée aux amandes, haricots verts & riz basmati", "Déjeuner", ["filet de truite", "saumon", "tofu", "oeufs"], 150, ["riz basmati", "quinoa"], 75, ["haricots verts", "citron"], 160, ["amandes", "huile d'olive"], 18),
    ]

    selected_templates = []
    if include_breakfast:
        b_count = min(len(breakfast_templates), max(2, target_count // 4))
        selected_templates.extend(breakfast_templates[:b_count])
    remaining_needed = target_count - len(selected_templates)
    selected_templates.extend(main_templates[:remaining_needed])

    drafts: List[AIRecipeDraft] = []
    for title, meal_type, p_names, p_g, c_names, c_g, v_names, v_g, e_names, e_g in selected_templates:
        p_ing = pick(p_names)
        c_ing = pick(c_names, "Épicerie")
        v_ing = pick(v_names, "Fruits & Légumes")
        e_ing = pick(e_names, "Épicerie")

        chosen: Dict[int, float] = {}
        for ing, g in [(p_ing, p_g), (c_ing, c_g), (v_ing, v_g), (e_ing, e_g)]:
            chosen[ing["id"]] = chosen.get(ing["id"], 0.0) + float(g)

        ing_list = [
            AIRecipeIngredient(ingredient_id=iid, grams_per_portion=grams)
            for iid, grams in chosen.items()
        ]
        if len(ing_list) < 2 and len(allowed_ingredients) >= 2:
            for extra in allowed_ingredients:
                if extra["id"] not in chosen:
                    ing_list.append(AIRecipeIngredient(ingredient_id=extra["id"], grams_per_portion=80.0))
                    break

        drafts.append(
            AIRecipeDraft(
                title=title,
                description=f"Recette savoureuse et équilibrée à base de {p_ing['name'].lower()} et {v_ing['name'].lower()}.",
                meal_type=meal_type,
                prep_time_min=15,
                cook_time_min=20 if meal_type != "Petit-déjeuner" else 8,
                ingredients=ing_list,
                steps=[
                    f"1. Préparer et peser précisément {p_ing['name']}, {c_ing['name']} et {v_ing['name']}.",
                    f"2. Cuire {c_ing['name']} selon les indications puis saisir {p_ing['name']} avec {e_ing['name']}.",
                    f"3. Incorporer {v_ing['name']}, assaisonner généreusement et laisser mijoter 8 à 10 minutes avant de répartir.",
                ],
                tags=list(req.diets) or ["meal-prep", "équilibré"],
            )
        )

    allowed_by_id = {ing["id"]: ing for ing in allowed_ingredients}
    recipes, _ = hydrate_and_validate_batch(
        AIRecipesBatch(recipes=drafts),
        allowed_by_id,
        price_multiplier,
        req,
        target_recipe_count=target_count,
        calibrate=True,
    )
    return recipes


# --- Main Entrypoint with Auto-Correction Loop ---


def generate_recipes(
    req: GenerateRecipesRequest,
    db_path: Optional[Path] = None,
    llm_fn: Optional[Callable[[str, int], AIRecipesBatch]] = None,
) -> GenerateRecipesResponse:
    """Generate >=20 validated, macro-calibrated recipes using Gemini or deterministic fallback."""
    price_multiplier = get_store_multiplier(req.store, db_path=db_path)
    if price_multiplier is None:
        raise ValueError(f"Enseigne inconnue : {req.store}")

    all_ingredients = list_ingredients(db_path=db_path)
    allowed_ingredients = filter_allowed_ingredients(
        all_ingredients, diets=req.diets, excluded_foods=req.excluded_foods
    )
    if len(allowed_ingredients) < 4:
        raise ValueError("Trop peu d'ingrédients disponibles après application des régimes et exclusions.")

    allowed_by_id = {ing["id"]: ing for ing in allowed_ingredients}
    target_count = compute_target_recipe_count(req.meal_slots)
    _, target_kcal_per_meal, min_protein_per_meal = compute_per_meal_targets(req)
    persons = req.persons or req.servings

    if llm_fn is None and not os.environ.get("GEMINI_API_KEY"):
        print(
            "[MealPrep] GEMINI_API_KEY absente : utilisation du générateur local.",
            file=sys.stderr,
            flush=True,
        )
        fallback_recipes = build_fallback_recipes(allowed_ingredients, price_multiplier, req)
        return GenerateRecipesResponse(
            store=req.store,
            price_multiplier=price_multiplier,
            servings=persons,
            persons=persons,
            weekly_budget=req.weekly_budget,
            target_recipe_count=target_count,
            target_kcal_per_meal=target_kcal_per_meal,
            min_protein_per_meal=min_protein_per_meal,
            recipes=fallback_recipes,
            attempts_used=0,
            used_fallback=True,
            fallback_reason="missing_api_key",
            validation_warnings=[
                "GEMINI_API_KEY non définie : génération déterministe locale utilisée."
            ],
        )

    base_prompt = _build_prompt(req, allowed_ingredients, price_multiplier)
    current_prompt = base_prompt
    last_errors: List[str] = []
    had_api_error = False

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            batch = (
                llm_fn(current_prompt, attempt)
                if llm_fn is not None
                else call_gemini_structured(current_prompt)
            )
            recipes, errors = hydrate_and_validate_batch(
                batch,
                allowed_by_id,
                price_multiplier,
                req,
                target_recipe_count=target_count,
                calibrate=True,
            )
            if not errors:
                return GenerateRecipesResponse(
                    store=req.store,
                    price_multiplier=price_multiplier,
                    servings=persons,
                    persons=persons,
                    weekly_budget=req.weekly_budget,
                    target_recipe_count=target_count,
                    target_kcal_per_meal=target_kcal_per_meal,
                    min_protein_per_meal=min_protein_per_meal,
                    recipes=recipes,
                    attempts_used=attempt,
                    used_fallback=False,
                    fallback_reason=None,
                    validation_warnings=[],
                )
            last_errors = errors
        except Exception as exc:
            had_api_error = True
            err_msg = f"Échec de l'appel API Gemini ({type(exc).__name__}) : {exc}"
            print(
                f"[MealPrep][Tentative {attempt}/{MAX_ATTEMPTS}] {err_msg}",
                file=sys.stderr,
                flush=True,
            )
            traceback.print_exc(file=sys.stderr)
            logger.exception("Erreur lors de l'appel API Gemini (tentative %d)", attempt)
            last_errors = [err_msg]

        error_feedback = "\n".join(f"- {e}" for e in last_errors)
        current_prompt = (
            f"{base_prompt}\n\n"
            f"ATTENTION — Ta tentative #{attempt} a échoué avec les erreurs suivantes :\n"
            f"{error_feedback}\n\n"
            "Corrige impérativement TOUTES ces erreurs dans ta nouvelle réponse."
        )

    fallback_reason = "api_error" if had_api_error else "validation_failed"
    print(
        f"[MealPrep] Fallback local activé après {MAX_ATTEMPTS} tentatives "
        f"(raison={fallback_reason}) : {'; '.join(last_errors)}",
        file=sys.stderr,
        flush=True,
    )
    fallback_recipes = build_fallback_recipes(allowed_ingredients, price_multiplier, req)
    return GenerateRecipesResponse(
        store=req.store,
        price_multiplier=price_multiplier,
        servings=persons,
        persons=persons,
        weekly_budget=req.weekly_budget,
        target_recipe_count=target_count,
        target_kcal_per_meal=target_kcal_per_meal,
        min_protein_per_meal=min_protein_per_meal,
        recipes=fallback_recipes,
        attempts_used=MAX_ATTEMPTS,
        used_fallback=True,
        fallback_reason=fallback_reason,
        validation_warnings=last_errors,
    )
