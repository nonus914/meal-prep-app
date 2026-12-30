import { useEffect, useState } from "react";
import { SlidersHorizontal, UtensilsCrossed, BookOpen, ShoppingBag } from "lucide-react";
import { fetchIngredients, fetchStores, generateRecipes } from "./api.js";
import ConfigScreen from "./components/ConfigScreen.jsx";
import RecipePoolScreen from "./components/RecipePoolScreen.jsx";
import RecipeDetailScreen from "./components/RecipeDetailScreen.jsx";
import ShoppingListScreen from "./components/ShoppingListScreen.jsx";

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

export default function App() {
  const [screen, setScreen] = useState("config");
  const [stores, setStores] = useState(DEFAULT_STORES);
  const [ingredients, setIngredients] = useState([]);
  const [config, setConfig] = useState({
    store: "Leclerc",
    weekly_budget: 70,
    persons: 2,
    meal_slots: DEFAULT_SLOTS,
    target_kcal_per_day: 2000,
    min_protein_per_day: 110,
    diets: [],
  });
  const [foodPrefs, setFoodPrefs] = useState({});

  const [recipes, setRecipes] = useState([]);
  const [generationMeta, setGenerationMeta] = useState(null);
  const [selectedPlan, setSelectedPlan] = useState({});
  const [activeRecipe, setActiveRecipe] = useState(null);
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
  }, []);

  const handleGenerate = async () => {
    setIsGenerating(true);
    setError("");

    const favorite_foods = Object.entries(foodPrefs)
      .filter(([, state]) => state === "like")
      .map(([name]) => name);
    const excluded_foods = Object.entries(foodPrefs)
      .filter(([, state]) => state === "dislike")
      .map(([name]) => name);

    try {
      const res = await generateRecipes({
        ...config,
        servings: config.persons,
        persons: config.persons,
        favorite_foods,
        excluded_foods,
      });
      setRecipes(res.recipes || []);
      setGenerationMeta({
        attempts_used: res.attempts_used,
        used_fallback: res.used_fallback,
        fallback_reason: res.fallback_reason,
        target_kcal_per_meal: res.target_kcal_per_meal,
        min_protein_per_meal: res.min_protein_per_meal,
      });
      setSelectedPlan({});
      setCheckedItems({});
      setActiveRecipe(res.recipes?.[0] || null);
      setScreen("pool");
    } catch (err) {
      setError(err.message || "Erreur lors de la génération des recettes.");
    } finally {
      setIsGenerating(false);
    }
  };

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

  const navItems = [
    { id: "config", label: "Configurer", icon: SlidersHorizontal },
    { id: "pool", label: recipes.length ? `Recettes (${recipes.length})` : "Recettes", icon: UtensilsCrossed },
    { id: "detail", label: "Fiche", icon: BookOpen },
    { id: "shopping", label: plannedTotal ? `Courses (${plannedTotal})` : "Courses", icon: ShoppingBag },
  ];

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-[#18181B]">
      {/* Minimal Editorial Header */}
      <header className="sticky top-0 z-30 border-b border-[#ECEAE4] bg-[#FAF9F6]/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setScreen("config")}
            className="flex items-center gap-2.5 text-left"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1B4332] text-xs font-bold tracking-tight text-white">
              MP
            </span>
            <div>
              <span className="text-sm font-bold tracking-tight text-[#18181B]">MealPrep</span>
              <span className="ml-1.5 text-xs font-medium text-[#71717A]">FR</span>
            </div>
          </button>

          <nav className="hidden items-center gap-1 rounded-full border border-[#ECEAE4] bg-white p-1 shadow-sm md:flex">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = screen === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setScreen(item.id)}
                  className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-[#1B4332] text-white"
                      : "text-[#71717A] hover:text-[#18181B]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-5xl px-4 pt-6 sm:px-6 sm:pt-8">
        {screen === "config" && (
          <ConfigScreen
            config={config}
            setConfig={setConfig}
            stores={stores}
            ingredients={ingredients}
            foodPrefs={foodPrefs}
            setFoodPrefs={setFoodPrefs}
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
              setScreen("detail");
            }}
            onGoShopping={() => setScreen("shopping")}
            onGoConfig={() => setScreen("config")}
            meta={generationMeta}
          />
        )}

        {screen === "detail" && (
          <RecipeDetailScreen
            recipe={activeRecipe}
            persons={config.persons}
            countInPlan={activeRecipe ? selectedPlan[activeRecipe.id] || 0 : 0}
            onUpdatePlan={updatePlanCount}
            onBack={() => setScreen("pool")}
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
      </main>

      {/* Mobile Bottom Tab Bar */}
      <nav className="fixed bottom-0 left-0 right-0 z-30 border-t border-[#ECEAE4] bg-white/95 backdrop-blur-md md:hidden">
        <div className="grid grid-cols-4">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = screen === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setScreen(item.id)}
                className={`flex flex-col items-center justify-center gap-1 py-2.5 text-[11px] font-semibold transition ${
                  active ? "text-[#1B4332]" : "text-[#71717A]"
                }`}
              >
                <Icon className="h-5 w-5" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
