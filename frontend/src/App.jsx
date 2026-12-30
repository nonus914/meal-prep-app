import { useEffect, useState } from "react";
import {
  SlidersHorizontal,
  UtensilsCrossed,
  ShoppingBag,
  Refrigerator,
  Bookmark,
} from "lucide-react";
import {
  createProfile,
  deleteFavorite,
  deleteProfile,
  fetchFavorites,
  fetchIngredients,
  fetchProfiles,
  fetchStores,
  generateRecipes,
  saveFavorite,
  updateProfile,
} from "./api.js";
import ConfigScreen from "./components/ConfigScreen.jsx";
import RecipePoolScreen from "./components/RecipePoolScreen.jsx";
import RecipeDetailScreen from "./components/RecipeDetailScreen.jsx";
import ShoppingListScreen from "./components/ShoppingListScreen.jsx";
import FridgeScreen from "./components/FridgeScreen.jsx";
import FavoritesScreen from "./components/FavoritesScreen.jsx";

const LAST_CONFIG_STORAGE_KEY = "mealprep_last_config_v1";
const RECENT_TITLES_STORAGE_KEY = "mealprep_recent_titles_v1";

const DEFAULT_STORES = [
  { name: "Lidl", price_multiplier: 0.85 },
  { name: "Aldi", price_multiplier: 0.87 },
  { name: "Leclerc", price_multiplier: 0.93 },
  { name: "Intermarché", price_multiplier: 0.98 },
  { name: "Auchan", price_multiplier: 1.02 },
  { name: "Carrefour", price_multiplier: 1.05 },
];

const DEFAULT_SLOTS = [
  "Lundi",
  "Mardi",
  "Mercredi",
  "Jeudi",
  "Vendredi",
  "Samedi",
  "Dimanche",
].flatMap((day) => [
  { day, meal_type: "Déjeuner" },
  { day, meal_type: "Dîner" },
]);

const DEFAULT_CONFIG = {
  store: "Leclerc",
  weekly_budget: 70,
  persons: 2,
  meal_slots: DEFAULT_SLOTS,
  target_kcal_per_day: 2000,
  min_protein_per_day: 110,
};

function loadInitialState() {
  try {
    const raw = localStorage.getItem(LAST_CONFIG_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        config: { ...DEFAULT_CONFIG, ...(parsed.config || {}) },
        foodPrefs: parsed.foodPrefs || {},
      };
    }
  } catch {
    // ignore storage errors
  }
  return { config: DEFAULT_CONFIG, foodPrefs: {} };
}

function loadRecentTitles() {
  try {
    const raw = localStorage.getItem(RECENT_TITLES_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed.slice(-40);
    }
  } catch {
    // ignore storage errors
  }
  return [];
}

export default function App() {
  const initial = loadInitialState();

  const [screen, setScreen] = useState("config");
  const [stores, setStores] = useState(DEFAULT_STORES);
  const [ingredients, setIngredients] = useState([]);
  const [config, setConfig] = useState(initial.config);
  const [foodPrefs, setFoodPrefs] = useState(initial.foodPrefs);

  const [profiles, setProfiles] = useState([]);
  const [activeProfileId, setActiveProfileId] = useState(null);
  const [profileBusy, setProfileBusy] = useState(false);
  const [favorites, setFavorites] = useState([]);
  const [preselectedFavoriteIds, setPreselectedFavoriteIds] = useState([]);

  const [recipes, setRecipes] = useState([]);
  const [recentTitles, setRecentTitles] = useState(loadRecentTitles);
  const [generationMeta, setGenerationMeta] = useState(null);
  const [selectedPlan, setSelectedPlan] = useState({});
  const [activeRecipe, setActiveRecipe] = useState(null);
  const [activeRecipeOrigin, setActiveRecipeOrigin] = useState("pool");
  const [checkedItems, setCheckedItems] = useState({});
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchStores()
      .then((res) => {
        if (res?.stores?.length) setStores(res.stores);
      })
      .catch(() => {});

    fetchIngredients()
      .then((res) => {
        if (res?.ingredients?.length) setIngredients(res.ingredients);
      })
      .catch(() => {});

    fetchProfiles()
      .then((res) => {
        if (res?.profiles) setProfiles(res.profiles);
      })
      .catch(() => {});

    fetchFavorites()
      .then((res) => {
        if (res?.favorites) setFavorites(res.favorites);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(
        LAST_CONFIG_STORAGE_KEY,
        JSON.stringify({ config, foodPrefs })
      );
    } catch {
      // ignore storage errors
    }
  }, [config, foodPrefs]);

  useEffect(() => {
    try {
      localStorage.setItem(
        RECENT_TITLES_STORAGE_KEY,
        JSON.stringify(recentTitles.slice(-40))
      );
    } catch {
      // ignore storage errors
    }
  }, [recentTitles]);

  const handleSelectProfile = (profileId) => {
    setActiveProfileId(profileId);
    if (!profileId) return;
    const found = profiles.find((p) => p.id === profileId);
    if (found?.config) {
      setConfig({ ...DEFAULT_CONFIG, ...(found.config.config || found.config) });
      if (found.config.foodPrefs) {
        setFoodPrefs(found.config.foodPrefs);
      }
    }
  };

  const handleSaveNewProfile = async (name) => {
    setProfileBusy(true);
    try {
      const res = await createProfile(name, { config, foodPrefs });
      if (res?.profile) {
        setProfiles((prev) => [res.profile, ...prev]);
        setActiveProfileId(res.profile.id);
      }
    } catch (err) {
      setError(err.message || "Impossible d'enregistrer le profil");
    } finally {
      setProfileBusy(false);
    }
  };

  const handleUpdateProfile = async () => {
    if (!activeProfileId) return;
    const current = profiles.find((p) => p.id === activeProfileId);
    if (!current) return;
    setProfileBusy(true);
    try {
      const res = await updateProfile(activeProfileId, current.name, { config, foodPrefs });
      if (res?.profile) {
        setProfiles((prev) =>
          prev.map((p) => (p.id === activeProfileId ? res.profile : p))
        );
      }
    } catch (err) {
      setError(err.message || "Impossible de mettre à jour le profil");
    } finally {
      setProfileBusy(false);
    }
  };

  const handleDeleteProfile = async () => {
    if (!activeProfileId) return;
    setProfileBusy(true);
    try {
      await deleteProfile(activeProfileId);
      setProfiles((prev) => prev.filter((p) => p.id !== activeProfileId));
      setActiveProfileId(null);
    } catch (err) {
      setError(err.message || "Impossible de supprimer le profil");
    } finally {
      setProfileBusy(false);
    }
  };

  const isRecipeFavorited = (recipe) => {
    if (!recipe?.title) return false;
    const target = recipe.title.trim().toLowerCase();
    return favorites.some((f) => f.title.trim().toLowerCase() === target);
  };

  const handleToggleFavorite = async (recipe) => {
    if (!recipe?.title) return;
    const target = recipe.title.trim().toLowerCase();
    const existing = favorites.find((f) => f.title.trim().toLowerCase() === target);
    try {
      if (existing) {
        await deleteFavorite(existing.favorite_id);
        setFavorites((prev) =>
          prev.filter((f) => f.favorite_id !== existing.favorite_id)
        );
        setPreselectedFavoriteIds((prev) =>
          prev.filter((id) => id !== existing.favorite_id)
        );
      } else {
        const res = await saveFavorite(recipe);
        if (res?.favorite) {
          setFavorites((prev) => [
            res.favorite,
            ...prev.filter((f) => f.favorite_id !== res.favorite.favorite_id),
          ]);
        }
      }
    } catch (err) {
      setError(err.message || "Impossible de mettre à jour le carnet");
    }
  };

  const handleDeleteFavorite = async (favoriteId) => {
    try {
      await deleteFavorite(favoriteId);
      setFavorites((prev) => prev.filter((f) => f.favorite_id !== favoriteId));
      setPreselectedFavoriteIds((prev) => prev.filter((id) => id !== favoriteId));
    } catch (err) {
      setError(err.message || "Impossible de supprimer ce favori");
    }
  };

  const handleTogglePreselectFavorite = (favoriteId) => {
    setPreselectedFavoriteIds((prev) => {
      if (prev.includes(favoriteId)) {
        return prev.filter((id) => id !== favoriteId);
      }
      if (prev.length >= 3) return prev;
      return [...prev, favoriteId];
    });
  };

  const runRecipeGeneration = async (excludeTitles = []) => {
    setIsGenerating(true);
    setError("");

    const favorite_foods = Object.entries(foodPrefs)
      .filter(([, state]) => state === "like")
      .map(([name]) => name);
    const excluded_foods = Object.entries(foodPrefs)
      .filter(([, state]) => state === "dislike")
      .map(([name]) => name);

    const preselectedFavs = favorites.filter((f) =>
      preselectedFavoriteIds.includes(f.favorite_id)
    );
    const mergedExcludeTitles = Array.from(
      new Set([
        ...excludeTitles,
        ...preselectedFavs.map((f) => f.title),
      ])
    );

    try {
      const res = await generateRecipes({
        ...config,
        diets: [],
        servings: config.persons,
        persons: config.persons,
        favorite_foods,
        excluded_foods,
        custom_likes: favorite_foods,
        custom_dislikes: excluded_foods,
        exclude_recipe_titles: mergedExcludeTitles,
      });

      const persons = Number(config.persons) || 1;
      const injectedFavorites = preselectedFavs.map((fav) => {
        const rec = fav.recipe || {};
        const scaledIngredients = (rec.ingredients || []).map((ing) => {
          const gramsPerPortion = Number(ing.grams_per_portion) || 0;
          const costPerPortion = Number(ing.cost_per_portion) || 0;
          return {
            ...ing,
            total_grams: Math.round(gramsPerPortion * persons * 10) / 10,
            total_cost: Math.round(costPerPortion * persons * 100) / 100,
          };
        });
        const costPerPortion = Number(rec.cost_per_portion) || 0;
        return {
          ...rec,
          id: `fav-${fav.favorite_id}`,
          servings: persons,
          persons,
          ingredients: scaledIngredients,
          total_cost: Math.round(costPerPortion * persons * 100) / 100,
          is_favorite_injected: true,
        };
      });

      const generatedRecipes = res.recipes || [];
      const nextRecipes = [...injectedFavorites, ...generatedRecipes];
      const initialPlan = {};
      injectedFavorites.forEach((favRec) => {
        initialPlan[favRec.id] = 1;
      });

      setRecipes(nextRecipes);
      setRecentTitles((prev) => {
        const merged = [...prev, ...generatedRecipes.map((r) => r.title)];
        return Array.from(new Set(merged)).slice(-40);
      });
      setGenerationMeta({
        attempts_used: res.attempts_used,
        used_fallback: res.used_fallback,
        fallback_reason: res.fallback_reason,
        target_kcal_per_meal: res.target_kcal_per_meal,
        min_protein_per_meal: res.min_protein_per_meal,
      });
      setSelectedPlan(initialPlan);
      setCheckedItems({});
      setActiveRecipe(nextRecipes[0] || null);
      setActiveRecipeOrigin("pool");
      setScreen("pool");
    } catch (err) {
      setError(err.message || "Erreur lors de la génération des recettes");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleGenerate = () => runRecipeGeneration([]);
  const handleRegenerate = () => runRecipeGeneration(recentTitles);

  const updatePlanCount = (recipeId, delta) => {
    setSelectedPlan((prev) => {
      const next = Math.max(0, (prev[recipeId] || 0) + delta);
      const copy = { ...prev };
      if (next === 0) delete copy[recipeId];
      else copy[recipeId] = next;
      return copy;
    });
  };

  const plannedTotal = Object.values(selectedPlan).reduce((acc, n) => acc + n, 0);
  const profileExclusions = Object.entries(foodPrefs)
    .filter(([, state]) => state === "dislike")
    .map(([name]) => name);

  const isFridgeSection =
    screen === "fridge" || (screen === "detail" && activeRecipeOrigin === "fridge");
  const isCarnetSection =
    screen === "favorites" || (screen === "detail" && activeRecipeOrigin === "favorites");

  const weekSubLinks = [
    { id: "config", label: "Configuration" },
    { id: "pool", label: recipes.length ? `Recettes (${recipes.length})` : "Recettes" },
    { id: "shopping", label: plannedTotal ? `Courses (${plannedTotal})` : "Courses" },
  ];

  const mobileNavItems = [
    { id: "config", label: "Config", icon: SlidersHorizontal },
    { id: "pool", label: "Recettes", icon: UtensilsCrossed },
    { id: "shopping", label: "Courses", icon: ShoppingBag },
    { id: "fridge", label: "Frigo", icon: Refrigerator },
    { id: "favorites", label: "Carnet", icon: Bookmark },
  ];

  return (
    <div className="min-h-screen bg-[#F7F5F0] text-[#141413]">
      {/* Compact Editorial Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#E4E0D8] bg-[#F7F5F0]/85 backdrop-blur-md">
        <div className="mx-auto grid h-14 max-w-5xl grid-cols-2 items-center px-5 md:grid-cols-3 md:px-8">
          <button
            type="button"
            onClick={() => setScreen("config")}
            className="justify-self-start font-serif text-xl font-semibold tracking-[-0.02em] text-[#141413]"
          >
            MealPrep
          </button>

          {/* Center Segmented Switcher */}
          <div className="justify-self-end md:justify-self-center">
            <div className="inline-flex items-center rounded-full border border-[#E4E0D8] bg-[#EFECE5] p-0.5">
              <button
                type="button"
                onClick={() =>
                  setScreen(
                    recipes.length && (isFridgeSection || isCarnetSection)
                      ? "pool"
                      : isFridgeSection || isCarnetSection
                      ? "config"
                      : screen
                  )
                }
                className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors duration-150 ${
                  !isFridgeSection && !isCarnetSection
                    ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                    : "text-[#6B6860] hover:text-[#141413]"
                }`}
              >
                Semaine
              </button>
              <button
                type="button"
                onClick={() => setScreen("fridge")}
                className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors duration-150 ${
                  isFridgeSection
                    ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                    : "text-[#6B6860] hover:text-[#141413]"
                }`}
              >
                Mon Frigo
              </button>
              <button
                type="button"
                onClick={() => setScreen("favorites")}
                className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors duration-150 ${
                  isCarnetSection
                    ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                    : "text-[#6B6860] hover:text-[#141413]"
                }`}
              >
                Carnet{favorites.length > 0 ? ` (${favorites.length})` : ""}
              </button>
            </div>
          </div>

          {/* Quiet Desktop Sub-links */}
          <nav
            className="hidden items-center justify-self-end gap-5 md:flex"
            aria-label="Navigation semaine"
          >
            {!isFridgeSection &&
              !isCarnetSection &&
              weekSubLinks.map((item) => {
                const active = screen === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setScreen(item.id)}
                    className={`text-xs font-medium transition-colors duration-150 ${
                      active
                        ? "text-[#1F3A2E] underline decoration-[#1F3A2E]/40 underline-offset-4"
                        : "text-[#6B6860] hover:text-[#141413]"
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
          </nav>
        </div>
      </header>

      {/* Generous Editorial Container */}
      <main className="mx-auto max-w-5xl px-5 py-10 pb-28 md:px-8 md:pb-16">
        <div key={screen} className="page-enter">
          {screen === "config" && (
            <ConfigScreen
              config={config}
              setConfig={setConfig}
              stores={stores}
              ingredients={ingredients}
              foodPrefs={foodPrefs}
              setFoodPrefs={setFoodPrefs}
              profiles={profiles}
              activeProfileId={activeProfileId}
              onSelectProfile={handleSelectProfile}
              onSaveNewProfile={handleSaveNewProfile}
              onUpdateProfile={handleUpdateProfile}
              onDeleteProfile={handleDeleteProfile}
              profileBusy={profileBusy}
              favorites={favorites}
              preselectedFavoriteIds={preselectedFavoriteIds}
              onTogglePreselectFavorite={handleTogglePreselectFavorite}
              onGenerate={handleGenerate}
              isGenerating={isGenerating}
              error={error}
            />
          )}

          {screen === "pool" && (
            <RecipePoolScreen
              recipes={recipes}
              config={config}
              selectedPlan={selectedPlan}
              setSelectedPlan={setSelectedPlan}
              onSelectRecipe={(rec) => {
                setActiveRecipe(rec);
                setActiveRecipeOrigin("pool");
                setScreen("detail");
              }}
              onGoShopping={() => setScreen("shopping")}
              onGoConfig={() => setScreen("config")}
              onRegenerate={handleRegenerate}
              isGenerating={isGenerating}
              meta={generationMeta}
              isRecipeFavorited={isRecipeFavorited}
              onToggleFavorite={handleToggleFavorite}
            />
          )}

          {screen === "fridge" && (
            <FridgeScreen
              ingredients={ingredients}
              defaultPersons={config.persons}
              profileExclusions={profileExclusions}
              onSelectRecipe={(rec) => {
                setActiveRecipe(rec);
                setActiveRecipeOrigin("fridge");
                setScreen("detail");
              }}
              isRecipeFavorited={isRecipeFavorited}
              onToggleFavorite={handleToggleFavorite}
            />
          )}

          {screen === "favorites" && (
            <FavoritesScreen
              favorites={favorites}
              preselectedFavoriteIds={preselectedFavoriteIds}
              onTogglePreselectFavorite={handleTogglePreselectFavorite}
              onDeleteFavorite={handleDeleteFavorite}
              onSelectRecipe={(rec) => {
                setActiveRecipe(rec);
                setActiveRecipeOrigin("favorites");
                setScreen("detail");
              }}
              onGoConfig={() => setScreen("config")}
            />
          )}

          {screen === "detail" && (
            <RecipeDetailScreen
              recipe={activeRecipe}
              persons={activeRecipeOrigin === "fridge" ? activeRecipe?.persons : config.persons}
              countInPlan={activeRecipe ? selectedPlan[activeRecipe.id] || 0 : 0}
              onUpdatePlan={updatePlanCount}
              onBack={() =>
                setScreen(
                  activeRecipeOrigin === "fridge"
                    ? "fridge"
                    : activeRecipeOrigin === "favorites"
                    ? "favorites"
                    : "pool"
                )
              }
              backLabel={
                activeRecipeOrigin === "fridge"
                  ? "Retour à Mon Frigo"
                  : activeRecipeOrigin === "favorites"
                  ? "Retour à Mon Carnet"
                  : "Retour aux recettes"
              }
              hideWeekPlanner={
                activeRecipeOrigin === "fridge" || activeRecipeOrigin === "favorites"
              }
              isFavorite={isRecipeFavorited(activeRecipe)}
              onToggleFavorite={handleToggleFavorite}
            />
          )}

          {screen === "shopping" && (
            <ShoppingListScreen
              config={config}
              recipes={recipes}
              selectedPlan={selectedPlan}
              checkedItems={checkedItems}
              setCheckedItems={setCheckedItems}
              onGoPool={() => setScreen("pool")}
            />
          )}
        </div>
      </main>

      {/* Mobile Floating Frosted-Glass Pill Bar */}
      <nav
        className="fixed bottom-4 left-1/2 z-30 flex -translate-x-1/2 items-center gap-1 rounded-full border border-[#E4E0D8] bg-white/80 px-2 py-1.5 shadow-sm backdrop-blur-xl md:hidden"
        aria-label="Navigation mobile"
      >
        {mobileNavItems.map((item) => {
          const Icon = item.icon;
          const active =
            item.id === "fridge"
              ? isFridgeSection
              : item.id === "favorites"
              ? isCarnetSection
              : screen === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setScreen(item.id)}
              className={`flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-medium transition-colors duration-150 ${
                active
                  ? "bg-[#1F3A2E] text-[#F7F5F0]"
                  : "text-[#6B6860] hover:text-[#141413]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
