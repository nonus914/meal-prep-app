"""Gemini AI recipe generation engine with dynamic pool sizing, macro calibration, derivative exclusions, and unique recipe photos."""

from __future__ import annotations

import inspect
import logging
import os
import random
import re
import sys
import traceback
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Set, Tuple
from urllib.parse import quote_plus

import httpx
from pydantic import BaseModel, Field, field_validator, model_validator

from database import get_store_multiplier, list_ingredients

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except Exception:
    pass

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
GEMINI_MODEL = "gemini-3.5-flash-lite"

# French parent-term -> derivative substrings so excluding "porc" also removes lardons, jambon, chorizo, etc.
DERIVATIVE_MAP: Dict[str, Tuple[str, ...]] = {
    "porc": ("porc", "lardons", "jambon", "chorizo", "saucisse", "chipolatas", "bacon"),
    "poisson": ("saumon", "cabillaud", "colin", "dorade", "bar", "maquereau", "truite", "lieu", "thon", "sardines"),
    "fruits de mer": ("crevettes", "gambas", "moules", "calamar", "saint-jacques"),
    "crustaces": ("crevettes", "gambas", "moules", "calamar", "saint-jacques"),
    "lait": ("lait demi-écrémé", "yaourt", "fromage", "skyr", "crème fraîche", "beurre doux", "emmental", "comté", "mozzarella", "burrata", "parmesan", "feta", "halloumi", "chèvre", "ricotta", "mascarpone", "cottage", "brie"),
    "lactose": ("lait demi-écrémé", "yaourt", "fromage", "skyr", "crème fraîche", "beurre doux", "emmental", "comté", "mozzarella", "burrata", "parmesan", "feta", "halloumi", "chèvre", "ricotta", "mascarpone", "cottage", "brie"),
    "produits laitiers": ("lait demi-écrémé", "yaourt", "fromage", "skyr", "crème fraîche", "beurre doux", "emmental", "comté", "mozzarella", "burrata", "parmesan", "feta", "halloumi", "chèvre", "ricotta", "mascarpone", "cottage", "brie"),
    "fromage": ("fromage", "emmental", "comté", "mozzarella", "burrata", "parmesan", "feta", "halloumi", "chèvre", "ricotta", "mascarpone", "cottage", "brie"),
    "gluten": ("pâtes", "spaghetti", "penne", "tagliatelles", "nouilles soba", "semoule", "boulgour", "flocons d'avoine", "farine de blé", "pain", "tortillas", "pâte feuilletée", "pâte brisée", "gnocchi", "seitan"),
    "noix": ("amandes", "noix", "noisettes", "cacahuètes"),
    "arachides": ("cacahuètes", "beurre de cacahuète"),
    "oeuf": ("oeuf", "oeufs"),
    "oeufs": ("oeuf", "oeufs"),
    "viande": ("poulet", "dinde", "boeuf", "agneau", "veau", "canard", "porc", "lardons", "jambon", "chorizo", "saucisse", "chipolatas", "merguez"),
}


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
    favorites: List[str] = Field(default_factory=list)
    exclusions: List[str] = Field(default_factory=list)
    custom_likes: List[str] = Field(default_factory=list)
    custom_dislikes: List[str] = Field(default_factory=list)
    exclude_recipe_titles: List[str] = Field(default_factory=list)

    @field_validator(
        "diets",
        "favorite_foods",
        "excluded_foods",
        "favorites",
        "exclusions",
        "custom_likes",
        "custom_dislikes",
        "exclude_recipe_titles",
        mode="before",
    )
    @classmethod
    def _clean_str_list(cls, v: Any) -> List[str]:
        if not v:
            return []
        return [str(item).strip() for item in v if str(item).strip()]

    @model_validator(mode="after")
    def _sync_fields(self) -> "GenerateRecipesRequest":
        if self.persons is not None:
            self.servings = self.persons
        else:
            self.persons = self.servings

        # Merge aliases into favorite_foods and excluded_foods without duplicates
        fav_seen: Set[str] = set()
        merged_favs: List[str] = []
        for item in (*self.favorite_foods, *self.favorites, *self.custom_likes):
            key = item.lower()
            if key not in fav_seen:
                fav_seen.add(key)
                merged_favs.append(item)
        self.favorite_foods = merged_favs

        excl_seen: Set[str] = set()
        merged_excl: List[str] = []
        for item in (*self.excluded_foods, *self.exclusions, *self.custom_dislikes):
            key = item.lower()
            if key not in excl_seen:
                excl_seen.add(key)
                merged_excl.append(item)
        self.excluded_foods = merged_excl
        return self


# --- Gemini Structured Output Schema (no gt/lt for google-genai t_schema compatibility) ---


class AIRecipeIngredient(BaseModel):
    ingredient_id: int = Field(..., ge=1)
    grams_per_portion: float = Field(..., ge=1, le=2000)


class AIRecipeDraft(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    description: str = Field(..., min_length=5, max_length=300)
    meal_type: str = Field(..., min_length=2, max_length=40)
    image_query_en: str = Field(
        default="healthy meal prep dish",
        min_length=3,
        max_length=120,
    )
    prep_time_min: int = Field(..., ge=1, le=180)
    cook_time_min: int = Field(..., ge=0, le=240)
    ingredients: List[AIRecipeIngredient] = Field(..., min_length=2)
    steps: List[str] = Field(..., min_length=3)
    chef_tip: Optional[str] = Field(default=None, max_length=240)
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
    chef_tip: Optional[str] = None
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


# --- Filtering & Derivative Expansion ---


def expand_exclusion_terms(excluded_foods: List[str]) -> List[str]:
    """Expand excluded terms with French culinary derivatives (e.g. porc -> lardons, jambon, chorizo)."""
    expanded: Set[str] = set()
    for raw in excluded_foods:
        term = raw.strip().lower()
        if not term:
            continue
        expanded.add(term)
        for parent, derivatives in DERIVATIVE_MAP.items():
            if parent in term or term == parent:
                expanded.update(derivatives)
    return sorted(expanded)


def filter_allowed_ingredients(
    ingredients: List[Dict[str, Any]],
    diets: List[str],
    excluded_foods: List[str],
) -> List[Dict[str, Any]]:
    """Filter SQLite ingredients by optional diets and expanded excluded substrings."""
    normalized_diets = [d.strip().lower() for d in diets if d.strip()]
    normalized_exclusions = expand_exclusion_terms(excluded_foods)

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


# --- 64+ Distinct Curated Culinary Photo Bank + Optional Pexels Lookup ---

CURATED_RECIPE_PHOTOS: List[Tuple[Tuple[str, ...], str]] = [
    # Chicken & Poultry (8)
    (("poulet", "chicken", "provençal", "rôti"), "https://images.unsplash.com/photo-1598515214211-89d3c73ae83b?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "chicken", "curry", "coco"), "https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "chicken", "grill", "brocoli"), "https://images.unsplash.com/photo-1532550907401-a500c9a57435?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "dinde", "turkey", "poêlée"), "https://images.unsplash.com/photo-1604503468506-a8da13d82791?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "chicken", "teriyaki", "riz"), "https://images.unsplash.com/photo-1567620832903-9fc6debc209f?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "dinde", "patate douce"), "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "chicken", "citron", "herbes"), "https://images.unsplash.com/photo-1588166524941-3bf61a9c41db?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poulet", "canard", "duck", "magret"), "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=800&h=500&q=80"),

    # Beef, Lamb, Stew, Burger (8)
    (("boeuf", "beef", "wok", "asiatique"), "https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&w=800&h=500&q=80"),
    (("boeuf", "steak", "bavette", "grill"), "https://images.unsplash.com/photo-1546833999-b9f581a1996d?auto=format&fit=crop&w=800&h=500&q=80"),
    (("boeuf", "bourguignon", "mijoté", "stew"), "https://images.unsplash.com/photo-1534939561126-855b8675edd7?auto=format&fit=crop&w=800&h=500&q=80"),
    (("burger", "steak haché", "beef"), "https://images.unsplash.com/photo-1568901346375-23c9452c58cd?auto=format&fit=crop&w=800&h=500&q=80"),
    (("agneau", "lamb", "tajine", "couscous"), "https://images.unsplash.com/photo-1541518763669-27fef04b14ea?auto=format&fit=crop&w=800&h=500&q=80"),
    (("chili", "haricots rouges", "boeuf"), "https://images.unsplash.com/photo-1455619452474-d2be8b1e70cd?auto=format&fit=crop&w=800&h=500&q=80"),
    (("boeuf", "steak", "pommes de terre"), "https://images.unsplash.com/photo-1558030006-450675393462?auto=format&fit=crop&w=800&h=500&q=80"),
    (("veau", "blanquette", "mijoté"), "https://images.unsplash.com/photo-1574484284002-952d92456975?auto=format&fit=crop&w=800&h=500&q=80"),

    # Fish & Seafood (8)
    (("saumon", "salmon", "quinoa", "épinards"), "https://images.unsplash.com/photo-1467003909585-2f8a72700288?auto=format&fit=crop&w=800&h=500&q=80"),
    (("saumon", "salmon", "teriyaki", "bowl"), "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=800&h=500&q=80"),
    (("cabillaud", "cod", "colin", "poisson"), "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=800&h=500&q=80"),
    (("truite", "trout", "amandes", "fish"), "https://images.unsplash.com/photo-1580476262798-bddd9f4b7369?auto=format&fit=crop&w=800&h=500&q=80"),
    (("crevettes", "shrimp", "prawns", "curry"), "https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=800&h=500&q=80"),
    (("crevettes", "gambas", "nouilles", "wok"), "https://images.unsplash.com/photo-1559847844-5315695dadae?auto=format&fit=crop&w=800&h=500&q=80"),
    (("thon", "tuna", "salade", "niçoise"), "https://images.unsplash.com/photo-1546069901-5ec6a79120b0?auto=format&fit=crop&w=800&h=500&q=80"),
    (("dorade", "bar", "maquereau", "poisson"), "https://images.unsplash.com/photo-1510130387422-82bed34b37e9?auto=format&fit=crop&w=800&h=500&q=80"),

    # Pasta, Gnocchi, Risotto (8)
    (("spaghetti", "bolognaise", "pâtes", "pasta"), "https://images.unsplash.com/photo-1621996346565-e3dbc646d9a9?auto=format&fit=crop&w=800&h=500&q=80"),
    (("penne", "pesto", "pâtes", "pasta"), "https://images.unsplash.com/photo-1473093295043-cdd812d0e601?auto=format&fit=crop&w=800&h=500&q=80"),
    (("gnocchi", "tomate", "mozzarella"), "https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=800&h=500&q=80"),
    (("tagliatelles", "pâtes", "crème", "champignons"), "https://images.unsplash.com/photo-1612874742237-6526221588e3?auto=format&fit=crop&w=800&h=500&q=80"),
    (("risotto", "riz", "champignons", "parmesan"), "https://images.unsplash.com/photo-1476124369491-e7addf5db371?auto=format&fit=crop&w=800&h=500&q=80"),
    (("pâtes", "pasta", "tomate", "basilic"), "https://images.unsplash.com/photo-1563379926898-05f4575a45d8?auto=format&fit=crop&w=800&h=500&q=80"),
    (("nouilles", "soba", "noodles", "ramen"), "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=800&h=500&q=80"),
    (("lasagne", "gratin", "pâtes"), "https://images.unsplash.com/photo-1574894709920-11b28e7367e3?auto=format&fit=crop&w=800&h=500&q=80"),

    # Bowls, Salads, Mediterranean (10)
    (("bowl", "buddha", "tofu", "edamame"), "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=800&h=500&q=80"),
    (("bowl", "méditerranéen", "feta", "concombre"), "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=800&h=500&q=80"),
    (("bowl", "quinoa", "avocat", "poke"), "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=800&h=500&q=80"),
    (("salade", "salad", "poulet", "césar"), "https://images.unsplash.com/photo-1550304943-4f24f54ddde9?auto=format&fit=crop&w=800&h=500&q=80"),
    (("salade", "salad", "feta", "grecque"), "https://images.unsplash.com/photo-1540189549336-e6e99c3679fe?auto=format&fit=crop&w=800&h=500&q=80"),
    (("couscous", "semoule", "pois chiches", "légumes"), "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=800&h=500&q=80"),
    (("taboulé", "boulgour", "persil", "tomate"), "https://images.unsplash.com/photo-1505253716362-afaea1d3d1af?auto=format&fit=crop&w=800&h=500&q=80"),
    (("falafel", "houmous", "pita"), "https://images.unsplash.com/photo-1593001874117-c99c800e3eb5?auto=format&fit=crop&w=800&h=500&q=80"),
    (("aubergine", "courgette", "poêlée", "méditerranéenne"), "https://images.unsplash.com/photo-1511690656952-34342bb7c2f2?auto=format&fit=crop&w=800&h=500&q=80"),
    (("bowl", "riz", "légumes", "avocat"), "https://images.unsplash.com/photo-1543339308-43e59d6b73a6?auto=format&fit=crop&w=800&h=500&q=80"),

    # Mexican, Wraps, Tacos, Pizza (8)
    (("fajitas", "tacos", "mexicain", "poivron"), "https://images.unsplash.com/photo-1565299585323-38d6b0865b47?auto=format&fit=crop&w=800&h=500&q=80"),
    (("wrap", "tortilla", "burrito"), "https://images.unsplash.com/photo-1626700051175-6818013e1d4f?auto=format&fit=crop&w=800&h=500&q=80"),
    (("bowl", "mexicain", "haricots", "avocat"), "https://images.unsplash.com/photo-1543353071-873f17a7a088?auto=format&fit=crop&w=800&h=500&q=80"),
    (("tacos", "enchiladas", "maïs"), "https://images.unsplash.com/photo-1551504734-5ee1c4a1479b?auto=format&fit=crop&w=800&h=500&q=80"),
    (("pizza", "tomate", "mozzarella"), "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=800&h=500&q=80"),
    (("quesadilla", "tortilla", "fromage"), "https://images.unsplash.com/photo-1599974579688-8dbdd335c77f?auto=format&fit=crop&w=800&h=500&q=80"),
    (("guacamole", "avocat", "mexicain"), "https://images.unsplash.com/photo-1600891964599-f61ba0e24092?auto=format&fit=crop&w=800&h=500&q=80"),
    (("wrap", "poulet", "crudités"), "https://images.unsplash.com/photo-1529006557810-274b9b2fc783?auto=format&fit=crop&w=800&h=500&q=80"),

    # Curry, Dahl, Lentils, Tofu, Soup (8)
    (("dahl", "lentilles", "curry", "coco"), "https://images.unsplash.com/photo-1546833998-877b37c2e5c6?auto=format&fit=crop&w=800&h=500&q=80"),
    (("tofu", "noix de cajou", "wok", "sauté"), "https://images.unsplash.com/photo-1546069901-d5bfd2cbfb1f?auto=format&fit=crop&w=800&h=500&q=80"),
    (("lentilles", "mijoté", "carottes"), "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=800&h=500&q=80"),
    (("soupe", "velouté", "butternut", "potimarron"), "https://images.unsplash.com/photo-1476718406336-bb5a9690ee2a?auto=format&fit=crop&w=800&h=500&q=80"),
    (("curry", "pois chiches", "épinards"), "https://images.unsplash.com/photo-1565557623262-b51c2513a641?auto=format&fit=crop&w=800&h=500&q=80"),
    (("gratin", "chou-fleur", "légumes"), "https://images.unsplash.com/photo-1518779578993-ec3579fee39f?auto=format&fit=crop&w=800&h=500&q=80"),
    (("poêlée", "légumes", "rôtis"), "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=800&h=500&q=80"),
    (("tajine", "légumes", "épices"), "https://images.unsplash.com/photo-1534939561126-855b8675edd7?auto=format&fit=crop&w=800&h=500&q=80"),

    # Breakfast, Eggs, Pancakes, Porridge (8)
    (("porridge", "avoine", "banane", "amandes"), "https://images.unsplash.com/photo-1517673132405-a56a62b18caf?auto=format&fit=crop&w=800&h=500&q=80"),
    (("pancakes", "fruits rouges", "matin"), "https://images.unsplash.com/photo-1567620905732-2d1ec7ab7445?auto=format&fit=crop&w=800&h=500&q=80"),
    (("omelette", "oeufs", "champignons"), "https://images.unsplash.com/photo-1510693206972-df098062cb71?auto=format&fit=crop&w=800&h=500&q=80"),
    (("skyr", "yaourt", "mangue", "bowl"), "https://images.unsplash.com/photo-1511690743698-d9d85f2fbf38?auto=format&fit=crop&w=800&h=500&q=80"),
    (("tartines", "avocat", "oeuf", "toast"), "https://images.unsplash.com/photo-1525351484163-7529414344d8?auto=format&fit=crop&w=800&h=500&q=80"),
    (("oeufs", "brouillés", "campagnarde"), "https://images.unsplash.com/photo-1482049016688-2d3e1b311543?auto=format&fit=crop&w=800&h=500&q=80"),
    (("granola", "chia", "fruits"), "https://images.unsplash.com/photo-1490474418585-ba9bad8fd0ea?auto=format&fit=crop&w=800&h=500&q=80"),
    (("shakshuka", "oeufs", "tomate"), "https://images.unsplash.com/photo-1590412200988-a436970781fa?auto=format&fit=crop&w=800&h=500&q=80"),
]


def _fetch_pexels_photo(query: str, api_key: str) -> Optional[str]:
    """Fetch a single landscape food photo URL from Pexels API."""
    try:
        resp = httpx.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": 5, "orientation": "landscape"},
            headers={"Authorization": api_key},
            timeout=4.0,
        )
        if resp.status_code != 200:
            return None
        photos = resp.json().get("photos") or []
        for photo in photos:
            src = photo.get("src", {})
            url = src.get("large") or src.get("medium")
            if url:
                return str(url)
    except Exception:
        return None
    return None


def _fetch_pexels_batch(queries: List[str]) -> List[Optional[str]]:
    """Fetch Pexels photos in parallel when PEXELS_API_KEY is configured."""
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key or not queries:
        return [None] * len(queries)

    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(lambda q: _fetch_pexels_photo(q, api_key), queries))


def _resolve_unique_recipe_image(
    title: str,
    meal_type: str,
    ing_names: List[str],
    image_query_en: str,
    used_urls: Set[str],
    pexels_url: Optional[str] = None,
) -> str:
    """Pick a relevant, strictly deduplicated culinary photo URL."""
    if pexels_url and pexels_url not in used_urls:
        used_urls.add(pexels_url)
        return pexels_url

    haystack = f"{title} {image_query_en} {meal_type} {' '.join(ing_names)}".lower()

    # Score curated photos by keyword matches
    scored: List[Tuple[int, str]] = []
    for keywords, url in CURATED_RECIPE_PHOTOS:
        if url in used_urls:
            continue
        score = sum(1 for kw in keywords if kw in haystack)
        scored.append((score, url))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    for _, url in scored:
        if url not in used_urls:
            used_urls.add(url)
            return url

    # Ultimate fallback if pool ever exceeds curated count
    fallback_url = f"https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=800&h=500&q=80&sig={len(used_urls) + 1}"
    used_urls.add(fallback_url)
    return fallback_url


# --- Mathematical Macro Auto-Calibration ---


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
    """Proportionally calibrate grams per portion to hit target_kcal ±8% and min_protein."""
    if not items:
        return items

    working: List[List[Any]] = [[ing, max(5.0, float(g))] for ing, g in items]

    def totals() -> Tuple[float, float]:
        k = sum(row[0]["kcal_per_100g"] * row[1] / 100.0 for row in working)
        p = sum(row[0]["protein_per_100g"] * row[1] / 100.0 for row in working)
        return k, p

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

    curr_kcal, curr_p = totals()
    if curr_kcal > 0 and not (low_kcal <= curr_kcal <= high_kcal):
        if curr_kcal > high_kcal and min_protein > 0:
            non_prot = [r for r in working if _classify_ingredient(r[0]) != "protein"]
            non_prot_kcal = sum(r[0]["kcal_per_100g"] * r[1] / 100.0 for r in non_prot)
            excess = curr_kcal - target_kcal
            if non_prot_kcal > excess * 1.1:
                ratio_np = max(0.05, (non_prot_kcal - excess) / non_prot_kcal)
                for r in non_prot:
                    r[1] = max(5.0, r[1] * ratio_np)
            else:
                ratio = target_kcal / curr_kcal
                for r in working:
                    r[1] = max(5.0, r[1] * ratio)
        else:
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
    """Calibrate grams, compute exact macros/costs, assign unique photos, and validate constraints."""
    errors: List[str] = []
    hydrated: List[Recipe] = []
    expected_count = target_recipe_count or compute_target_recipe_count(req.meal_slots)
    _, target_kcal_per_meal, min_protein_per_meal = compute_per_meal_targets(req)
    persons = req.persons or req.servings

    if len(batch.recipes) < expected_count:
        errors.append(
            f"Le lot doit contenir au moins {expected_count} recettes (reçu : {len(batch.recipes)})."
        )

    selected_drafts = batch.recipes[:expected_count]
    pexels_urls = _fetch_pexels_batch([d.image_query_en for d in selected_drafts])
    used_image_urls: Set[str] = set()
    seen_titles: Set[str] = set()

    for idx, draft in enumerate(selected_drafts, start=1):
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
                    "inexistant ou interdit par les exclusions."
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
        image_url = _resolve_unique_recipe_image(
            title=title_clean,
            meal_type=draft.meal_type,
            ing_names=[d.name for d in ing_details],
            image_query_en=draft.image_query_en,
            used_urls=used_image_urls,
            pexels_url=pexels_urls[idx - 1],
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
                chef_tip=draft.chef_tip.strip() if draft.chef_tip and draft.chef_tip.strip() else None,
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
                "plus économiques."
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
    favs_str = ", ".join(req.favorite_foods) if req.favorite_foods else "Aucune"
    excl_str = ", ".join(req.excluded_foods) if req.excluded_foods else "Aucune"
    slots_count = len(req.meal_slots) if req.meal_slots else 14

    culinary_pool = [
        "wok sauté",
        "grillé au four",
        "mijoté en cocotte",
        "bowl complet",
        "méditerranéen",
        "asiatique",
        "mexicain / tex-mex",
        "bistro français",
        "indien aux épices",
        "provençal aux herbes",
        "street-food healthy",
        "libanais",
        "italien rustique",
    ]
    chosen_styles = ", ".join(random.sample(culinary_pool, k=min(6, len(culinary_pool))))
    seed_token = random.randint(10000, 99999)
    excluded_titles_str = (
        "; ".join(req.exclude_recipe_titles[-40:]) if req.exclude_recipe_titles else "Aucun"
    )

    return (
        "Tu es un chef cuisinier et nutritionniste expert en meal-prep français économique.\n"
        f"Génère EXACTEMENT {target_count} recettes culinaires variées, réalistes et appétissantes "
        f"(inspiration aléatoire #{seed_token} — privilégie ces styles : {chosen_styles}).\n\n"
        "Répartition obligatoire des types de repas :\n"
        f"- {quotas_str}\n\n"
        "Contraintes utilisateur :\n"
        f"- Enseigne : {req.store} (coeff prix {price_multiplier:.2f})\n"
        f"- Budget semaine cible : {req.weekly_budget:.2f} € pour {persons} personne(s) ({slots_count} repas)\n"
        f"- Cible par repas et par personne (~{meals_per_day:.1f} repas/jour) : "
        f"~{target_kcal_per_meal:.0f} kcal et au moins {min_protein_per_meal:.0f} g de protéines\n"
        f"- Envies / aliments favoris à privilégier : {favs_str}\n"
        f"- Exclusions strictes (inclure TOUS les dérivés, ex. 'porc' exclut lardons, jambon, chorizo) : {excl_str}\n"
        f"- Titres INTERDITS (déjà vus, ne propose aucune recette identique ou trop proche) : {excluded_titles_str}\n\n"
        "Règles strictes :\n"
        "1. Utilise UNIQUEMENT les `ingredient_id` présents dans le catalogue autorisé ci-dessous.\n"
        "2. Chaque recette doit avoir un titre unique en français, un champ `image_query_en` "
        "(courte description photo en anglais du plat exact, ex: 'grilled salmon avocado rice bowl'), "
        "et des grammages réalistes pour 1 personne.\n"
        "3. Respecte la cible calorique et protéique par repas ainsi que le budget hebdomadaire.\n"
        "4. INSTRUCTIONS ULTRA-DÉTAILLÉES OBLIGATOIRES : rédige entre 5 et 8 étapes très concrètes "
        "(2 à 3 phrases claires par étape) couvrant :\n"
        "   - Mise en place précise : découpe exacte de chaque ingrédient (ex. 'en dés de 2 cm', 'en fines lamelles', 'émincé finement') et préchauffage du four avec température exacte (ex. '200°C chaleur tournante') si nécessaire.\n"
        "   - Matières grasses, assaisonnements et épices explicites : quantités exactes à chaque étape (ex. '1 c. à soupe d'huile d'olive', '1 c. à café de paprika fumé', '1/2 c. à café d'ail en poudre', '1 pincée de sel et 3 tours de moulin à poivre', '1 c. à soupe de sauce soja').\n"
        "   - Maîtrise des cuissons : précise toujours le niveau de feu (feu vif, feu moyen, feu doux), le temps exact en minutes, et un repère visuel ou sensoriel (ex. 'saisir 3 min par face jusqu'à coloration dorée', 'mijoter 8 min à feu doux jusqu'à ce que la sauce nappe la cuillère').\n"
        "   - Finition & dressage : assemblage, rectification de l'assaisonnement et conseil de conservation.\n"
        "   - Remplis aussi `chef_tip` avec 1 astuce courte de cuisson ou de conservation.\n\n"
        "Catalogue autorisé :\n"
        + "\n".join(catalog_lines)
    )


def call_gemini_structured(
    prompt: str,
    schema: Any = AIRecipesBatch,
    temperature: float = 0.95,
) -> Any:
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
            response_schema=schema,
            temperature=temperature,
        ),
    )
    if getattr(response, "parsed", None) is not None:
        if isinstance(response.parsed, schema):
            return response.parsed
        return schema.model_validate(response.parsed)
    return schema.model_validate_json(response.text)


# --- Deterministic Fallback Generator (24+ distinct recipes & queries) ---


def build_fallback_recipes(
    allowed_ingredients: List[Dict[str, Any]],
    price_multiplier: float,
    req: GenerateRecipesRequest,
) -> List[Recipe]:
    """Build target_count varied, macro-calibrated recipes with unique image_query_en values."""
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
        ("Porridge protéiné banane & amandes", "Petit-déjeuner", "oatmeal porridge banana almonds bowl", ["skyr", "fromage blanc", "yaourt", "tofu soyeux"], 150, ["flocons d'avoine", "pain complet", "banane"], 60, ["banane", "fruits rouges"], 100, ["amandes", "huile"], 15),
        ("Omelette campagnarde aux champignons", "Petit-déjeuner", "mushroom omelette breakfast plate", ["oeufs", "tofu ferme", "fromage blanc"], 180, ["pain complet", "pomme de terre"], 70, ["champignons", "épinards"], 100, ["huile d'olive", "beurre"], 10),
        ("Bowl Skyr, mangue & graines de sésame", "Petit-déjeuner", "yogurt mango smoothie bowl", ["skyr", "yaourt", "tofu soyeux"], 200, ["flocons d'avoine", "banane"], 55, ["mangue", "pomme"], 120, ["noix de cajou", "graines de sésame"], 15),
        ("Tartines avocat, oeuf & tomates cerises", "Petit-déjeuner", "avocado toast poached egg cherry tomatoes", ["oeufs", "houmous", "tofu ferme"], 130, ["pain complet", "patate douce"], 80, ["tomate cerise", "laitue"], 90, ["avocat", "huile d'olive"], 60),
    ]

    main_templates = [
        ("Poulet rôti provençal, riz basmati & courgettes", "Déjeuner", "roast chicken herbs basmati rice zucchini", ["blanc de poulet", "escalope de dinde", "tofu ferme", "lentilles"], 160, ["riz basmati", "quinoa", "pomme de terre"], 80, ["courgette", "tomate"], 160, ["huile d'olive", "oignon"], 12),
        ("Wok de boeuf sauté façon asiatique & brocolis", "Dîner", "asian beef broccoli stir fry wok", ["émincé de boeuf", "steak haché", "tofu ferme", "edamame"], 150, ["riz basmati", "riz complet", "quinoa"], 80, ["brocoli", "poivron rouge"], 160, ["sauce soja", "graines de sésame", "huile de colza"], 12),
        ("Dahl crémeux de lentilles corail au lait de coco", "Dîner", "red lentil coconut curry dahl bowl", ["lentilles corail", "lentilles vertes", "pois chiches"], 95, ["riz basmati", "quinoa"], 70, ["tomates concassées", "épinards"], 150, ["lait de coco", "oignon"], 70),
        ("Bowl méditerranéen poulet, feta & concombre", "Déjeuner", "mediterranean chicken feta cucumber quinoa bowl", ["aiguillettes de poulet", "poulet", "pois chiches", "tofu"], 150, ["quinoa", "semoule", "riz complet"], 75, ["concombre", "tomate cerise"], 150, ["feta", "avocat", "huile d'olive"], 40),
        ("Pavé de saumon grillé, quinoa & épinards à l'ail", "Dîner", "grilled salmon fillet quinoa spinach", ["pavé de saumon", "filet de truite", "tofu ferme", "oeufs"], 145, ["quinoa", "riz basmati", "patate douce"], 75, ["épinards", "citron"], 160, ["huile d'olive", "ail"], 12),
        ("Fajitas mexicaines poulet, poivrons & haricots", "Déjeuner", "mexican chicken fajitas bell peppers", ["blanc de poulet", "dinde", "haricots rouges"], 150, ["tortillas", "riz basmati", "maïs"], 80, ["poivron rouge", "oignon"], 140, ["avocat", "tomate"], 55),
        ("Spaghetti bolognaise maison au boeuf 5%", "Dîner", "spaghetti bolognese beef tomato sauce", ["steak haché boeuf 5%", "boeuf", "lentilles vertes", "tofu"], 150, ["spaghetti", "pâtes complètes", "riz"], 85, ["coulis de tomate", "carotte"], 160, ["parmesan", "huile d'olive"], 15),
        ("Poêlée dinde, patate douce rôtie & haricots verts", "Déjeuner", "roasted sweet potato turkey green beans", ["escalope de dinde", "poulet", "tofu ferme"], 160, ["patate douce", "pomme de terre"], 220, ["haricots verts", "oignon"], 150, ["huile d'olive", "ail"], 12),
        ("Chili mexicain aux haricots rouges & maïs", "Dîner", "mexican chili con carne kidney beans corn", ["haricots rouges", "steak haché", "lentilles vertes"], 160, ["riz complet", "riz basmati", "quinoa"], 75, ["tomates concassées", "poivron"], 150, ["maïs", "huile d'olive"], 60),
        ("Couscous parfumé légumes du soleil & pois chiches", "Déjeuner", "moroccan couscous chickpeas roasted vegetables", ["cuisse de poulet", "poulet", "pois chiches", "tofu"], 150, ["semoule de couscous", "quinoa"], 80, ["courgette", "carotte"], 170, ["huile d'olive", "oignon"], 12),
        ("Filet de cabillaud au citron, pommes de terre & poireaux", "Dîner", "baked cod fillet lemon potatoes leeks", ["filet de cabillaud", "colin", "tofu", "oeufs"], 170, ["pomme de terre", "patate douce"], 230, ["poireau", "carotte"], 150, ["huile d'olive", "citron"], 12),
        ("Salade niçoise express thon, oeufs & haricots verts", "Déjeuner", "tuna nicoise salad eggs green beans", ["thon", "oeufs", "pois chiches"], 140, ["pomme de terre", "penne", "quinoa"], 150, ["haricots verts", "tomate"], 150, ["huile d'olive", "moutarde"], 12),
        ("Gnocchi poêlés, coulis de tomate & mozzarella fondante", "Dîner", "pan fried gnocchi tomato mozzarella basil", ["mozzarella", "poulet", "tofu ferme"], 100, ["gnocchi", "pâtes complètes", "riz"], 190, ["coulis de tomate", "épinards"], 150, ["huile d'olive", "ail"], 10),
        ("Curry thaï crémeux crevettes, courgettes & riz", "Dîner", "thai shrimp coconut curry zucchini rice", ["crevettes", "colin", "tofu ferme"], 150, ["riz basmati", "quinoa"], 80, ["courgette", "poivron vert"], 150, ["lait de coco", "gingembre"], 70),
        ("Boeuf bourguignon express, carottes & pommes de terre", "Dîner", "french beef stew carrots potatoes", ["boeuf à braiser", "steak haché", "lentilles vertes"], 150, ["pomme de terre", "riz"], 220, ["carotte", "champignons"], 160, ["huile de colza", "oignon"], 10),
        ("Buddha bowl tofu grillé, edamame & patate douce", "Déjeuner", "vegan buddha bowl tofu edamame sweet potato", ["tofu ferme", "edamame", "poulet"], 150, ["patate douce", "quinoa", "riz"], 180, ["brocoli", "carotte"], 150, ["graines de sésame", "huile de colza"], 15),
        ("Penne rigate au pesto de courgette, poulet & parmesan", "Déjeuner", "penne pasta pesto chicken parmesan", ["blanc de poulet", "dinde", "pois chiches"], 150, ["penne", "pâtes complètes", "riz"], 85, ["courgette", "tomate cerise"], 150, ["parmesan", "huile d'olive"], 18),
        ("Poêlée campagnarde oeufs brouillés & légumes", "Dîner", "scrambled eggs potatoes mushrooms skillet", ["oeufs", "blanc de dinde", "tofu ferme"], 160, ["pomme de terre", "pain complet"], 200, ["champignons", "poivron rouge"], 150, ["emmental", "huile d'olive"], 20),
        ("Sauté de tofu aux noix de cajou & légumes croquants", "Déjeuner", "cashew tofu vegetable stir fry", ["tofu ferme", "edamame", "poulet"], 160, ["riz basmati", "quinoa"], 75, ["brocoli", "poivron rouge"], 160, ["noix de cajou", "huile de colza"], 20),
        ("Mijoté de lentilles vertes, carottes & oignons", "Dîner", "green lentils stew carrots onions", ["lentilles vertes", "boeuf à braiser", "tofu"], 110, ["carotte", "pomme de terre"], 180, ["oignon", "poireau"], 100, ["huile d'olive", "bouillon"], 10),
        ("Gratin léger chou-fleur, cabillaud & béchamel allégée", "Dîner", "cauliflower fish gratin baked dish", ["filet de colin", "cabillaud", "oeufs", "tofu"], 160, ["pomme de terre", "riz"], 180, ["chou-fleur", "persil"], 180, ["emmental", "crème fraîche légère"], 25),
        ("Bowl mexicain haricots rouges, avocat & riz complet", "Déjeuner", "mexican burrito bowl black beans avocado rice", ["haricots rouges", "poulet", "tofu"], 150, ["riz complet", "quinoa"], 75, ["tomate", "maïs"], 140, ["avocat", "citron"], 60),
        ("Poêlée méditerranéenne d'aubergines, pois chiches & feta", "Dîner", "roasted eggplant chickpeas feta mediterranean", ["blanc de poulet", "tofu ferme", "pois chiches"], 150, ["boulgour", "semoule", "riz"], 75, ["aubergine", "tomate"], 180, ["feta", "huile d'olive"], 30),
        ("Truite poêlée aux amandes, haricots verts & riz basmati", "Déjeuner", "pan seared trout almonds green beans", ["filet de truite", "saumon", "tofu", "oeufs"], 150, ["riz basmati", "quinoa"], 75, ["haricots verts", "citron"], 160, ["amandes", "huile d'olive"], 18),
    ]

    excluded_titles = {t.strip().lower() for t in req.exclude_recipe_titles if t.strip()}
    fresh_main = [t for t in main_templates if t[0].lower() not in excluded_titles]
    random.shuffle(fresh_main)

    selected_templates = []
    if include_breakfast:
        fresh_b = [t for t in breakfast_templates if t[0].lower() not in excluded_titles]
        random.shuffle(fresh_b)
        b_pool = fresh_b if fresh_b else breakfast_templates
        b_count = min(len(b_pool), max(2, target_count // 4))
        selected_templates.extend(b_pool[:b_count])

    remaining_needed = target_count - len(selected_templates)
    selected_templates.extend(fresh_main[:remaining_needed])

    # If excluded_titles left fewer templates than needed, synthesize fresh style variants
    style_variants = ["façon bistro", "aux épices douces", "express au wok", "grillé au four", "saveurs du sud"]
    variant_idx = 0
    while len(selected_templates) < target_count:
        base = main_templates[variant_idx % len(main_templates)]
        suffix = style_variants[variant_idx % len(style_variants)]
        new_title = f"{base[0]} ({suffix})"
        if new_title.lower() not in excluded_titles and all(t[0].lower() != new_title.lower() for t in selected_templates):
            selected_templates.append((new_title, *base[1:]))
        variant_idx += 1
        if variant_idx > 100:
            break

    drafts: List[AIRecipeDraft] = []
    for title, meal_type, img_q, p_names, p_g, c_names, c_g, v_names, v_g, e_names, e_g in selected_templates:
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
                image_query_en=img_q,
                prep_time_min=15,
                cook_time_min=20 if meal_type != "Petit-déjeuner" else 8,
                ingredients=ing_list,
                steps=[
                    f"1. Mise en place : rincez et découpez {p_ing['name']} en dés réguliers de 2 cm, puis taillez {v_ing['name']} en fines lamelles uniformes.",
                    f"2. Cuisson du féculent : portez une casserole d'eau salée à ébullition et faites cuire {c_ing['name']} à feu moyen pendant le temps indiqué, jusqu'à une texture fondante mais encore ferme, puis égouttez.",
                    f"3. Saisie : faites chauffer 1 c. à soupe d'huile dans une grande poêle à feu vif. Saisissez {p_ing['name']} pendant 4 à 5 minutes en remuant jusqu'à belle coloration dorée sur toutes les faces.",
                    f"4. Assemblage et mijotage : baissez à feu moyen, ajoutez {v_ing['name']} et {e_ing['name']}, salez avec 1 pincée de sel et 3 tours de moulin à poivre, puis laissez cuire 7 minutes à couvert en remuant à mi-cuisson.",
                    f"5. Finition : incorporez {c_ing['name']} dans la poêle hors du feu, mélangez délicatement pour enrober chaque ingrédient et servez chaud.",
                ],
                chef_tip="Se conserve jusqu'à 3 jours au réfrigérateur dans une boîte hermétique ; réchauffez 2 min à la poêle avec 1 c. à soupe d'eau.",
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
    """Generate >=20 validated, macro-calibrated recipes with unique images."""
    price_multiplier = get_store_multiplier(req.store, db_path=db_path)
    if price_multiplier is None:
        raise ValueError(f"Enseigne inconnue : {req.store}")

    all_ingredients = list_ingredients(db_path=db_path)
    allowed_ingredients = filter_allowed_ingredients(
        all_ingredients, diets=req.diets, excluded_foods=req.excluded_foods
    )
    if len(allowed_ingredients) < 4:
        raise ValueError("Trop peu d'ingrédients disponibles après application des exclusions.")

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


# --- "Mon Frigo" Feature (Pantry / Fridge Recipe Generator) ---


class FridgeItemInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    quantity: Optional[str] = Field(default=None, max_length=50)


class FridgeRecipesRequest(BaseModel):
    items: List[FridgeItemInput] = Field(..., min_length=1)
    persons: int = Field(default=1, ge=1, le=12)
    strict_mode: bool = Field(default=True)
    flavor_profile: Literal["sale", "sucre", "neutre"] = Field(default="neutre")
    exclusions: List[str] = Field(default_factory=list)
    max_prep_minutes: Optional[int] = Field(default=None, ge=5, le=180)
    exclude_recipe_titles: List[str] = Field(default_factory=list)

    @field_validator("exclusions", "exclude_recipe_titles", mode="before")
    @classmethod
    def _clean_fridge_list(cls, v: Any) -> List[str]:
        if not v:
            return []
        return [str(item).strip() for item in v if str(item).strip()]


class AIFridgeIngredient(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    grams_per_portion: float = Field(..., ge=1, le=2000)
    is_missing: bool = Field(default=False)


class AIFridgeRecipeDraft(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    description: str = Field(..., min_length=5, max_length=300)
    meal_type: str = Field(default="Plat", min_length=2, max_length=40)
    image_query_en: str = Field(default="homemade healthy meal", min_length=3, max_length=120)
    prep_time_min: int = Field(..., ge=1, le=180)
    cook_time_min: int = Field(..., ge=0, le=240)
    ingredients: List[AIFridgeIngredient] = Field(..., min_length=2)
    steps: List[str] = Field(..., min_length=3)
    chef_tip: Optional[str] = Field(default=None, max_length=240)
    tags: List[str] = Field(default_factory=list)


class AIFridgeRecipesBatch(BaseModel):
    recipes: List[AIFridgeRecipeDraft]


class FridgeRecipe(Recipe):
    missing_ingredients: List[str] = Field(default_factory=list)
    is_100_percent_fridge: bool = True


class FridgeRecipesResponse(BaseModel):
    persons: int
    strict_mode: bool
    flavor_profile: Literal["sale", "sucre", "neutre"] = "neutre"
    recipes: List[FridgeRecipe]
    attempts_used: int = 0
    used_fallback: bool
    fallback_reason: Optional[str] = None


STRICT_PANTRY_WHITELIST_SAVORY: Tuple[str, ...] = (
    "eau",
    "sel",
    "poivre",
    "huile",
    "huile d'olive",
)
STRICT_PANTRY_WHITELIST_SWEET: Tuple[str, ...] = (
    "eau",
    "sel",
)


def _normalize_food_name(name: str) -> str:
    """Normalize food name (lowercase, no accents, collapsed spaces, basic plural trim)."""
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9'\s]", " ", text)
    words = []
    for w in text.split():
        if len(w) > 3 and w.endswith(("s", "x")):
            w = w[:-1]
        words.append(w)
    return " ".join(words).strip()


def _get_strict_whitelist(flavor_profile: str) -> Tuple[str, ...]:
    if flavor_profile == "sucre":
        return STRICT_PANTRY_WHITELIST_SWEET
    return STRICT_PANTRY_WHITELIST_SAVORY


def _is_ingredient_allowed_strict(
    candidate_name: str,
    allowed_normalized: List[str],
) -> bool:
    cand = _normalize_food_name(candidate_name)
    if not cand:
        return False
    for allowed in allowed_normalized:
        if not allowed:
            continue
        if cand == allowed or cand in allowed or allowed in cand:
            return True
    return False


def _find_strict_intruders(
    batch: AIFridgeRecipesBatch,
    req: FridgeRecipesRequest,
) -> List[str]:
    """Return any ingredient names that violate strict_mode (not in items + whitelist)."""
    whitelist = _get_strict_whitelist(req.flavor_profile)
    allowed_normalized = [
        _normalize_food_name(item.name) for item in req.items if item.name.strip()
    ] + [_normalize_food_name(w) for w in whitelist]

    intruders: List[str] = []
    seen: Set[str] = set()
    for draft in batch.recipes[:4]:
        for ing in draft.ingredients:
            name_clean = ing.name.strip()
            if ing.is_missing or not _is_ingredient_allowed_strict(name_clean, allowed_normalized):
                key = name_clean.lower()
                if key not in seen:
                    seen.add(key)
                    intruders.append(name_clean)
    return intruders


def _match_ciqual_ingredient(
    name: str, all_ingredients: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    q = name.strip().lower()
    if not q:
        return None
    for ing in all_ingredients:
        if ing["name"].lower() == q:
            return ing
    for ing in all_ingredients:
        if q in ing["name"].lower() or ing["name"].lower() in q:
            return ing
    return None


def _hydrate_fridge_batch(
    batch: AIFridgeRecipesBatch,
    all_ingredients: List[Dict[str, Any]],
    req: FridgeRecipesRequest,
) -> List[FridgeRecipe]:
    pexels_urls = _fetch_pexels_batch([d.image_query_en for d in batch.recipes[:4]])
    used_urls: Set[str] = set()
    hydrated: List[FridgeRecipe] = []
    fridge_names_lower = [item.name.strip().lower() for item in req.items]

    for idx, draft in enumerate(batch.recipes[:4], start=1):
        ing_details: List[RecipeIngredientDetail] = []
        missing_list: List[str] = []
        kcal_sum = 0.0
        prot_sum = 0.0
        carbs_sum = 0.0
        fat_sum = 0.0
        cost_portion_sum = 0.0

        for item in draft.ingredients:
            matched = _match_ciqual_ingredient(item.name, all_ingredients)
            grams = round(float(item.grams_per_portion), 1)
            factor = grams / 100.0
            if matched is not None:
                kcal = round(matched["kcal_per_100g"] * factor, 1)
                prot = round(matched["protein_per_100g"] * factor, 1)
                carbs = round(matched["carbs_per_100g"] * factor, 1)
                fat = round(matched["fat_per_100g"] * factor, 1)
                cost_p = round((grams / 1000.0) * matched["avg_price_per_kg"], 2)
                ing_id = matched["id"]
                aisle = matched["aisle"]
                img_url = matched.get("image_url") or ""
            else:
                kcal = round(120.0 * factor, 1)
                prot = round(6.0 * factor, 1)
                carbs = round(12.0 * factor, 1)
                fat = round(4.0 * factor, 1)
                cost_p = round((grams / 1000.0) * 5.0, 2)
                ing_id = 10000 + idx * 10 + len(ing_details)
                aisle = "Frigo"
                img_url = ""

            kcal_sum += kcal
            prot_sum += prot
            carbs_sum += carbs
            fat_sum += fat
            cost_portion_sum += cost_p

            if item.is_missing and not any(fn in item.name.lower() or item.name.lower() in fn for fn in fridge_names_lower):
                missing_list.append(item.name.strip())

            ing_details.append(
                RecipeIngredientDetail(
                    ingredient_id=ing_id,
                    name=item.name.strip(),
                    aisle=aisle,
                    image_url=img_url,
                    grams_per_portion=grams,
                    total_grams=round(grams * req.persons, 1),
                    kcal=kcal,
                    protein=prot,
                    carbs=carbs,
                    fat=fat,
                    cost_per_portion=cost_p,
                    total_cost=round(cost_p * req.persons, 2),
                )
            )

        if req.strict_mode:
            missing_list = []

        youtube_url, google_images_url = _build_search_urls(draft.title)
        image_url = _resolve_unique_recipe_image(
            title=draft.title,
            meal_type=draft.meal_type,
            ing_names=[d.name for d in ing_details],
            image_query_en=draft.image_query_en,
            used_urls=used_urls,
            pexels_url=pexels_urls[idx - 1],
        )

        hydrated.append(
            FridgeRecipe(
                id=f"fridge-{idx}",
                title=draft.title.strip(),
                description=draft.description.strip(),
                meal_type=draft.meal_type.strip(),
                prep_time_min=draft.prep_time_min,
                cook_time_min=draft.cook_time_min,
                servings=req.persons,
                persons=req.persons,
                ingredients=ing_details,
                steps=[s.strip() for s in draft.steps if s.strip()],
                chef_tip=draft.chef_tip.strip() if draft.chef_tip and draft.chef_tip.strip() else None,
                tags=draft.tags,
                kcal_per_portion=round(kcal_sum, 1),
                protein_per_portion=round(prot_sum, 1),
                carbs_per_portion=round(carbs_sum, 1),
                fat_per_portion=round(fat_sum, 1),
                cost_per_portion=round(cost_portion_sum, 2),
                total_cost=round(cost_portion_sum * req.persons, 2),
                image_url=image_url,
                youtube_url=youtube_url,
                google_images_url=google_images_url,
                missing_ingredients=missing_list,
                is_100_percent_fridge=len(missing_list) == 0,
            )
        )

    return hydrated


def _build_fridge_fallback(req: FridgeRecipesRequest) -> AIFridgeRecipesBatch:
    item_names = [i.name.strip() for i in req.items if i.name.strip()]
    first = item_names[0]
    second = item_names[1] if len(item_names) > 1 else None
    third = item_names[2] if len(item_names) > 2 else None

    excluded = {t.strip().lower() for t in req.exclude_recipe_titles if t.strip()}
    prep_cap = req.max_prep_minutes or 20
    is_sweet = req.flavor_profile == "sucre"

    def _make_ing_list(extra_missing: Optional[str] = None) -> List[AIFridgeIngredient]:
        ings = [AIFridgeIngredient(name=first, grams_per_portion=150.0, is_missing=False)]
        if second:
            ings.append(AIFridgeIngredient(name=second, grams_per_portion=120.0, is_missing=False))
        else:
            # Ensure >= 2 ingredients using only allowed whitelist basics in strict_mode
            basic = "Eau" if is_sweet else "Huile d'olive"
            ings.append(AIFridgeIngredient(name=basic, grams_per_portion=15.0, is_missing=False))
        if third:
            ings.append(AIFridgeIngredient(name=third, grams_per_portion=80.0, is_missing=False))
        if extra_missing and not req.strict_mode:
            ings.append(AIFridgeIngredient(name=extra_missing, grams_per_portion=30.0, is_missing=True))
        return ings

    pair_label = f"{first.lower()} & {second.lower()}" if second else first.lower()

    if is_sweet:
        candidates = [
            (
                f"Compotée douce {pair_label}",
                "Préparation sucrée légère réalisée uniquement avec vos ingrédients.",
                "Goûter",
                "sweet fruit dessert bowl homemade",
                min(10, prep_cap),
                12,
                None,
                [
                    f"1. Préparer et couper {first}{' et ' + second if second else ''} en morceaux.",
                    "2. Faire revenir à feu doux avec un trait d'eau et une pincée de sel.",
                    "3. Laisser tiédir et servir dans un bol.",
                ],
            ),
            (
                f"Bowl sucré {pair_label}",
                "Assiette gourmande et fraîche prête en quelques minutes.",
                "Petit-déjeuner",
                "sweet breakfast fruit yogurt bowl",
                min(8, prep_cap),
                0,
                "Amandes entières",
                [
                    f"1. Disposer {first}{' avec ' + second if second else ''} dans un bol.",
                    "2. Mélanger délicatement pour harmoniser les textures.",
                    "3. Servir frais immédiatement.",
                ],
            ),
            (
                f"Moelleux minute {pair_label}",
                "Douceur chaude passée rapidement à la poêle ou au four.",
                "Dessert",
                "warm sweet baked fruit dessert",
                min(12, prep_cap),
                15,
                "Miel liquide",
                [
                    f"1. Préparer {first}{' et ' + second if second else ''} en dés réguliers.",
                    "2. Cuire doucement à couvert avec un fond d'eau pendant 12 minutes.",
                    "3. Dresser tiède et déguster.",
                ],
            ),
            (
                f"Mousse ou verrine {pair_label}",
                "Dessert frais et léger monté en verrine.",
                "Dessert",
                "dessert parfait glass sweet treat",
                min(10, prep_cap),
                5,
                "Cannelle moulue",
                [
                    f"1. Travailler {first}{' avec ' + second if second else ''} jusqu'à obtenir une texture souple.",
                    "2. Répartir dans des verrines avec une pointe de sel pour relever la douceur.",
                    "3. Laisser reposer 10 minutes au frais avant de servir.",
                ],
            ),
        ]
    else:
        candidates = [
            (
                f"Poêlée rapide {pair_label}",
                "Poêlée savoureuse préparée directement avec les ingrédients de votre frigo.",
                "Déjeuner",
                "healthy skillet pan fry vegetables protein",
                min(12, prep_cap),
                15,
                None,
                [
                    f"1. Préparer et couper {first}{' et ' + second if second else ''} en morceaux réguliers.",
                    "2. Saisir à feu vif dans un filet d'huile d'olive avec sel et poivre.",
                    "3. Laisser mijoter quelques minutes jusqu'à cuisson parfaite puis servir chaud.",
                ],
            ),
            (
                f"Bowl salé {pair_label}",
                "Assiette complète et équilibrée prête en quelques minutes.",
                "Dîner",
                "healthy colorful savory bowl",
                min(10, prep_cap),
                12,
                "Persil frais",
                [
                    f"1. Cuire {first}{' et ' + second if second else ''} séparément à feu moyen.",
                    "2. Assaisonner d'un filet d'huile d'olive, de sel et de poivre.",
                    "3. Dresser harmonieusement dans un grand bol.",
                ],
            ),
            (
                f"Rôti au four {pair_label}",
                "Préparation dorée au four simple et parfumée.",
                "Dîner",
                "roasted oven baked savory dish",
                min(15, prep_cap),
                20,
                "Emmental râpé",
                [
                    f"1. Disposer {first}{' et ' + second if second else ''} dans un plat allant au four.",
                    "2. Arroser d'huile d'olive, saler et poivrer.",
                    "3. Enfourner 20 minutes à 190°C et servir chaud.",
                ],
            ),
            (
                f"Sauté minute {pair_label}",
                "Sauté vif et généreux prêt en un clin d'oeil.",
                "Déjeuner",
                "quick savory stir fry skillet",
                min(10, prep_cap),
                10,
                "Graines de sésame",
                [
                    f"1. Émincer finement {first}{' et ' + second if second else ''}.",
                    "2. Faire sauter à feu vif avec un peu d'huile, sel et poivre pendant 8 minutes.",
                    "3. Servir aussitôt.",
                ],
            ),
        ]

    def _expand_steps(base_steps: List[str]) -> List[str]:
        if len(base_steps) >= 5:
            return base_steps
        extra_4 = (
            "4. Goûtez en fin de cuisson, rectifiez avec une minuscule pincée de sel si nécessaire pour relever la douceur naturelle et coupez le feu."
            if is_sweet
            else "4. Baissez à feu doux 2 minutes pour laisser les saveurs se mêler, goûtez et rectifiez uniquement en sel et poivre."
        )
        extra_5 = (
            "5. Dressez dans des bols ou assiettes creuses, laissez tiédir 2 minutes et dégustez aussitôt."
            if is_sweet
            else "5. Dressez immédiatement dans des assiettes chaudes et servez sans attendre."
        )
        return [*base_steps, extra_4, extra_5]

    drafts: List[AIFridgeRecipeDraft] = []
    suffixes = ["maison", "du chef", "minute", "express"]
    for idx, (title, desc, mtype, img_q, p_min, c_min, missing_name, steps) in enumerate(candidates):
        final_title = title
        if final_title.lower() in excluded:
            final_title = f"{title} ({suffixes[idx % len(suffixes)]})"

        drafts.append(
            AIFridgeRecipeDraft(
                title=final_title,
                description=desc,
                meal_type=mtype,
                image_query_en=img_q,
                prep_time_min=p_min,
                cook_time_min=c_min,
                ingredients=_make_ing_list(missing_name),
                steps=_expand_steps(steps),
                chef_tip="Conservez les restes au réfrigérateur dans un contenant hermétique jusqu'à 48 heures.",
                tags=["frigo", req.flavor_profile],
            )
        )
    return AIFridgeRecipesBatch(recipes=drafts)


def generate_fridge_recipes(
    req: FridgeRecipesRequest,
    db_path: Optional[Path] = None,
    llm_fn: Optional[Callable[..., AIFridgeRecipesBatch]] = None,
) -> FridgeRecipesResponse:
    """Generate 4 varied recipes from the user's current fridge contents with strict whitelist validation."""
    all_ingredients = list_ingredients(db_path=db_path)
    items_str = ", ".join(
        f"{i.name} ({i.quantity})" if i.quantity else i.name for i in req.items
    )
    excl_expanded = expand_exclusion_terms(req.exclusions)
    excl_str = ", ".join(excl_expanded) if excl_expanded else "Aucune"
    excl_titles_str = (
        "; ".join(req.exclude_recipe_titles[-30:]) if req.exclude_recipe_titles else "Aucun"
    )

    whitelist = _get_strict_whitelist(req.flavor_profile)
    whitelist_str = ", ".join(whitelist)

    if req.strict_mode:
        mode_rule = (
            f"Mode STRICT 100% FRIGO : tu as l'INTERDICTION ABSOLUE d'utiliser tout ingrédient hors "
            f"de la liste fournie et de cette liste blanche minuscule : [{whitelist_str}]. "
            "N'ajoute JAMAIS oignon, ail, oeuf, beurre, lait, farine, sucre, crème, fromage, épices, sauces ou herbes "
            "s'ils ne figurent pas explicitement dans les ingrédients disponibles (ni dans la liste d'ingrédients, ni dans le texte des étapes). "
            "Mets `is_missing=false` sur tous les ingrédients."
        )
    else:
        mode_rule = (
            "Mode SOUPLE : tu peux ajouter 1 à 2 ingrédients courants manquants maximum (`is_missing=true`), "
            "en précisant leurs quantités exactes dans les étapes."
        )

    if req.flavor_profile == "sale":
        flavor_rule = "Profil SALÉ : propose UNIQUEMENT des plats salés."
    elif req.flavor_profile == "sucre":
        flavor_rule = (
            "Profil SUCRÉ : propose UNIQUEMENT des desserts, goûters ou recettes sucrées. "
            "N'utilise NI huile d'olive NI poivre."
        )
    else:
        flavor_rule = "Profil NEUTRE : libre selon les ingrédients fournis (salé ou sucré)."

    time_rule = (
        f"Temps de préparation maximum : {req.max_prep_minutes} minutes."
        if req.max_prep_minutes
        else "Temps de préparation raisonnable (10 à 25 min)."
    )

    base_prompt = (
        "Tu es un chef cuisinier anti-gaspi.\n"
        f"Propose EXACTEMENT 4 recettes variées et appétissantes pour {req.persons} personne(s) "
        "à partir du contenu du frigo ci-dessous.\n\n"
        f"- Ingrédients disponibles dans le frigo : {items_str}\n"
        f"- {mode_rule}\n"
        f"- {flavor_rule}\n"
        f"- {time_rule}\n"
        f"- Exclusions strictes (y compris dérivés) : {excl_str}\n"
        f"- Titres interdits (déjà vus) : {excl_titles_str}\n\n"
        "Chaque recette doit inclure `image_query_en` (description photo en anglais), "
        "des grammages réalistes par portion, un champ `chef_tip` (1 astuce courte de cuisson ou conservation), "
        "et entre 5 et 8 étapes très concrètes et détaillées (2 à 3 phrases par étape) : "
        "découpe exacte des ingrédients, préchauffage si besoin, niveau de feu (feu vif / feu moyen / feu doux), "
        "temps exacts en minutes, repères visuels/sensoriels de cuisson et dressage."
    )

    if llm_fn is None and not os.environ.get("GEMINI_API_KEY"):
        batch = _build_fridge_fallback(req)
        recipes = _hydrate_fridge_batch(batch, all_ingredients, req)
        return FridgeRecipesResponse(
            persons=req.persons,
            strict_mode=req.strict_mode,
            flavor_profile=req.flavor_profile,
            recipes=recipes,
            attempts_used=0,
            used_fallback=True,
            fallback_reason="missing_api_key",
        )

    current_prompt = base_prompt
    last_errors: List[str] = []
    had_api_error = False

    def _call_llm(prompt_text: str, attempt_num: int) -> AIFridgeRecipesBatch:
        if llm_fn is None:
            return call_gemini_structured(prompt_text, schema=AIFridgeRecipesBatch, temperature=0.9)
        sig = inspect.signature(llm_fn)
        if len(sig.parameters) >= 2:
            return llm_fn(prompt_text, attempt_num)
        return llm_fn(prompt_text)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            batch = _call_llm(current_prompt, attempt)
            errors: List[str] = []

            if len(batch.recipes) < 4:
                errors.append(f"Il faut exactement 4 recettes (reçu : {len(batch.recipes)}).")

            if req.strict_mode:
                intruders = _find_strict_intruders(batch, req)
                if intruders:
                    errors.append(
                        f"Ingrédients interdits en mode strict 100% frigo : {', '.join(intruders)}. "
                        f"Utilise UNIQUEMENT [{items_str}] et [{whitelist_str}]."
                    )

            if not errors:
                recipes = _hydrate_fridge_batch(batch, all_ingredients, req)
                return FridgeRecipesResponse(
                    persons=req.persons,
                    strict_mode=req.strict_mode,
                    flavor_profile=req.flavor_profile,
                    recipes=recipes,
                    attempts_used=attempt,
                    used_fallback=False,
                    fallback_reason=None,
                )
            last_errors = errors
        except Exception as exc:
            had_api_error = True
            err_msg = f"Échec appel API ({type(exc).__name__}) : {exc}"
            print(
                f"[MealPrep][Frigo][Tentative {attempt}/{MAX_ATTEMPTS}] {err_msg}",
                file=sys.stderr,
                flush=True,
            )
            traceback.print_exc(file=sys.stderr)
            logger.exception("Erreur lors de la génération Mon Frigo (tentative %d)", attempt)
            last_errors = [err_msg]

        feedback = "\n".join(f"- {e}" for e in last_errors)
        current_prompt = (
            f"{base_prompt}\n\n"
            f"ATTENTION — Tentative #{attempt} rejetée pour les raisons suivantes :\n"
            f"{feedback}\n\n"
            "Corrige impérativement TOUTES ces erreurs."
        )

    fallback_reason = "api_error" if had_api_error else "validation_failed"
    batch = _build_fridge_fallback(req)
    recipes = _hydrate_fridge_batch(batch, all_ingredients, req)
    return FridgeRecipesResponse(
        persons=req.persons,
        strict_mode=req.strict_mode,
        flavor_profile=req.flavor_profile,
        recipes=recipes,
        attempts_used=MAX_ATTEMPTS,
        used_fallback=True,
        fallback_reason=fallback_reason,
    )


# --- Native Audio Voice Note Parsing (Gemini Structured Outputs) ---


class MissingApiKeyError(RuntimeError):
    """Raised when GEMINI_API_KEY is absent from the server environment."""


class VoicePreferencesResponse(BaseModel):
    transcript: str = Field(default="")
    likes: List[str] = Field(default_factory=list)
    dislikes: List[str] = Field(default_factory=list)


class VoiceFridgeItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    quantity: Optional[str] = Field(default=None, max_length=60)


class VoiceFridgeResponse(BaseModel):
    transcript: str = Field(default="")
    items: List[VoiceFridgeItem] = Field(default_factory=list)


ALLOWED_AUDIO_MIME_TYPES: Set[str] = {
    "audio/webm",
    "audio/mp4",
    "audio/ogg",
    "audio/wav",
}
MAX_AUDIO_BYTES = 10 * 1024 * 1024

_AUDIO_MIME_ALIASES: Dict[str, str] = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/m4a": "audio/mp4",
    "audio/x-m4a": "audio/mp4",
    "audio/mp4a-latm": "audio/mp4",
    "video/mp4": "audio/mp4",
    "video/webm": "audio/webm",
    "application/ogg": "audio/ogg",
}

_AUDIO_EXT_TO_MIME: Dict[str, str] = {
    ".webm": "audio/webm",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
}


def normalize_audio_mime_type(
    content_type: Optional[str],
    filename: Optional[str] = None,
) -> str:
    """Normalize an uploaded audio MIME type and verify it is supported."""
    base = (content_type or "").split(";", 1)[0].strip().lower()
    base = _AUDIO_MIME_ALIASES.get(base, base)

    if not base or base == "application/octet-stream":
        ext = Path(filename or "").suffix.lower()
        base = _AUDIO_EXT_TO_MIME.get(ext, "")

    if base not in ALLOWED_AUDIO_MIME_TYPES:
        raise ValueError(
            "Format audio non supporté. Formats acceptés : audio/webm, audio/mp4, audio/ogg, audio/wav."
        )
    return base


def _validate_audio_payload(audio_bytes: bytes, mime_type: str) -> str:
    if not audio_bytes:
        raise ValueError("Le fichier audio est vide.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValueError("Le fichier audio dépasse la limite de 10 Mo.")
    return normalize_audio_mime_type(mime_type)


def call_gemini_audio_structured(
    prompt: str,
    audio_bytes: bytes,
    mime_type: str,
    schema: Any,
    temperature: float = 0.2,
) -> Any:
    """Send native audio bytes + prompt to Gemini and parse Structured Output."""
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise MissingApiKeyError("La clé GEMINI_API_KEY n'est pas configurée sur le serveur.")

    client = genai.Client(api_key=api_key)
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[prompt, audio_part],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            temperature=temperature,
        ),
    )
    if getattr(response, "parsed", None) is not None:
        if isinstance(response.parsed, schema):
            return response.parsed
        return schema.model_validate(response.parsed)
    return schema.model_validate_json(response.text)


def parse_voice_preferences(
    audio_bytes: bytes,
    mime_type: str,
    db_path: Optional[Path] = None,
) -> VoicePreferencesResponse:
    """Transcribe and extract verbatim food likes/dislikes from a French voice note."""
    clean_mime = _validate_audio_payload(audio_bytes, mime_type)

    prompt = (
        "Écoute attentivement cette note vocale en français concernant les préférences alimentaires "
        "(ce que la personne aime / veut manger et ce qu'elle n'aime pas / exclut).\n\n"
        "Retourne un JSON structuré avec :\n"
        "- `transcript` : une transcription courte et fidèle de ce que l'utilisateur a dit.\n"
        "- `likes` : liste des aliments ou catégories aimés / souhaités.\n"
        "- `dislikes` : liste des aliments ou catégories refusés / exclus / non aimés.\n\n"
        "Règles STRICTES d'extraction :\n"
        "1. Extrais EXACTEMENT les aliments et catégories tels que l'utilisateur les a prononcés "
        "en français (avec une majuscule initiale propre et une orthographe correcte, sans faute).\n"
        "2. INTERDICTION ABSOLUE d'ajouter des précisions non prononcées (ne rajoute jamais "
        "'en conserve', 'égouttés', 'crues', 'sèches', 'vertes', 'surgelés', 'frais', etc. si l'utilisateur ne l'a pas dit).\n"
        "3. INTERDICTION ABSOLUE de transformer un terme général en produit spécifique : "
        "'poisson' doit rester 'Poisson' (jamais 'Pavé de saumon'), "
        "'porc' ou 'cochon' doit rester 'Porc' (jamais 'Échine de porc'), "
        "'poulet' reste 'Poulet', 'pâtes' reste 'Pâtes', 'lentilles' reste 'Lentilles', "
        "'haricots blancs' reste 'Haricots blancs'."
    )

    raw = call_gemini_audio_structured(
        prompt=prompt,
        audio_bytes=audio_bytes,
        mime_type=clean_mime,
        schema=VoicePreferencesResponse,
        temperature=0.2,
    )
    result = (
        raw
        if isinstance(raw, VoicePreferencesResponse)
        else VoicePreferencesResponse.model_validate(raw)
    )

    dislikes_clean: List[str] = []
    dislikes_seen: Set[str] = set()
    for item in result.dislikes:
        cleaned = str(item).strip()
        key = cleaned.lower()
        if cleaned and key not in dislikes_seen:
            dislikes_seen.add(key)
            dislikes_clean.append(cleaned)

    likes_clean: List[str] = []
    likes_seen: Set[str] = set()
    for item in result.likes:
        cleaned = str(item).strip()
        key = cleaned.lower()
        if cleaned and key not in likes_seen and key not in dislikes_seen:
            likes_seen.add(key)
            likes_clean.append(cleaned)

    return VoicePreferencesResponse(
        transcript=result.transcript.strip(),
        likes=likes_clean,
        dislikes=dislikes_clean,
    )


def parse_voice_fridge(
    audio_bytes: bytes,
    mime_type: str,
    db_path: Optional[Path] = None,
) -> VoiceFridgeResponse:
    """Transcribe and extract verbatim fridge ingredients and quantities from a voice note."""
    clean_mime = _validate_audio_payload(audio_bytes, mime_type)

    prompt = (
        "Écoute attentivement cette note vocale en français décrivant le contenu d'un frigo ou placard.\n\n"
        "Retourne un JSON structuré avec :\n"
        "- `transcript` : une transcription courte et fidèle de ce que l'utilisateur a dit.\n"
        "- `items` : liste d'objets `{ name, quantity }` pour chaque aliment mentionné.\n\n"
        "Règles STRICTES d'extraction :\n"
        "1. `name` : extrais EXACTEMENT l'aliment ou la catégorie tel que prononcé par l'utilisateur "
        "en français (avec une majuscule initiale propre et une orthographe correcte).\n"
        "2. INTERDICTION ABSOLUE d'ajouter des précisions non prononcées (ne rajoute jamais "
        "'en conserve', 'égouttés', 'crues', 'sèches', 'vertes', 'surgelés', 'frais', etc. si l'utilisateur ne l'a pas dit).\n"
        "3. INTERDICTION ABSOLUE de transformer un terme général en produit spécifique "
        "('poulet' reste 'Poulet', 'poisson' reste 'Poisson', 'pâtes' reste 'Pâtes', "
        "'lentilles' reste 'Lentilles', 'haricots blancs' reste 'Haricots blancs').\n"
        "4. `quantity` : garde exactement la quantité telle que dite (ex: '300g', '2 boîtes', '3 œufs'), "
        "ou null si aucune quantité n'est mentionnée."
    )

    raw = call_gemini_audio_structured(
        prompt=prompt,
        audio_bytes=audio_bytes,
        mime_type=clean_mime,
        schema=VoiceFridgeResponse,
        temperature=0.2,
    )
    result = (
        raw
        if isinstance(raw, VoiceFridgeResponse)
        else VoiceFridgeResponse.model_validate(raw)
    )

    merged: Dict[str, VoiceFridgeItem] = {}
    order: List[str] = []
    for item in result.items:
        clean_name = item.name.strip()
        if not clean_name:
            continue
        clean_qty = item.quantity.strip() if item.quantity and item.quantity.strip() else None
        key = clean_name.lower()
        if key not in merged:
            merged[key] = VoiceFridgeItem(name=clean_name, quantity=clean_qty)
            order.append(key)
        elif clean_qty:
            merged[key] = VoiceFridgeItem(name=merged[key].name, quantity=clean_qty)

    return VoiceFridgeResponse(
        transcript=result.transcript.strip(),
        items=[merged[k] for k in order],
    )
