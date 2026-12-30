import { useEffect, useState } from "react";
import { ShoppingBag, Check, RotateCcw, ArrowRight } from "lucide-react";
import { fetchShoppingList } from "../api.js";

function formatGrams(grams) {
  if (grams >= 1000) return `${(grams / 1000).toFixed(2).replace(".", ",")} kg`;
  return `${Math.round(grams)} g`;
}

export default function ShoppingListScreen({
  config,
  recipes,
  selectedPlan,
  checkedItems,
  setCheckedItems,
  onGoPool,
}) {
  const [tab, setTab] = useState("aisle");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const selectedEntries = recipes
    .filter((r) => (selectedPlan[r.id] || 0) > 0)
    .map((r) => ({
      recipe_id: r.id,
      title: r.title,
      portions: selectedPlan[r.id],
      ingredients: r.ingredients.map((i) => ({
        ingredient_id: i.ingredient_id,
        grams_per_portion: i.grams_per_portion,
        name: i.name,
        aisle: i.aisle,
        cost_per_portion: i.cost_per_portion,
      })),
    }));

  useEffect(() => {
    if (selectedEntries.length === 0) {
      setData(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError("");

    fetchShoppingList({
      store: config.store,
      servings: config.persons,
      persons: config.persons,
      weekly_budget: Number(config.weekly_budget) || 70,
      selected_recipes: selectedEntries,
    })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || "Impossible de charger la liste de courses");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [config.store, config.persons, config.weekly_budget, selectedPlan, recipes]);

  const toggleCheck = (key) => {
    setCheckedItems((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  if (selectedEntries.length === 0) {
    return (
      <div className="py-16 text-center">
        <ShoppingBag className="mx-auto h-6 w-6 text-[#6B6860]" strokeWidth={1.5} />
        <h1 className="mt-4 font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413]">
          Liste de courses vide
        </h1>
        <p className="mt-2 text-sm text-[#6B6860]">
          Ajoutez au moins une recette à votre semaine pour générer la liste par rayon
        </p>
        <button
          type="button"
          onClick={onGoPool}
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-[#1F3A2E] px-6 text-sm font-medium text-[#F7F5F0]"
        >
          <span>Choisir des recettes</span>
          <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
        </button>
      </div>
    );
  }

  const hasChecked = Object.values(checkedItems).some(Boolean);

  return (
    <div className="space-y-10">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-widest text-[#6B6860]">
          {config.store} · {config.persons} {config.persons > 1 ? "personnes" : "personne"}
        </p>
        <h1 className="font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413] md:text-4xl">
          Liste de courses
        </h1>
      </header>

      {error && (
        <div className="border-l-2 border-[#B43E2F] pl-4 text-sm font-medium text-[#B43E2F]">
          {error}
        </div>
      )}

      {loading && (
        <div className="py-8 text-sm text-[#6B6860]">
          Calcul des quantités chez {config.store}
        </div>
      )}

      {data && (
        <>
          {/* Budget Summary + Thin Progress Bar */}
          <section className="space-y-4 border-y border-[#E4E0D8] py-6">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <div>
                <div className="text-xs uppercase tracking-wider text-[#6B6860]">Total estimé</div>
                <div className="mt-1 font-serif text-3xl font-medium tabular-nums text-[#141413]">
                  {data.total_cost.toFixed(2).replace(".", ",")} €{" "}
                  <span className="font-sans text-sm font-normal text-[#6B6860]">
                    / {data.weekly_budget.toFixed(2).replace(".", ",")} €
                  </span>
                </div>
              </div>

              <span
                className={`text-xs font-medium tabular-nums ${
                  data.is_over_budget ? "text-[#B43E2F]" : "text-[#1F3A2E]"
                }`}
              >
                {data.is_over_budget
                  ? `+${Math.abs(data.remaining_budget).toFixed(2).replace(".", ",")} € vs budget`
                  : `${data.remaining_budget.toFixed(2).replace(".", ",")} € restants`}
              </span>
            </div>

            <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#EFECE5]">
              <div
                className={`h-full rounded-full ${
                  data.is_over_budget ? "bg-[#B43E2F]" : "bg-[#1F3A2E]"
                }`}
                style={{
                  width: `${Math.min(100, Math.round((data.total_cost / data.weekly_budget) * 100))}%`,
                }}
              />
            </div>
          </section>

          {/* Segmented Tabs + Clear Checkboxes */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex items-center rounded-full border border-[#E4E0D8] bg-[#EFECE5] p-0.5">
              <button
                type="button"
                onClick={() => setTab("aisle")}
                className={`rounded-full px-4 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  tab === "aisle"
                    ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                    : "text-[#6B6860] hover:text-[#141413]"
                }`}
              >
                Par rayon
              </button>
              <button
                type="button"
                onClick={() => setTab("recipe")}
                className={`rounded-full px-4 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  tab === "recipe"
                    ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                    : "text-[#6B6860] hover:text-[#141413]"
                }`}
              >
                Par recette
              </button>
            </div>

            {hasChecked && (
              <button
                type="button"
                onClick={() => setCheckedItems({})}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#6B6860] hover:text-[#141413]"
              >
                <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Tout décocher</span>
              </button>
            )}
          </div>

          {/* Tab 1: Par rayon */}
          {tab === "aisle" && (
            <div className="space-y-10">
              {data.by_aisle.map((group) => (
                <section key={group.aisle} className="space-y-2">
                  <div className="flex items-baseline justify-between border-b border-[#E4E0D8] pb-2">
                    <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                      {group.aisle}
                    </h2>
                    <span className="text-xs font-medium tabular-nums text-[#6B6860]">
                      {group.subtotal_cost.toFixed(2).replace(".", ",")} €
                    </span>
                  </div>

                  <ul className="divide-y divide-[#E4E0D8]">
                    {group.items.map((item) => {
                      const key = `aisle-${item.ingredient_id}`;
                      const checked = Boolean(checkedItems[key]);
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => toggleCheck(key)}
                            className="flex min-h-[3.5rem] w-full items-center justify-between gap-4 py-3 text-left transition-opacity duration-150"
                          >
                            <div className="flex items-center gap-3.5">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition-colors duration-150 ${
                                  checked
                                    ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                                    : "border-[#E4E0D8] bg-[#FFFFFF]"
                                }`}
                              >
                                {checked && <Check className="h-3.5 w-3.5" strokeWidth={1.75} />}
                              </span>
                              <span
                                className={`text-sm font-medium transition-colors duration-150 ${
                                  checked ? "text-[#6B6860] line-through" : "text-[#141413]"
                                }`}
                              >
                                {item.name}
                              </span>
                            </div>

                            <div className="text-right tabular-nums">
                              <div
                                className={`text-sm font-medium ${
                                  checked ? "text-[#6B6860]" : "text-[#141413]"
                                }`}
                              >
                                {formatGrams(item.total_grams)}
                              </div>
                              <div className="text-xs text-[#6B6860]">
                                {item.estimated_cost.toFixed(2).replace(".", ",")} €
                              </div>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
            </div>
          )}

          {/* Tab 2: Par recette */}
          {tab === "recipe" && (
            <div className="space-y-10">
              {data.by_recipe.map((rec) => (
                <section key={rec.recipe_id} className="space-y-2">
                  <div className="flex items-baseline justify-between border-b border-[#E4E0D8] pb-2">
                    <div>
                      <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                        {rec.title}
                      </h2>
                      <span className="text-xs tabular-nums text-[#6B6860]">
                        {rec.portions} portions
                      </span>
                    </div>
                    <span className="text-xs font-medium tabular-nums text-[#6B6860]">
                      {rec.subtotal_cost.toFixed(2).replace(".", ",")} €
                    </span>
                  </div>

                  <ul className="divide-y divide-[#E4E0D8]">
                    {rec.items.map((item) => {
                      const key = `rec-${rec.recipe_id}-${item.ingredient_id}`;
                      const checked = Boolean(checkedItems[key]);
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => toggleCheck(key)}
                            className="flex min-h-[3.5rem] w-full items-center justify-between gap-4 py-3 text-left transition-opacity duration-150"
                          >
                            <div className="flex items-center gap-3.5">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition-colors duration-150 ${
                                  checked
                                    ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                                    : "border-[#E4E0D8] bg-[#FFFFFF]"
                                }`}
                              >
                                {checked && <Check className="h-3.5 w-3.5" strokeWidth={1.75} />}
                              </span>
                              <span
                                className={`text-sm font-medium transition-colors duration-150 ${
                                  checked ? "text-[#6B6860] line-through" : "text-[#141413]"
                                }`}
                              >
                                {item.name}
                              </span>
                            </div>

                            <div className="text-right tabular-nums">
                              <div
                                className={`text-sm font-medium ${
                                  checked ? "text-[#6B6860]" : "text-[#141413]"
                                }`}
                              >
                                {formatGrams(item.total_grams)}
                              </div>
                              <div className="text-xs text-[#6B6860]">
                                {item.estimated_cost.toFixed(2).replace(".", ",")} €
                              </div>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
