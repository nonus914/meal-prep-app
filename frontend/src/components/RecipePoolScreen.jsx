import { useMemo, useState } from "react";
import {
  Wand2,
  ShoppingBag,
  Clock,
  Plus,
  Minus,
  Search,
  Sparkles,
  Utensils,
} from "lucide-react";

function RecipeCardImage({ src, alt, children }) {
  const [failed, setFailed] = useState(false);

  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#F3F1EB]">
      {!failed && src ? (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setFailed(true)}
          className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
        />
      ) : (
        <div className="flex h-full w-full items-center justify-center text-[#A1A1AA]">
          <Utensils className="h-8 w-8" />
        </div>
      )}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/55 via-black/10 to-transparent" />
      {children}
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
  meta,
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
      <div className="rounded-2xl border border-[#ECEAE4] bg-white p-10 text-center shadow-sm">
        <Sparkles className="mx-auto h-9 w-9 text-[#1B4332]" />
        <h2 className="mt-3 text-lg font-bold text-[#18181B]">Aucune recette générée</h2>
        <p className="mt-1 text-sm text-[#71717A]">
          Configure tes préférences pour générer un vivier de 20+ recettes adaptées.
        </p>
        <button
          type="button"
          onClick={onGoConfig}
          className="mt-5 rounded-full bg-[#1B4332] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#143326]"
        >
          Configurer ma semaine
        </button>
      </div>
    );
  }

  const numericBudget = Number(config.weekly_budget) || 70;
  const budgetPct = Math.min(100, Math.round((stats.totalCost / numericBudget) * 100));
  const overBudget = stats.totalCost > numericBudget;

  return (
    <div className="space-y-6 pb-28 md:pb-14">
      {/* Sticky Progress Bar */}
      <div className="sticky top-[68px] z-20 rounded-2xl border border-[#ECEAE4] bg-white/95 p-4 shadow-sm backdrop-blur-md">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
              Créneaux remplis
            </div>
            <div className="mt-0.5 text-base font-extrabold text-[#18181B]">
              {stats.totalPortionsCount}{" "}
              <span className="text-xs font-medium text-[#71717A]">/ {targetMeals}</span>
            </div>
          </div>

          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
              Budget utilisé
            </div>
            <div
              className={`mt-0.5 text-base font-extrabold ${
                overBudget ? "text-[#DC2626]" : "text-[#1B4332]"
              }`}
            >
              {stats.totalCost.toFixed(2).replace(".", ",")} €{" "}
              <span className="text-xs font-medium text-[#71717A]">/ {numericBudget} €</span>
            </div>
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#EFECE6]">
              <div
                className={`h-full rounded-full transition-all ${
                  overBudget ? "bg-[#DC2626]" : "bg-[#1B4332]"
                }`}
                style={{ width: `${budgetPct}%` }}
              />
            </div>
          </div>

          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
              Moy. kcal / jour
            </div>
            <div className="mt-0.5 text-base font-extrabold text-[#18181B]">
              {stats.avgKcalPerDay}{" "}
              <span className="text-xs font-medium text-[#71717A]">
                / {config.target_kcal_per_day}
              </span>
            </div>
          </div>

          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
              Moy. protéines / jour
            </div>
            <div className="mt-0.5 text-base font-extrabold text-[#18181B]">
              {stats.avgProteinPerDay} g{" "}
              <span className="text-xs font-medium text-[#71717A]">
                / {config.min_protein_per_day} g
              </span>
            </div>
          </div>
        </div>

        <div className="mt-3.5 flex flex-wrap gap-2 border-t border-[#F3F1EB] pt-3">
          <button
            type="button"
            onClick={handleAutoFill}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-4 py-2 text-xs font-semibold text-[#18181B] transition hover:border-[#1B4332]"
          >
            <Wand2 className="h-3.5 w-3.5 text-[#1B4332]" />
            Remplir automatiquement
          </button>
          <button
            type="button"
            onClick={onGoShopping}
            disabled={stats.totalPortionsCount === 0}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-full bg-[#1B4332] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#143326] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            Liste de courses ({stats.totalPortionsCount})
          </button>
        </div>
      </div>

      {meta?.used_fallback && (
        <div className="rounded-2xl border border-[#ECEAE4] bg-white px-4 py-3 text-xs text-[#71717A]">
          Mode local actif : {recipes.length} recettes calibrées à partir de la base Ciqual SQLite
          {meta.target_kcal_per_meal ? ` (~${Math.round(meta.target_kcal_per_meal)} kcal / repas)` : ""}.
        </div>
      )}

      {/* Search, Tabs, Sort */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex gap-1.5 overflow-x-auto pb-1 sm:pb-0">
          {mealTabs.map((t) => {
            const active = mealFilter === t;
            return (
              <button
                key={t}
                type="button"
                onClick={() => setMealFilter(t)}
                className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "border-[#1B4332] bg-[#1B4332] text-white"
                    : "border-[#ECEAE4] bg-white text-[#71717A] hover:text-[#18181B]"
                }`}
              >
                {t}
              </button>
            );
          })}
        </div>

        <div className="flex flex-1 gap-2 sm:max-w-md">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-[#71717A]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher un plat ou ingrédient..."
              className="w-full rounded-full border border-[#ECEAE4] bg-white py-2 pl-9 pr-4 text-xs text-[#18181B] placeholder:text-[#A1A1AA] focus:border-[#1B4332] focus:outline-none sm:text-sm"
            />
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-full border border-[#ECEAE4] bg-white px-3.5 py-2 text-xs font-semibold text-[#18181B] focus:border-[#1B4332] focus:outline-none"
          >
            <option value="default">Tri : Défaut</option>
            <option value="price">Prix croissant</option>
            <option value="protein">Protéines max</option>
            <option value="kcal">Calories croissantes</option>
            <option value="time">Plus rapides</option>
          </select>
        </div>
      </div>

      {/* Commercial Recipe Grid */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {filteredRecipes.map((rec) => {
          const count = selectedPlan[rec.id] || 0;
          return (
            <article
              key={rec.id}
              className={`group flex flex-col overflow-hidden rounded-2xl border bg-white shadow-sm transition ${
                count > 0 ? "border-[#1B4332] ring-1 ring-[#1B4332]/20" : "border-[#ECEAE4]"
              }`}
            >
              <button
                type="button"
                onClick={() => onSelectRecipe(rec)}
                className="block w-full text-left"
              >
                <RecipeCardImage src={rec.image_url} alt={rec.title}>
                  <span className="absolute left-3 top-3 rounded-full bg-white/90 px-2.5 py-1 text-[11px] font-semibold text-[#18181B] backdrop-blur-sm">
                    {rec.meal_type}
                  </span>
                  <div className="absolute bottom-3 left-3 right-3 flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full bg-[#18181B]/75 px-2.5 py-1 text-[11px] font-semibold text-white backdrop-blur-sm">
                      {Math.round(rec.kcal_per_portion)} kcal ·{" "}
                      {Math.round(rec.protein_per_portion)}g prot ·{" "}
                      {rec.cost_per_portion.toFixed(2).replace(".", ",")} €/pers
                    </span>
                  </div>
                </RecipeCardImage>
              </button>

              <div className="flex flex-1 flex-col justify-between p-4">
                <div>
                  <button
                    type="button"
                    onClick={() => onSelectRecipe(rec)}
                    className="text-left"
                  >
                    <h3 className="line-clamp-2 text-base font-bold leading-snug text-[#18181B] group-hover:text-[#1B4332]">
                      {rec.title}
                    </h3>
                  </button>
                  <div className="mt-1.5 flex items-center gap-1.5 text-xs text-[#71717A]">
                    <Clock className="h-3.5 w-3.5" />
                    <span>{rec.prep_time_min + rec.cook_time_min} min</span>
                    <span>·</span>
                    <span>
                      {rec.total_cost.toFixed(2).replace(".", ",")} € ({config.persons} pers.)
                    </span>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between gap-2 border-t border-[#F3F1EB] pt-3">
                  <button
                    type="button"
                    onClick={() => onSelectRecipe(rec)}
                    className="text-xs font-semibold text-[#71717A] underline-offset-4 hover:text-[#18181B] hover:underline"
                  >
                    Voir la fiche
                  </button>

                  {count === 0 ? (
                    <button
                      type="button"
                      onClick={() => updateCount(rec.id, 1)}
                      className="inline-flex items-center gap-1 rounded-full bg-[#1B4332] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#143326]"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Ajouter
                    </button>
                  ) : (
                    <div className="flex items-center gap-1.5 rounded-full border border-[#1B4332]/25 bg-[#EDF4F0] px-1.5 py-1">
                      <button
                        type="button"
                        onClick={() => updateCount(rec.id, -1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full bg-white text-[#1B4332] shadow-sm"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="min-w-[22px] text-center text-xs font-extrabold text-[#1B4332]">
                        {count}×
                      </span>
                      <button
                        type="button"
                        onClick={() => updateCount(rec.id, 1)}
                        className="flex h-6 w-6 items-center justify-center rounded-full bg-[#1B4332] text-white"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
