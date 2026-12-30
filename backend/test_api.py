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
    assert data["count"] >= 200
    assert all(
        ing["image_url"].startswith("https://www.themealdb.com/images/ingredients/")
        for ing in data["ingredients"]
    )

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
    assert all("spaghetti" not in n and "pain complet" not in n and "semoule de couscous" not in n for n in gf_names)

    # Sans lactose: dairy excluded
    lf_names = [i["name"].lower() for i in client.get("/api/ingredients", params={"diet": ["sans_lactose"]}).json()["ingredients"]]
    assert all("mozzarella" not in n and "yaourt" not in n and "crème fraîche" not in n for n in lf_names)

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
    assert len({r["image_url"] for r in data_14["recipes"]}) == len(data_14["recipes"])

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
    assert len({r["image_url"] for r in data_21["recipes"]}) == 24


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


def test_derivative_exclusions_and_custom_likes_dislikes(client: TestClient):
    resp = client.post(
        "/api/generate-recipes",
        json={
            "store": "Leclerc",
            "weekly_budget": 120.0,
            "persons": 2,
            "custom_likes": ["Poulet", "mangue"],
            "custom_dislikes": ["porc", "saumon"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["recipes"]) >= 20
    assert len({r["image_url"] for r in data["recipes"]}) == len(data["recipes"])

    all_ing_names = [
        ing["name"].lower()
        for rec in data["recipes"]
        for ing in rec["ingredients"]
    ]
    forbidden_terms = ("porc", "lardons", "jambon", "chorizo", "saucisse", "saumon")
    assert all(term not in name for name in all_ing_names for term in forbidden_terms)


def test_profiles_crud(client: TestClient):
    # Initially empty
    list_resp = client.get("/api/profiles")
    assert list_resp.status_code == 200
    assert list_resp.json()["profiles"] == []

    # Create
    create_resp = client.post(
        "/api/profiles",
        json={"name": "Semaine Sport", "config": {"store": "Lidl", "weekly_budget": 65}},
    )
    assert create_resp.status_code == 201
    profile = create_resp.json()["profile"]
    pid = profile["id"]
    assert profile["name"] == "Semaine Sport"
    assert profile["config"]["store"] == "Lidl"

    # List
    assert len(client.get("/api/profiles").json()["profiles"]) == 1

    # Update
    put_resp = client.put(
        f"/api/profiles/{pid}",
        json={"name": "Semaine Sèche", "config": {"store": "Leclerc", "weekly_budget": 80}},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["profile"]["name"] == "Semaine Sèche"
    assert put_resp.json()["profile"]["config"]["weekly_budget"] == 80

    # Delete
    del_resp = client.delete(f"/api/profiles/{pid}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert client.get("/api/profiles").json()["profiles"] == []

    # 404 on missing profile
    assert client.put("/api/profiles/99999", json={"name": "X", "config": {}}).status_code == 404
    assert client.delete("/api/profiles/99999").status_code == 404


def test_exclude_recipe_titles_random_regeneration(test_db: Path, client: TestClient):
    # 1. Fallback regeneration avoids excluded titles
    first = client.post(
        "/api/generate-recipes",
        json={"store": "Lidl", "weekly_budget": 120.0, "persons": 2},
    ).json()
    first_titles = [r["title"] for r in first["recipes"]]

    second = client.post(
        "/api/generate-recipes",
        json={
            "store": "Lidl",
            "weekly_budget": 120.0,
            "persons": 2,
            "exclude_recipe_titles": first_titles,
        },
    ).json()
    second_titles = [r["title"] for r in second["recipes"]]
    assert set(first_titles).isdisjoint(set(second_titles))

    # 2. Prompt injection includes excluded titles
    ings = list_ingredients(db_path=test_db)
    valid_batch = _make_valid_batch(ings, count=20)
    captured_prompts: List[str] = []

    def spy_llm(prompt: str, attempt: int) -> ai_engine.AIRecipesBatch:
        captured_prompts.append(prompt)
        return valid_batch

    req = ai_engine.GenerateRecipesRequest(
        store="Leclerc",
        weekly_budget=180.0,
        persons=2,
        min_protein_per_day=60,
        exclude_recipe_titles=["Poulet rôti provençal", "Dahl crémeux"],
    )
    ai_engine.generate_recipes(req, db_path=test_db, llm_fn=spy_llm)
    assert "Poulet rôti provençal" in captured_prompts[0]
    assert "Dahl crémeux" in captured_prompts[0]


def test_fridge_recipes_endpoint_and_schema(client: TestClient):
    from google.genai._transformers import t_schema

    assert t_schema(None, ai_engine.AIFridgeRecipesBatch) is not None

    resp = client.post(
        "/api/fridge-recipes",
        json={
            "items": [
                {"name": "Blanc de poulet", "quantity": "300g"},
                {"name": "Oeufs frais", "quantity": "4"},
                {"name": "Courgette", "quantity": "2"},
            ],
            "persons": 2,
            "strict_mode": True,
            "max_prep_minutes": 20,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["persons"] == 2
    assert data["strict_mode"] is True
    assert len(data["recipes"]) == 4
    assert len({r["image_url"] for r in data["recipes"]}) == 4

    for rec in data["recipes"]:
        assert rec["is_100_percent_fridge"] is True
        assert rec["missing_ingredients"] == []
        assert rec["kcal_per_portion"] > 0
        assert rec["prep_time_min"] <= 20

    # Excluded titles produce fresh titles on regeneration
    first_titles = [r["title"] for r in data["recipes"]]
    resp2 = client.post(
        "/api/fridge-recipes",
        json={
            "items": [
                {"name": "Blanc de poulet", "quantity": "300g"},
                {"name": "Oeufs frais", "quantity": "4"},
            ],
            "persons": 1,
            "strict_mode": False,
            "exclude_recipe_titles": first_titles,
        },
    )
    assert resp2.status_code == 200
    second_titles = [r["title"] for r in resp2.json()["recipes"]]
    assert set(first_titles).isdisjoint(set(second_titles))


def test_fridge_strict_mode_rejects_intruders_and_flavor_profile(test_db: Path, client: TestClient):
    prompts_seen: List[str] = []

    def strict_flaky_llm(prompt: str, attempt: int) -> ai_engine.AIFridgeRecipesBatch:
        prompts_seen.append(prompt)
        if attempt == 1:
            # Attempt 1 sneaks in forbidden intruders: "Oignon jaune" & "Crème fraîche"
            return ai_engine.AIFridgeRecipesBatch(
                recipes=[
                    ai_engine.AIFridgeRecipeDraft(
                        title=f"Plat Test {i + 1}",
                        description="Test strict mode.",
                        meal_type="Déjeuner",
                        image_query_en="chicken skillet",
                        prep_time_min=10,
                        cook_time_min=10,
                        ingredients=[
                            ai_engine.AIFridgeIngredient(name="Blanc de poulet", grams_per_portion=150, is_missing=False),
                            ai_engine.AIFridgeIngredient(name="Oignon jaune", grams_per_portion=50, is_missing=False),
                            ai_engine.AIFridgeIngredient(name="Crème fraîche", grams_per_portion=40, is_missing=False),
                        ],
                        steps=["1. Couper.", "2. Cuire.", "3. Servir."],
                    )
                    for i in range(4)
                ]
            )
        # Attempt 2 uses only user items + whitelist ("Sel", "Huile d'olive")
        return ai_engine.AIFridgeRecipesBatch(
            recipes=[
                ai_engine.AIFridgeRecipeDraft(
                    title=f"Poulet strict {i + 1}",
                    description="100% frigo strict.",
                    meal_type="Déjeuner",
                    image_query_en="grilled chicken breast",
                    prep_time_min=10,
                    cook_time_min=12,
                    ingredients=[
                        ai_engine.AIFridgeIngredient(name="Blanc de poulet", grams_per_portion=160, is_missing=False),
                        ai_engine.AIFridgeIngredient(name="Huile d'olive", grams_per_portion=10, is_missing=False),
                        ai_engine.AIFridgeIngredient(name="Sel", grams_per_portion=2, is_missing=False),
                    ],
                    steps=["1. Assaisonner.", "2. Saisir à l'huile d'olive.", "3. Servir."],
                )
                for i in range(4)
            ]
        )

    req = ai_engine.FridgeRecipesRequest(
        items=[ai_engine.FridgeItemInput(name="Blanc de poulet", quantity="300g")],
        persons=2,
        strict_mode=True,
        flavor_profile="sale",
    )
    res = ai_engine.generate_fridge_recipes(req, db_path=test_db, llm_fn=strict_flaky_llm)
    assert res.attempts_used == 2
    assert res.used_fallback is False
    assert res.flavor_profile == "sale"
    assert "Oignon jaune" in prompts_seen[1]
    assert "Crème fraîche" in prompts_seen[1]
    assert "SALÉ" in prompts_seen[0]

    # Sweet mode ("sucre") in strict fallback never uses olive oil, pepper, or random SQLite items
    sweet_resp = client.post(
        "/api/fridge-recipes",
        json={
            "items": [{"name": "Pomme", "quantity": "2"}, {"name": "Banane", "quantity": "1"}],
            "persons": 1,
            "strict_mode": True,
            "flavor_profile": "sucre",
        },
    )
    assert sweet_resp.status_code == 200
    sweet_data = sweet_resp.json()
    assert sweet_data["flavor_profile"] == "sucre"
    assert len(sweet_data["recipes"]) == 4
    allowed_sweet_norm = {"pomme", "banane", "eau", "sel"}
    for rec in sweet_data["recipes"]:
        for ing in rec["ingredients"]:
            norm = ai_engine._normalize_food_name(ing["name"])
            assert norm in allowed_sweet_norm, f"Unexpected sweet strict ingredient: {ing['name']}"


def test_voice_schemas_accepted_by_genai_transformer():
    from google.genai._transformers import t_schema

    assert t_schema(None, ai_engine.VoicePreferencesResponse) is not None
    assert t_schema(None, ai_engine.VoiceFridgeResponse) is not None


def test_voice_parse_preferences_endpoint(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    # Empty file -> 400
    empty_resp = client.post(
        "/api/voice/parse-preferences",
        files={"file": ("empty.webm", b"", "audio/webm")},
    )
    assert empty_resp.status_code == 400

    # Missing GEMINI_API_KEY -> 503
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    no_key_resp = client.post(
        "/api/voice/parse-preferences",
        files={"file": ("note.webm", b"fake-audio-bytes", "audio/webm;codecs=opus")},
    )
    assert no_key_resp.status_code == 503

    # Mock Gemini structured audio call and verify prompt does NOT inject SQLite catalog
    captured_prompts: List[str] = []

    def fake_audio_call(prompt: str, audio_bytes: bytes, mime_type: str, schema, temperature: float = 0.2):
        captured_prompts.append(prompt)
        assert mime_type == "audio/webm"
        assert len(audio_bytes) > 0
        assert schema is ai_engine.VoicePreferencesResponse
        return ai_engine.VoicePreferencesResponse(
            transcript="J'aime les lentilles et les haricots blancs, par contre pas de poisson ni de porc.",
            likes=["Lentilles", "Haricots blancs"],
            dislikes=["Poisson", "Porc"],
        )

    monkeypatch.setattr(ai_engine, "call_gemini_audio_structured", fake_audio_call)
    resp = client.post(
        "/api/voice/parse-preferences",
        files={"file": ("note.webm", b"fake-audio-bytes", "audio/webm;codecs=opus")},
    )
    assert resp.status_code == 200
    assert "Catalogue d'ingrédients" not in captured_prompts[0]
    assert "Filet de cabillaud" not in captured_prompts[0]
    assert "Flocons d'avoine" not in captured_prompts[0]
    data = resp.json()
    assert "lentilles" in data["transcript"].lower()
    assert data["likes"] == ["Lentilles", "Haricots blancs"]
    assert data["dislikes"] == ["Poisson", "Porc"]


def test_voice_parse_fridge_endpoint(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    captured_prompts: List[str] = []

    def fake_audio_call(prompt: str, audio_bytes: bytes, mime_type: str, schema, temperature: float = 0.2):
        captured_prompts.append(prompt)
        assert mime_type == "audio/mp4"
        assert schema is ai_engine.VoiceFridgeResponse
        return ai_engine.VoiceFridgeResponse(
            transcript="Il me reste 300g de poisson, 2 boîtes de lentilles et des haricots blancs.",
            items=[
                ai_engine.VoiceFridgeItem(name="Poisson", quantity="300g"),
                ai_engine.VoiceFridgeItem(name="Lentilles", quantity="2 boîtes"),
                ai_engine.VoiceFridgeItem(name="Haricots blancs", quantity=None),
            ],
        )

    monkeypatch.setattr(ai_engine, "call_gemini_audio_structured", fake_audio_call)
    resp = client.post(
        "/api/voice/parse-fridge",
        files={"file": ("note.mp4", b"fake-mp4-audio", "audio/mp4")},
    )
    assert resp.status_code == 200
    assert "Catalogue d'ingrédients" not in captured_prompts[0]
    assert "Filet de cabillaud" not in captured_prompts[0]
    assert "Flocons d'avoine" not in captured_prompts[0]
    data = resp.json()
    assert "300g" in data["transcript"]
    assert len(data["items"]) == 3
    assert data["items"][0] == {"name": "Poisson", "quantity": "300g"}
    assert data["items"][1] == {"name": "Lentilles", "quantity": "2 boîtes"}
    assert data["items"][2] == {"name": "Haricots blancs", "quantity": None}


def test_favorites_crud_and_shopping_list_compat(client: TestClient):
    # Initially empty
    assert client.get("/api/favorites").json()["favorites"] == []

    sample_recipe = {
        "id": "fridge-1",
        "title": "Poulet rôti aux herbes",
        "meal_type": "Dîner",
        "prep_time_min": 15,
        "cook_time_min": 25,
        "servings": 2,
        "persons": 2,
        "ingredients": [
            {
                "ingredient_id": 10001,
                "name": "Poulet fermier",
                "aisle": "Frigo",
                "grams_per_portion": 180.0,
                "cost_per_portion": 2.4,
            }
        ],
        "steps": ["1. Découper.", "2. Rôtir."],
        "chef_tip": "Laisser reposer 5 min.",
        "kcal_per_portion": 450.0,
        "protein_per_portion": 40.0,
        "carbs_per_portion": 10.0,
        "fat_per_portion": 15.0,
        "cost_per_portion": 2.4,
        "total_cost": 4.8,
        "image_url": "https://example.com/poulet.jpg",
    }

    # Create
    c_resp = client.post("/api/favorites", json={"recipe": sample_recipe})
    assert c_resp.status_code == 201
    fav = c_resp.json()["favorite"]
    fav_id = fav["favorite_id"]
    assert fav["title"] == "Poulet rôti aux herbes"

    # Duplicate title updates cleanly without error
    sample_recipe["chef_tip"] = "Nouvelle astuce"
    dup_resp = client.post("/api/favorites", json={"recipe": sample_recipe})
    assert dup_resp.status_code == 201
    assert dup_resp.json()["favorite"]["favorite_id"] == fav_id
    assert len(client.get("/api/favorites").json()["favorites"]) == 1

    # Shopping list handles favorited Mon Frigo recipes whose ingredient_id is not in SQLite
    shop_resp = client.post(
        "/api/shopping-list",
        json={
            "store": "Leclerc",
            "persons": 2,
            "weekly_budget": 80.0,
            "selected_recipes": [
                {
                    "recipe_id": f"fav-{fav_id}",
                    "title": fav["title"],
                    "portions": 1,
                    "ingredients": sample_recipe["ingredients"],
                }
            ],
        },
    )
    assert shop_resp.status_code == 200
    assert shop_resp.json()["total_cost"] == 4.8

    # Delete
    del_resp = client.delete(f"/api/favorites/{fav_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert client.get("/api/favorites").json()["favorites"] == []
    assert client.delete(f"/api/favorites/{fav_id}").status_code == 404


def test_fridge_inventory_crud(client: TestClient):
    assert client.get("/api/fridge").json()["items"] == []

    # Single add
    r1 = client.post(
        "/api/fridge",
        json={"name": "Blanc de poulet", "quantity": "400g", "zone": "frais"},
    )
    assert r1.status_code == 201
    item_id = r1.json()["items"][0]["id"]

    # Batch add (including duplicate name update + new zone item)
    r2 = client.post(
        "/api/fridge",
        json={
            "items": [
                {"name": "blanc de poulet", "quantity": "600g", "zone": "frais"},
                {"name": "Tomates cerises", "quantity": "250g", "zone": "legumes"},
                {"name": "Riz basmati", "quantity": "1kg", "zone": "placard"},
            ]
        },
    )
    assert r2.status_code == 201
    all_items = client.get("/api/fridge").json()["items"]
    assert len(all_items) == 3
    poulet = next(i for i in all_items if i["id"] == item_id)
    assert poulet["quantity"] == "600g"

    # Update item
    put_resp = client.put(
        f"/api/fridge/{item_id}",
        json={"quantity": "300g", "zone": "surgele"},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["item"]["quantity"] == "300g"
    assert put_resp.json()["item"]["zone"] == "surgele"

    # Delete single item
    assert client.delete(f"/api/fridge/{item_id}").status_code == 200
    assert len(client.get("/api/fridge").json()["items"]) == 2

    # Clear all
    clr = client.delete("/api/fridge")
    assert clr.status_code == 200
    assert clr.json()["cleared"] is True
    assert client.get("/api/fridge").json()["items"] == []


def test_detailed_recipe_prompts_and_chef_tip_schema(test_db: Path):
    from google.genai._transformers import t_schema

    assert t_schema(None, ai_engine.AIRecipesBatch) is not None
    assert t_schema(None, ai_engine.AIFridgeRecipesBatch) is not None

    ings = list_ingredients(db_path=test_db)
    valid_batch = _make_valid_batch(ings, count=20)
    captured_week_prompts: List[str] = []

    def spy_week(prompt: str, attempt: int) -> ai_engine.AIRecipesBatch:
        captured_week_prompts.append(prompt)
        return valid_batch

    week_req = ai_engine.GenerateRecipesRequest(
        store="Leclerc",
        weekly_budget=180.0,
        persons=2,
        min_protein_per_day=60,
    )
    ai_engine.generate_recipes(week_req, db_path=test_db, llm_fn=spy_week)
    assert "5 et 8 étapes" in captured_week_prompts[0]
    assert "chef_tip" in captured_week_prompts[0]
    assert "feu vif" in captured_week_prompts[0]

    captured_fridge_prompts: List[str] = []

    def spy_fridge(prompt: str, attempt: int) -> ai_engine.AIFridgeRecipesBatch:
        captured_fridge_prompts.append(prompt)
        return ai_engine.AIFridgeRecipesBatch(
            recipes=[
                ai_engine.AIFridgeRecipeDraft(
                    title=f"Poulet poêlé {i + 1}",
                    description="Recette strict mode détaillée.",
                    meal_type="Déjeuner",
                    image_query_en="pan seared chicken breast",
                    prep_time_min=10,
                    cook_time_min=15,
                    ingredients=[
                        ai_engine.AIFridgeIngredient(name="Blanc de poulet", grams_per_portion=160, is_missing=False),
                        ai_engine.AIFridgeIngredient(name="Huile d'olive", grams_per_portion=10, is_missing=False),
                    ],
                    steps=["1. Découper.", "2. Chauffer.", "3. Saisir.", "4. Cuire.", "5. Servir."],
                    chef_tip="Laisser reposer 3 min.",
                )
                for i in range(4)
            ]
        )

    fridge_req = ai_engine.FridgeRecipesRequest(
        items=[ai_engine.FridgeItemInput(name="Blanc de poulet", quantity="300g")],
        persons=1,
        strict_mode=True,
        flavor_profile="sale",
    )
    fridge_res = ai_engine.generate_fridge_recipes(fridge_req, db_path=test_db, llm_fn=spy_fridge)
    assert fridge_res.used_fallback is False
    assert "5 et 8 étapes" in captured_fridge_prompts[0]
    assert "chef_tip" in captured_fridge_prompts[0]
    assert "Mode STRICT 100% FRIGO" in captured_fridge_prompts[0]
    assert fridge_res.recipes[0].chef_tip == "Laisser reposer 3 min."
