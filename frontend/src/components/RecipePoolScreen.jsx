import { useMemo, useState } from "react";
import {
  Wand2,
  ShoppingBag,
  Plus,
  Minus,
  Search,
  Utensils,
  ArrowRight,
  RefreshCw,
  Bookmark,
} from "lucide-react";

function BorderlessPhoto({ src, alt }) {
  const [failed, setFailed] = useState(false);

  return (
    <div className="aspect-[4/3] w-full overflow-hidden rounded-2xl bg-[#EFECE5]">
      {!failed && src ? (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setFailed(true)}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
        />
      ) : (
        <div className="flex h-full w-full items-center justify-center text-[#6B6860]">
          <Utensils className="h-6 w-6" strokeWidth={1.5} />
        </div>
      )}
    </div>
  );
}

export default function RecipePoolScreen({
  recipes,
  config,
  selectedPlan,
  setSelectedPlan,
  onSelectRecipe,
  onGoShopping,
  onGoConfig,
  onRegenerate,
  isGenerating = false,
  meta,
  isRecipeFavorited,
  onToggleFavorite,
}) {
  const [search, setSearch] = useState("");
  const [mealFilter, setMealFilter] = useState("Tous");
  const [sortBy, setSortBy] = useState("default");

  const targetMeals = config.meal_slots.length || 14;
  const hasBreakfast = recipes.some((r) => r.meal_type === "Petit-déjeuner");
  const mealTabs = hasBreakfast
    ? ["Tous", "Petit-déjeuner", "Déjeuner", "Dîner"]
    : ["Tous", "Déjeuner", "Dîner"];

  const stats = useMemo(() => {
    let totalCost = 0;
    let totalPortionsCount = 0;
    let totalKcal = 0;
    let totalProtein = 0;

    recipes.forEach((rec) => {
      const count = selectedPlan[rec.id] || 0;
      if (count > 0) {
        totalCost += rec.total_cost * count;
        totalPortionsCount += count;
        totalKcal += rec.kcal_per_portion * count;
        totalProtein += rec.protein_per_portion * count;
      }
    });

    const distinctDays = Math.max(1, new Set(config.meal_slots.map((s) => s.day)).size || 7);
    const avgKcalPerDay = totalPortionsCount > 0 ? Math.round(totalKcal / distinctDays) : 0;
    const avgProteinPerDay = totalPortionsCount > 0 ? Math.round(totalProtein / distinctDays) : 0;

    return {
      totalCost: Math.round(totalCost * 100) / 100,
      totalPortionsCount,
      avgKcalPerDay,
      avgProteinPerDay,
    };
  }, [recipes, selectedPlan, config.meal_slots]);

  const filteredRecipes = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = recipes.filter((r) => {
      const matchSearch =
        !q ||
        r.title.toLowerCase().includes(q) ||
        r.ingredients.some((i) => i.name.toLowerCase().includes(q));
      const matchType =
        mealFilter === "Tous" || r.meal_type.toLowerCase() === mealFilter.toLowerCase();
      return matchSearch && matchType;
    });

    if (sortBy === "price") {
      list = [...list].sort((a, b) => a.cost_per_portion - b.cost_per_portion);
    } else if (sortBy === "protein") {
      list = [...list].sort((a, b) => b.protein_per_portion - a.protein_per_portion);
    } else if (sortBy === "kcal") {
      list = [...list].sort((a, b) => a.kcal_per_portion - b.kcal_per_portion);
    } else if (sortBy === "time") {
      list = [...list].sort(
        (a, b) => a.prep_time_min + a.cook_time_min - (b.prep_time_min + b.cook_time_min)
      );
    }
    return list;
  }, [recipes, search, mealFilter, sortBy]);

  const updateCount = (recipeId, delta) => {
    setSelectedPlan((prev) => {
      const next = Math.max(0, (prev[recipeId] || 0) + delta);
      const copy = { ...prev };
      if (next === 0) delete copy[recipeId];
      else copy[recipeId] = next;
      return copy;
    });
  };

  const handleAutoFill = () => {
    if (!recipes.length) return;
    const sorted = [...recipes].sort((a, b) => {
      const scoreA = a.protein_per_portion / Math.max(0.5, a.cost_per_portion);
      const scoreB = b.protein_per_portion / Math.max(0.5, b.cost_per_portion);
      return scoreB - scoreA;
    });

    const nextPlan = {};
    let remaining = targetMeals;
    let currentCost = 0;
    let idx = 0;
    const budget = Number(config.weekly_budget) || 70;

    while (remaining > 0 && idx < sorted.length * 4) {
      const candidate = sorted[idx % sorted.length];
      if (currentCost + candidate.total_cost <= budget || remaining === targetMeals) {
        nextPlan[candidate.id] = (nextPlan[candidate.id] || 0) + 1;
        currentCost += candidate.total_cost;
        remaining -= 1;
      } else {
        const cheapest = [...recipes].sort((a, b) => a.total_cost - b.total_cost)[0];
        nextPlan[cheapest.id] = (nextPlan[cheapest.id] || 0) + 1;
        currentCost += cheapest.total_cost;
        remaining -= 1;
      }
      idx += 1;
    }

    setSelectedPlan(nextPlan);
  };

  if (!recipes.length) {
    return (
      <div className="py-16 text-center">
        <Utensils className="mx-auto h-6 w-6 text-[#6B6860]" strokeWidth={1.5} />
        <h1 className="mt-4 font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413]">
          Aucune recette préparée
        </h1>
        <p className="mt-2 text-sm text-[#6B6860]">
          Configurez votre semaine pour générer un vivier de recettes calibrées
        </p>
        <button
          type="button"
          onClick={onGoConfig}
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-[#1F3A2E] px-6 text-sm font-medium text-[#F7F5F0]"
        >
          <span>Configurer la semaine</span>
          <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
        </button>
      </div>
    );
  }

  const numericBudget = Number(config.weekly_budget) || 70;
  const overBudget = stats.totalCost > numericBudget;

  return (
    <div className="space-y-10">
      {/* Editorial Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-widest text-[#6B6860]">
            {config.store} · {config.persons} {config.persons > 1 ? "personnes" : "personne"}
          </p>
          <h1 className="font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413] md:text-4xl">
            Vivier de {recipes.length} recettes
          </h1>
        </div>
        {meta?.target_kcal_per_meal && (
          <p className="text-xs tabular-nums text-[#6B6860]">
            Cible : ~{Math.round(meta.target_kcal_per_meal)} kcal / repas
          </p>
        )}
      </div>

      {/* Sticky Minimal Tracker Bar */}
      <div className="sticky top-14 z-20 -mx-5 border-y border-[#E4E0D8] bg-[#F7F5F0]/90 px-5 py-4 backdrop-blur-md md:-mx-8 md:px-8">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-[#6B6860]">Créneaux</div>
            <div className="mt-0.5 font-serif text-xl font-medium tabular-nums text-[#141413]">
              {stats.totalPortionsCount}{" "}
              <span className="font-sans text-xs font-normal text-[#6B6860]">
                / {targetMeals}
              </span>
            </div>
          </div>

          <div>
            <div className="text-[11px] uppercase tracking-wider text-[#6B6860]">Budget</div>
            <div
              className={`mt-0.5 font-serif text-xl font-medium tabular-nums ${
                overBudget ? "text-[#B43E2F]" : "text-[#1F3A2E]"
              }`}
            >
              {stats.totalCost.toFixed(2).replace(".", ",")} €{" "}
              <span className="font-sans text-xs font-normal text-[#6B6860]">
                / {numericBudget} €
              </span>
            </div>
          </div>

          <div>
            <div className="text-[11px] uppercase tracking-wider text-[#6B6860]">
              Moy. kcal / j
            </div>
            <div className="mt-0.5 font-serif text-xl font-medium tabular-nums text-[#141413]">
              {stats.avgKcalPerDay}{" "}
              <span className="font-sans text-xs font-normal text-[#6B6860]">
                / {config.target_kcal_per_day}
              </span>
            </div>
          </div>

          <div>
            <div className="text-[11px] uppercase tracking-wider text-[#6B6860]">
              Moy. prot / j
            </div>
            <div className="mt-0.5 font-serif text-xl font-medium tabular-nums text-[#141413]">
              {stats.avgProteinPerDay} g{" "}
              <span className="font-sans text-xs font-normal text-[#6B6860]">
                / {config.min_protein_per_day} g
              </span>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={onRegenerate}
            disabled={isGenerating}
            className="inline-flex h-9 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-4 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#6B6860] disabled:opacity-45"
          >
            <RefreshCw className="h-3.5 w-3.5 text-[#6B6860]" strokeWidth={1.5} />
            <span>{isGenerating ? "Génération" : "Régénérer d'autres idées"}</span>
          </button>

          <button
            type="button"
            onClick={handleAutoFill}
            className="inline-flex h-9 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-4 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#6B6860]"
          >
            <Wand2 className="h-3.5 w-3.5 text-[#6B6860]" strokeWidth={1.5} />
            <span>Remplir automatiquement</span>
          </button>

          <button
            type="button"
            onClick={onGoShopping}
            disabled={stats.totalPortionsCount === 0}
            className="ml-auto inline-flex h-9 items-center gap-2 rounded-full bg-[#1F3A2E] px-5 text-xs font-medium text-[#F7F5F0] transition-transform duration-150 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ShoppingBag className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Liste de courses ({stats.totalPortionsCount})</span>
          </button>
        </div>
      </div>

      {/* Filters & Search */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex gap-2 overflow-x-auto pb-1 sm:pb-0">
          {mealTabs.map((t) => {
            const active = mealFilter === t;
            return (
              <button
                key={t}
                type="button"
                onClick={() => setMealFilter(t)}
                className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  active
                    ? "bg-[#141413] text-[#F7F5F0]"
                    : "text-[#6B6860] hover:bg-[#EFECE5] hover:text-[#141413]"
                }`}
              >
                {t}
              </button>
            );
          })}
        </div>

        <div className="flex flex-1 gap-2 sm:max-w-sm">
          <div className="relative flex-1">
            <Search
              className="absolute left-3.5 top-2.5 h-4 w-4 text-[#6B6860]"
              strokeWidth={1.5}
            />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filtrer"
              className="h-9 w-full rounded-full border border-[#E4E0D8] bg-[#FFFFFF] pl-9 pr-4 text-xs text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:outline-none"
            />
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="h-9 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-3 text-xs font-medium text-[#141413] focus:border-[#1F3A2E] focus:outline-none"
          >
            <option value="default">Tri : Défaut</option>
            <option value="price">Prix croissant</option>
            <option value="protein">Protéines max</option>
            <option value="kcal">Calories croissantes</option>
            <option value="time">Plus rapides</option>
          </select>
        </div>
      </div>

      {/* Borderless NYT Cooking Recipe Grid */}
      <div className="grid grid-cols-1 gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
        {filteredRecipes.map((rec) => {
          const count = selectedPlan[rec.id] || 0;
          const totalMin = rec.prep_time_min + rec.cook_time_min;
          return (
            <article key={rec.id} className="group relative flex flex-col">
              {/* Photo + Single Floating Frosted-Glass Control */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => onSelectRecipe(rec)}
                  className="block w-full text-left focus-visible:outline-none"
                >
                  <BorderlessPhoto src={rec.image_url} alt={rec.title} />
                </button>

                {onToggleFavorite && (
                  <button
                    type="button"
                    onClick={() => onToggleFavorite(rec)}
                    aria-label={
                      isRecipeFavorited?.(rec)
                        ? `Retirer ${rec.title} du carnet`
                        : `Enregistrer ${rec.title} dans le carnet`
                    }
                    className="absolute left-3 top-3 flex h-8 w-8 items-center justify-center rounded-full border border-[#E4E0D8]/70 bg-white/85 text-[#141413] backdrop-blur-md transition-colors duration-150 hover:bg-white"
                  >
                    <Bookmark
                      className={`h-3.5 w-3.5 ${
                        isRecipeFavorited?.(rec)
                          ? "fill-[#1F3A2E] text-[#1F3A2E]"
                          : "text-[#141413]"
                      }`}
                      strokeWidth={1.5}
                    />
                  </button>
                )}

                <div className="absolute right-3 top-3">
                  {count === 0 ? (
                    <button
                      type="button"
                      onClick={() => updateCount(rec.id, 1)}
                      aria-label={`Ajouter ${rec.title}`}
                      className="flex h-8 w-8 items-center justify-center rounded-full border border-[#E4E0D8]/70 bg-white/85 text-[#141413] backdrop-blur-md transition-transform duration-150 hover:bg-white active:scale-[0.96]"
                    >
                      <Plus className="h-4 w-4" strokeWidth={1.5} />
                    </button>
                  ) : (
                    <div className="inline-flex items-center gap-1.5 rounded-full border border-[#1F3A2E]/20 bg-white/90 px-1.5 py-1 backdrop-blur-md">
                      <button
                        type="button"
                        onClick={() => updateCount(rec.id, -1)}
                        aria-label="Retirer une portion"
                        className="flex h-6 w-6 items-center justify-center rounded-full text-[#141413] hover:bg-[#EFECE5]"
                      >
                        <Minus className="h-3 w-3" strokeWidth={1.5} />
                      </button>
                      <span className="min-w-[1.25rem] text-center text-xs font-semibold tabular-nums text-[#1F3A2E]">
                        {count}
                      </span>
                      <button
                        type="button"
                        onClick={() => updateCount(rec.id, 1)}
                        aria-label="Ajouter une portion"
                        className="flex h-6 w-6 items-center justify-center rounded-full bg-[#1F3A2E] text-[#F7F5F0]"
                      >
                        <Plus className="h-3 w-3" strokeWidth={1.5} />
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* Directly below photo: Minimal Meta + Fraunces Title */}
              <button
                type="button"
                onClick={() => onSelectRecipe(rec)}
                className="mt-3 block text-left"
              >
                <div className="flex flex-wrap items-center gap-x-2 text-[11px] font-medium uppercase tracking-wider tabular-nums text-[#6B6860]">
                  <span>
                    {totalMin} MIN · {Math.round(rec.kcal_per_portion)} KCAL ·{" "}
                    {Math.round(rec.protein_per_portion)}G PROT ·{" "}
                    {rec.cost_per_portion.toFixed(2).replace(".", ",")} €/PERS
                  </span>
                  {rec.is_favorite_injected && (
                    <span className="text-[#1F3A2E]">· Favori</span>
                  )}
                </div>
                <h3 className="mt-1.5 line-clamp-2 font-serif text-[19px] font-medium leading-snug tracking-[-0.02em] text-[#141413] transition-colors duration-150 group-hover:text-[#1F3A2E]">
                  {rec.title}
                </h3>
              </button>
            </article>
          );
        })}
      </div>
    </div>
  );
}
