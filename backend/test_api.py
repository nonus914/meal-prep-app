"""Offline pytest suite for the MealPrep FR backend (zero network calls)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ai_engine  # noqa: E402
import main  # noqa: E402
from database import get_store_multiplier, list_ingredients  # noqa: E402
from seed import seed_database  # noqa: E402


@pytest.fixture()
def test_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create an isolated seeded SQLite DB for each test."""
    db_file = tmp_path / "test_mealprep.db"
    seed_database(db_file)
    monkeypatch.setattr(main, "DB_PATH", db_file)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return db_file


@pytest.fixture()
def client(test_db: Path) -> TestClient:
    return TestClient(main.app)


def _make_valid_batch(ingredients: List[dict], count: int = 20) -> ai_engine.AIRecipesBatch:
    drafts = []
    base_ids = [ing["id"] for ing in ingredients[:8]]
    for i in range(count):
        id_a = base_ids[i % len(base_ids)]
        id_b = base_ids[(i + 1) % len(base_ids)]
        id_c = base_ids[(i + 2) % len(base_ids)]
        drafts.append(
            ai_engine.AIRecipeDraft(
                title=f"Recette Test #{i + 1}",
                description="Recette générée pour les tests unitaires.",
                meal_type="Déjeuner" if i % 2 == 0 else "Dîner",
                prep_time_min=10,
                cook_time_min=15,
                ingredients=[
                    ai_engine.AIRecipeIngredient(ingredient_id=id_a, grams_per_portion=120.0),
                    ai_engine.AIRecipeIngredient(ingredient_id=id_b, grams_per_portion=150.0),
                    ai_engine.AIRecipeIngredient(ingredient_id=id_c, grams_per_portion=80.0),
                ],
                steps=[
                    "1. Préparer les ingrédients.",
                    "2. Cuire à feu moyen pendant 10 minutes.",
                    "3. Servir ou mettre en boîte hermétique.",
                ],
                tags=["test"],
            )
        )
    return ai_engine.AIRecipesBatch(recipes=drafts)


def _slots_for_days(days: int, meal_types: List[str]) -> List[dict]:
    day_names = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    return [
        {"day": day_names[d], "meal_type": mt}
        for d in range(days)
        for mt in meal_types
    ]


def test_get_ingredients_and_extended_diet_filters(client: TestClient):
    resp = client.get("/api/ingredients")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 120
    assert all(ing["image_url"].startswith("https://") for ing in data["ingredients"])

    # Halal + sans_porc
    halal_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["halal", "sans_porc"]}).json()["ingredients"]]
    assert all("porc" not in n and "lardons" not in n for n in halal_names)

    # Vegan: no meat, fish, eggs, dairy, honey
    vegan_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["vegan"]}).json()["ingredients"]]
    assert all(
        forbidden not in n
        for n in vegan_names
        for forbidden in ("poulet", "boeuf", "saumon", "oeufs", "lait demi-écrémé", "yaourt", "fromage", "miel")
    )

    # Pescetarien: fish allowed, meat/poultry excluded
    pesce_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["pescetarien"]}).json()["ingredients"]]
    assert any("saumon" in n for n in pesce_names)
    assert all("poulet" not in n and "boeuf" not in n and "porc" not in n for n in pesce_names)

    # Sans gluten: wheat/pasta/bread excluded, rice/quinoa allowed
    gf_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["sans_gluten"]}).json()["ingredients"]]
    assert any("riz basmati" in n for n in gf_names)
    assert all("spaghetti" not in n and "pain complet" not in n and "semoule" not in n for n in gf_names)

    # Sans lactose: dairy excluded
    lf_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["sans_lactose"]}).json()["ingredients"]]
    assert all("mozzarella" not in n and "yaourt" not in n and "crème" not in n for n in lf_names)

    # Low carb: <= 12g carbs per 100g
    lc_items = client.get("/api/ingredients", params={"diet": ["low_carb"]}).json()["ingredients"]
    assert len(lc_items) > 20
    assert all(i["carbs_per_100g"] <= 12.0 for i in lc_items)


def test_update_ingredient_price(client: TestClient):
    first_id = client.get("/api/ingredients").json()["ingredients"][0]["id"]
    put_resp = client.put(f"/api/ingredients/{first_id}/price", json={"avg_price_per_kg": 9.99})
    assert put_resp.status_code == 200
    assert put_resp.json()["ingredient"]["avg_price_per_kg"] == 9.99

    assert client.put("/api/ingredients/999999/price", json={"avg_price_per_kg": 5.0}).status_code == 404
    assert client.put(f"/api/ingredients/{first_id}/price", json={"avg_price_per_kg": -2.0}).status_code == 422


def test_dynamic_recipe_count_and_macro_calibration_14_and_21_slots(client: TestClient):
    # 14 slots -> max(20, 14 + 6) = 20 recipes
    payload_14 = {
        "store": "Lidl",
        "weekly_budget": 120.0,
        "persons": 2,
        "meal_slots": _slots_for_days(7, ["Déjeuner", "Dîner"]),
        "target_kcal_per_day": 2000,
        "min_protein_per_day": 100,
    }
    resp_14 = client.post("/api/generate-recipes", json=payload_14)
    assert resp_14.status_code == 200
    data_14 = resp_14.json()
    assert len(data_14["recipes"]) >= 20
    assert data_14["target_kcal_per_meal"] == 1000.0
    assert data_14["min_protein_per_meal"] == 50.0

    for rec in data_14["recipes"]:
        assert rec["image_url"].startswith("https://")
        assert all(ing["image_url"].startswith("https://") for ing in rec["ingredients"])
        # Strictly within ±10% of target_kcal_per_meal (1000 kcal)
        assert 900.0 <= rec["kcal_per_portion"] <= 1100.0, f"{rec['title']} kcal={rec['kcal_per_portion']}"
        assert rec["protein_per_portion"] >= 48.0, f"{rec['title']} prot={rec['protein_per_portion']}"
        assert rec["persons"] == 2
        assert rec["total_cost"] == round(rec["cost_per_portion"] * 2, 2)

    # 21 slots including Petit-déjeuner -> min(24, max(20, 21 + 6)) = 24 recipes
    payload_21 = {
        "store": "Leclerc",
        "weekly_budget": 140.0,
        "persons": 1,
        "meal_slots": _slots_for_days(7, ["Petit-déjeuner", "Déjeuner", "Dîner"]),
        "target_kcal_per_day": 2100,
        "min_protein_per_day": 105,
    }
    resp_21 = client.post("/api/generate-recipes", json=payload_21)
    assert resp_21.status_code == 200
    data_21 = resp_21.json()
    assert len(data_21["recipes"]) == 24
    assert any(r["meal_type"] == "Petit-déjeuner" for r in data_21["recipes"])
    assert data_21["target_kcal_per_meal"] == 700.0


def test_generate_recipes_with_mocked_llm_computes_exact_macros_and_urls(test_db: Path):
    ings = list_ingredients(db_path=test_db, diets=["vegetarien"])
    valid_batch = _make_valid_batch(ings, count=20)

    req = ai_engine.GenerateRecipesRequest(
        store="Lidl",
        weekly_budget=140.0,
        persons=2,
        target_kcal_per_day=1800,
        min_protein_per_day=70,
        diets=["vegetarien"],
    )
    res = ai_engine.generate_recipes(req, db_path=test_db, llm_fn=lambda prompt, attempt: valid_batch)

    assert res.attempts_used == 1
    assert res.used_fallback is False
    assert len(res.recipes) == 20
    assert get_store_multiplier("Lidl", db_path=test_db) == 0.85

    first_recipe = res.recipes[0]
    assert first_recipe.youtube_url.startswith("https://www.youtube.com/results?search_query=")
    assert first_recipe.google_images_url.startswith("https://www.google.com/search?tbm=isch&q=")
    assert first_recipe.image_url.startswith("https://")
    assert first_recipe.kcal_per_portion == round(sum(i.kcal for i in first_recipe.ingredients), 1)
    assert first_recipe.total_cost == round(first_recipe.cost_per_portion * 2, 2)


def test_auto_correction_loop_retries_on_validation_error(test_db: Path):
    ings = list_ingredients(db_path=test_db, diets=["halal"])
    valid_batch = _make_valid_batch(ings, count=20)
    prompts_seen: List[str] = []

    def flaky_llm(prompt: str, attempt: int) -> ai_engine.AIRecipesBatch:
        prompts_seen.append(prompt)
        if attempt == 1:
            return ai_engine.AIRecipesBatch(
                recipes=[
                    ai_engine.AIRecipeDraft(
                        title="Recette invalide",
                        description="Test d'auto-correction.",
                        meal_type="Dîner",
                        prep_time_min=10,
                        cook_time_min=10,
                        ingredients=[
                            ai_engine.AIRecipeIngredient(ingredient_id=999999, grams_per_portion=100),
                            ai_engine.AIRecipeIngredient(ingredient_id=ings[0]["id"], grams_per_portion=100),
                        ],
                        steps=["1. Étape 1", "2. Étape 2", "3. Étape 3"],
                    )
                ]
            )
        return valid_batch

    req = ai_engine.GenerateRecipesRequest(
        store="Leclerc",
        weekly_budget=300.0,
        persons=2,
        diets=["halal"],
        min_protein_per_day=60,
    )
    res = ai_engine.generate_recipes(req, db_path=test_db, llm_fn=flaky_llm)

    assert res.attempts_used == 2
    assert res.used_fallback is False
    assert len(res.recipes) == 20
    assert len(prompts_seen) == 2
    assert "999999" in prompts_seen[1]


def test_shopping_list_multiplies_by_persons_and_aggregates_by_aisle(client: TestClient):
    ings = client.get("/api/ingredients").json()["ingredients"]
    ing_a = ings[0]
    ing_b = ings[1]

    base_selected = [
        {
            "recipe_id": "rec-1",
            "title": "Plat 1",
            "portions": 1,
            "ingredients": [
                {"ingredient_id": ing_a["id"], "grams_per_portion": 100.0},
                {"ingredient_id": ing_b["id"], "grams_per_portion": 50.0},
            ],
        },
        {
            "recipe_id": "rec-2",
            "title": "Plat 2",
            "portions": 2,
            "ingredients": [
                {"ingredient_id": ing_a["id"], "grams_per_portion": 100.0},
            ],
        },
    ]

    resp_1 = client.post(
        "/api/shopping-list",
        json={"store": "Carrefour", "persons": 1, "weekly_budget": 50.0, "selected_recipes": base_selected},
    ).json()
    resp_3 = client.post(
        "/api/shopping-list",
        json={"store": "Carrefour", "persons": 3, "weekly_budget": 50.0, "selected_recipes": base_selected},
    ).json()

    aisle_1 = [item for grp in resp_1["by_aisle"] for item in grp["items"]]
    aisle_3 = [item for grp in resp_3["by_aisle"] for item in grp["items"]]

    agg_a_1 = next(i for i in aisle_1 if i["ingredient_id"] == ing_a["id"])
    agg_a_3 = next(i for i in aisle_3 if i["ingredient_id"] == ing_a["id"])

    # For 1 person: (100*1) + (100*2) = 300g ; For 3 persons: 300 * 3 = 900g
    assert agg_a_1["total_grams"] == 300.0
    assert agg_a_3["total_grams"] == 900.0
    assert resp_3["persons"] == 3
    assert resp_3["remaining_budget"] == round(50.0 - resp_3["total_cost"], 2)


def test_gemini_model_and_api_error_logging_vs_missing_key(
    test_db: Path, client: TestClient, capsys: pytest.CaptureFixture[str]
):
    assert ai_engine.GEMINI_MODEL == "gemini-3.5-flash-lite"

    resp = client.post(
        "/api/generate-recipes",
        json={"store": "Lidl", "weekly_budget": 80.0, "persons": 2},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["used_fallback"] is True
    assert data["fallback_reason"] == "missing_api_key"
    captured_missing = capsys.readouterr()
    assert "GEMINI_API_KEY absente" in captured_missing.err

    def failing_llm(prompt: str, attempt: int) -> ai_engine.AIRecipesBatch:
        raise RuntimeError("429 Quota exceeded")

    req = ai_engine.GenerateRecipesRequest(
        store="Lidl",
        weekly_budget=80.0,
        persons=2,
        min_protein_per_day=60,
    )
    res = ai_engine.generate_recipes(req, db_path=test_db, llm_fn=failing_llm)
    assert res.used_fallback is True
    assert res.fallback_reason == "api_error"
    assert res.attempts_used == ai_engine.MAX_ATTEMPTS
    assert any("429 Quota exceeded" in w for w in res.validation_warnings)

    captured_err = capsys.readouterr()
    assert "RuntimeError" in captured_err.err
    assert "429 Quota exceeded" in captured_err.err


def test_gemini_response_schema_accepted_by_genai_transformer():
    from google.genai._transformers import t_schema

    schema = t_schema(None, ai_engine.AIRecipesBatch)
    assert schema is not None
