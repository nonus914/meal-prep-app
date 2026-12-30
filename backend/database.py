"""SQLite database access helpers for the meal-prep backend."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "mealprep.db"

VALID_DIETS = {
    "halal",
    "vegetarien",
    "vegan",
    "pescetarien",
    "sans_porc",
    "sans_poisson",
    "sans_gluten",
    "sans_lactose",
    "low_carb",
}

DIET_FLAGS = tuple(f"is_{d}" for d in sorted(VALID_DIETS))


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a SQLite connection with Row factory enabled."""
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_ingredient(row: sqlite3.Row) -> Dict[str, Any]:
    """Convert a database ingredient row into a serializable dictionary."""
    data = dict(row)
    try:
        data["tags"] = json.loads(data.get("tags") or "[]")
    except (TypeError, json.JSONDecodeError):
        data["tags"] = []
    for flag in DIET_FLAGS:
        data[flag] = bool(data.get(flag, 0))
    return data


def get_stores(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Return all supermarkets sorted by price multiplier ascending."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, price_multiplier FROM stores ORDER BY price_multiplier ASC, name ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_store_multiplier(store_name: str, db_path: Optional[Path] = None) -> Optional[float]:
    """Return the price multiplier for a store name (case-insensitive), or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT price_multiplier FROM stores WHERE LOWER(name) = LOWER(?)",
            (store_name.strip(),),
        ).fetchone()
    return float(row["price_multiplier"]) if row else None


def list_ingredients(
    db_path: Optional[Path] = None,
    aisle: Optional[str] = None,
    diets: Optional[List[str]] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List ingredients with optional aisle, diet compatibility, and name search filters."""
    clauses: List[str] = []
    params: List[Any] = []

    if aisle:
        clauses.append("LOWER(aisle) = LOWER(?)")
        params.append(aisle.strip())

    if diets:
        for diet in diets:
            d = diet.strip().lower()
            if d in VALID_DIETS:
                clauses.append(f"is_{d} = 1")

    if search:
        clauses.append("LOWER(name) LIKE LOWER(?)")
        params.append(f"%{search.strip()}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT id, name, kcal_per_100g, protein_per_100g, carbs_per_100g, fat_per_100g,
               aisle, is_halal, is_vegetarien, is_vegan, is_pescetarien,
               is_sans_porc, is_sans_poisson, is_sans_gluten, is_sans_lactose, is_low_carb,
               tags, avg_price_per_kg, image_url
        FROM ingredients
        {where_sql}
        ORDER BY aisle ASC, name ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_ingredient(r) for r in rows]


def get_ingredient_by_id(
    ingredient_id: int, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Fetch a single ingredient by its primary key."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, name, kcal_per_100g, protein_per_100g, carbs_per_100g, fat_per_100g,
                   aisle, is_halal, is_vegetarien, is_vegan, is_pescetarien,
                   is_sans_porc, is_sans_poisson, is_sans_gluten, is_sans_lactose, is_low_carb,
                   tags, avg_price_per_kg, image_url
            FROM ingredients
            WHERE id = ?
            """,
            (ingredient_id,),
        ).fetchone()
    return _row_to_ingredient(row) if row else None


def update_ingredient_price(
    ingredient_id: int, avg_price_per_kg: float, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Update an ingredient's average price per kg and return the updated record."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE ingredients SET avg_price_per_kg = ? WHERE id = ?",
            (round(float(avg_price_per_kg), 2), ingredient_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
    return get_ingredient_by_id(ingredient_id, db_path=db_path)


# --- Saved Profiles CRUD ---


def init_profiles_table(db_path: Optional[Path] = None) -> None:
    """Ensure the profiles table exists in SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                config_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_profile(row: sqlite3.Row) -> Dict[str, Any]:
    data = dict(row)
    try:
        config = json.loads(data.pop("config_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        config = {}
    return {
        "id": int(data["id"]),
        "name": str(data["name"]),
        "config": config,
        "updated_at": str(data["updated_at"]),
    }


def list_profiles(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """List all saved profiles ordered by most recently updated."""
    init_profiles_table(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, config_json, updated_at FROM profiles ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    return [_row_to_profile(r) for r in rows]


def create_profile(
    name: str, config: Dict[str, Any], db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """Create a new saved profile and return it."""
    init_profiles_table(db_path)
    now = datetime.now(timezone.utc).isoformat()
    config_json = json.dumps(config, ensure_ascii=False)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO profiles (name, config_json, updated_at) VALUES (?, ?, ?)",
            (name.strip(), config_json, now),
        )
        conn.commit()
        profile_id = cur.lastrowid
        row = conn.execute(
            "SELECT id, name, config_json, updated_at FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
    return _row_to_profile(row)


def update_profile(
    profile_id: int, name: str, config: Dict[str, Any], db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Update an existing profile by ID, or return None if not found."""
    init_profiles_table(db_path)
    now = datetime.now(timezone.utc).isoformat()
    config_json = json.dumps(config, ensure_ascii=False)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE profiles SET name = ?, config_json = ?, updated_at = ? WHERE id = ?",
            (name.strip(), config_json, now, profile_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT id, name, config_json, updated_at FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
    return _row_to_profile(row) if row else None


def delete_profile(profile_id: int, db_path: Optional[Path] = None) -> bool:
    """Delete a saved profile by ID. Returns True if deleted."""
    init_profiles_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        conn.commit()
        return cur.rowcount > 0


# --- Favorite Recipes (Carnet) CRUD ---


def init_favorites_table(db_path: Optional[Path] = None) -> None:
    """Ensure the favorite_recipes table exists in SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS favorite_recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL UNIQUE,
                meal_type TEXT,
                recipe_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_favorite(row: sqlite3.Row) -> Dict[str, Any]:
    data = dict(row)
    try:
        recipe = json.loads(data.pop("recipe_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        recipe = {}
    return {
        "favorite_id": int(data["id"]),
        "title": str(data["title"]),
        "meal_type": str(data.get("meal_type") or ""),
        "recipe": recipe,
        "created_at": str(data["created_at"]),
    }


def list_favorites(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """List all saved favorite recipes ordered by most recently added."""
    init_favorites_table(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, title, meal_type, recipe_json, created_at FROM favorite_recipes ORDER BY id DESC"
        ).fetchall()
    return [_row_to_favorite(r) for r in rows]


def save_favorite(
    recipe: Dict[str, Any], db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """Save or update a recipe in favorite_recipes (idempotent on title)."""
    init_favorites_table(db_path)
    title = str(recipe.get("title") or "").strip()
    if not title:
        raise ValueError("Le titre de la recette est requis.")
    meal_type = str(recipe.get("meal_type") or "Plat").strip()
    now = datetime.now(timezone.utc).isoformat()
    recipe_json = json.dumps(recipe, ensure_ascii=False)

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM favorite_recipes WHERE LOWER(title) = LOWER(?)",
            (title,),
        ).fetchone()
        if existing:
            fav_id = int(existing["id"])
            conn.execute(
                "UPDATE favorite_recipes SET title = ?, meal_type = ?, recipe_json = ? WHERE id = ?",
                (title, meal_type, recipe_json, fav_id),
            )
        else:
            cur = conn.execute(
                "INSERT INTO favorite_recipes (title, meal_type, recipe_json, created_at) VALUES (?, ?, ?, ?)",
                (title, meal_type, recipe_json, now),
            )
            fav_id = int(cur.lastrowid)
        conn.commit()
        row = conn.execute(
            "SELECT id, title, meal_type, recipe_json, created_at FROM favorite_recipes WHERE id = ?",
            (fav_id,),
        ).fetchone()
    return _row_to_favorite(row)


def delete_favorite(favorite_id: int, db_path: Optional[Path] = None) -> bool:
    """Delete a favorite recipe by ID. Returns True if deleted."""
    init_favorites_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM favorite_recipes WHERE id = ?", (favorite_id,))
        conn.commit()
        return cur.rowcount > 0


# --- Persistent Fridge Inventory CRUD ---


VALID_FRIDGE_ZONES = {"frais", "legumes", "placard", "surgele"}


def _normalize_fridge_zone(zone: Optional[str]) -> str:
    clean = (zone or "frais").strip().lower()
    return clean if clean in VALID_FRIDGE_ZONES else "frais"


def init_fridge_table(db_path: Optional[Path] = None) -> None:
    """Ensure the fridge_items table exists in SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fridge_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                quantity TEXT,
                zone TEXT NOT NULL DEFAULT 'frais',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_fridge_item(row: sqlite3.Row) -> Dict[str, Any]:
    data = dict(row)
    return {
        "id": int(data["id"]),
        "name": str(data["name"]),
        "quantity": str(data["quantity"]) if data["quantity"] is not None else None,
        "zone": str(data["zone"] or "frais"),
        "updated_at": str(data["updated_at"]),
    }


def list_fridge_items(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """List all items currently stored in the fridge."""
    init_fridge_table(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, quantity, zone, updated_at FROM fridge_items ORDER BY zone ASC, name ASC"
        ).fetchall()
    return [_row_to_fridge_item(r) for r in rows]


def upsert_fridge_items(
    items: List[Dict[str, Any]], db_path: Optional[Path] = None
) -> List[Dict[str, Any]]:
    """Insert or update one or many fridge items (matching case-insensitively by name)."""
    init_fridge_table(db_path)
    now = datetime.now(timezone.utc).isoformat()
    touched_ids: List[int] = []

    with get_connection(db_path) as conn:
        for entry in items:
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            raw_qty = entry.get("quantity")
            quantity = str(raw_qty).strip() if raw_qty is not None and str(raw_qty).strip() else None
            zone_provided = "zone" in entry and entry.get("zone") is not None
            zone = _normalize_fridge_zone(entry.get("zone"))

            existing = conn.execute(
                "SELECT id, quantity, zone FROM fridge_items WHERE LOWER(name) = LOWER(?)",
                (name,),
            ).fetchone()
            if existing:
                item_id = int(existing["id"])
                next_qty = quantity if quantity is not None else existing["quantity"]
                next_zone = zone if zone_provided else existing["zone"]
                conn.execute(
                    "UPDATE fridge_items SET name = ?, quantity = ?, zone = ?, updated_at = ? WHERE id = ?",
                    (name, next_qty, next_zone, now, item_id),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO fridge_items (name, quantity, zone, updated_at) VALUES (?, ?, ?, ?)",
                    (name, quantity, zone, now),
                )
                item_id = int(cur.lastrowid)
            touched_ids.append(item_id)
        conn.commit()

        if not touched_ids:
            return []
        placeholders = ",".join("?" for _ in touched_ids)
        rows = conn.execute(
            f"SELECT id, name, quantity, zone, updated_at FROM fridge_items WHERE id IN ({placeholders}) ORDER BY id ASC",
            touched_ids,
        ).fetchall()
    return [_row_to_fridge_item(r) for r in rows]


def update_fridge_item(
    item_id: int,
    quantity: Optional[str] = None,
    zone: Optional[str] = None,
    name: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Update quantity, zone, or name of a fridge item."""
    init_fridge_table(db_path)
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, name, quantity, zone FROM fridge_items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if not existing:
            return None

        next_name = name.strip() if name and name.strip() else existing["name"]
        next_qty = (
            (quantity.strip() or None)
            if quantity is not None
            else existing["quantity"]
        )
        next_zone = _normalize_fridge_zone(zone) if zone is not None else existing["zone"]
        now = datetime.now(timezone.utc).isoformat()

        conn.execute(
            "UPDATE fridge_items SET name = ?, quantity = ?, zone = ?, updated_at = ? WHERE id = ?",
            (next_name, next_qty, next_zone, now, item_id),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, quantity, zone, updated_at FROM fridge_items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return _row_to_fridge_item(row) if row else None


def delete_fridge_item(item_id: int, db_path: Optional[Path] = None) -> bool:
    """Delete a single fridge item by ID."""
    init_fridge_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM fridge_items WHERE id = ?", (item_id,))
        conn.commit()
        return cur.rowcount > 0


def clear_fridge_items(db_path: Optional[Path] = None) -> int:
    """Delete all items from fridge_items and return the deleted count."""
    init_fridge_table(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM fridge_items")
        conn.commit()
        return int(cur.rowcount)
