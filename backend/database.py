"""SQLite database access helpers for the meal-prep backend."""

from __future__ import annotations

import json
import sqlite3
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
