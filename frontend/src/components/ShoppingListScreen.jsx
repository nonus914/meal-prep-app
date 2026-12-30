import { useEffect, useState } from "react";
import { ShoppingBag, Check, Layers, ListChecks, RotateCcw } from "lucide-react";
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
        if (!cancelled) setError(err.message || "Impossible de charger la liste de courses.");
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
      <div className="rounded-2xl border border-[#ECEAE4] bg-white p-10 text-center shadow-sm">
        <ShoppingBag className="mx-auto h-9 w-9 text-[#1B4332]" />
        <h2 className="mt-3 text-lg font-bold text-[#18181B]">Ta liste de courses est vide</h2>
        <p className="mt-1 text-sm text-[#71717A]">
          Ajoute au moins une recette à ta semaine pour générer ta liste par rayon.
        </p>
        <button
          type="button"
          onClick={onGoPool}
          className="mt-5 rounded-full bg-[#1B4332] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#143326]"
        >
          Choisir des recettes
        </button>
      </div>
    );
  }

  const hasChecked = Object.values(checkedItems).some(Boolean);

  return (
    <div className="space-y-6 pb-28 md:pb-14">
      {error && (
        <div className="rounded-2xl border border-[#DC2626]/25 bg-[#FEF2F2] p-4 text-sm font-medium text-[#DC2626]">
          {error}
        </div>
      )}

      {loading && (
        <div className="rounded-2xl border border-[#ECEAE4] bg-white p-6 text-center text-sm text-[#71717A] shadow-sm">
          Calcul de la liste chez {config.store} pour {config.persons} personne(s)...
        </div>
      )}

      {data && (
        <>
          {/* Budget Summary Card */}
          <div className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                  Total estimé · {data.store} · {data.persons} pers.
                </div>
                <div className="mt-1 text-2xl font-extrabold text-[#18181B]">
                  {data.total_cost.toFixed(2).replace(".", ",")} €{" "}
                  <span className="text-sm font-medium text-[#71717A]">
                    / {data.weekly_budget.toFixed(0)} €
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <span
                  className={`rounded-full px-3.5 py-1 text-xs font-bold ${
                    data.is_over_budget
                      ? "bg-[#FEF2F2] text-[#DC2626]"
                      : "bg-[#EDF4F0] text-[#1B4332]"
                  }`}
                >
                  {data.is_over_budget
                    ? `Dépassement de ${Math.abs(data.remaining_budget)
                        .toFixed(2)
                        .replace(".", ",")} €`
                    : `Reste ${data.remaining_budget.toFixed(2).replace(".", ",")} €`}
                </span>
              </div>
            </div>

            <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-[#EFECE6]">
              <div
                className={`h-full rounded-full transition-all ${
                  data.is_over_budget ? "bg-[#DC2626]" : "bg-[#1B4332]"
                }`}
                style={{
                  width: `${Math.min(100, Math.round((data.total_cost / data.weekly_budget) * 100))}%`,
                }}
              />
            </div>
          </div>

          {/* Segmented Tabs + Clear Checkboxes */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="grid flex-1 grid-cols-2 rounded-full border border-[#ECEAE4] bg-white p-1 shadow-sm sm:max-w-sm">
              <button
                type="button"
                onClick={() => setTab("aisle")}
                className={`flex items-center justify-center gap-1.5 rounded-full py-2 text-xs font-semibold transition sm:text-sm ${
                  tab === "aisle"
                    ? "bg-[#1B4332] text-white"
                    : "text-[#71717A] hover:text-[#18181B]"
                }`}
              >
                <Layers className="h-3.5 w-3.5" />
                Par rayon
              </button>
              <button
                type="button"
                onClick={() => setTab("recipe")}
                className={`flex items-center justify-center gap-1.5 rounded-full py-2 text-xs font-semibold transition sm:text-sm ${
                  tab === "recipe"
                    ? "bg-[#1B4332] text-white"
                    : "text-[#71717A] hover:text-[#18181B]"
                }`}
              >
                <ListChecks className="h-3.5 w-3.5" />
                Par recette
              </button>
            </div>

            {hasChecked && (
              <button
                type="button"
                onClick={() => setCheckedItems({})}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#ECEAE4] bg-white px-3.5 py-2 text-xs font-semibold text-[#71717A] hover:text-[#18181B]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Tout décocher
              </button>
            )}
          </div>

          {/* Tab 1: Par rayon */}
          {tab === "aisle" && (
            <div className="space-y-4">
              {data.by_aisle.map((group) => (
                <section
                  key={group.aisle}
                  className="overflow-hidden rounded-2xl border border-[#ECEAE4] bg-white shadow-sm"
                >
                  <div className="flex items-center justify-between border-b border-[#F3F1EB] bg-[#FAF9F6] px-5 py-3">
                    <h3 className="text-sm font-bold text-[#18181B]">{group.aisle}</h3>
                    <span className="text-xs font-bold text-[#1B4332]">
                      {group.subtotal_cost.toFixed(2).replace(".", ",")} €
                    </span>
                  </div>

                  <ul className="divide-y divide-[#F3F1EB]">
                    {group.items.map((item) => {
                      const key = `aisle-${item.ingredient_id}`;
                      const checked = Boolean(checkedItems[key]);
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => toggleCheck(key)}
                            className="flex min-h-[56px] w-full items-center justify-between gap-3 px-5 py-3 text-left transition active:bg-[#FAF9F6]"
                          >
                            <div className="flex items-center gap-3.5">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition ${
                                  checked
                                    ? "border-[#1B4332] bg-[#1B4332] text-white"
                                    : "border-[#D6D3CB] bg-white"
                                }`}
                              >
                                {checked && <Check className="h-3.5 w-3.5" />}
                              </span>
                              {item.image_url && (
                                <img
                                  src={item.image_url}
                                  alt={item.name}
                                  className={`h-9 w-9 rounded-full object-cover ring-1 ring-[#ECEAE4] ${
                                    checked ? "opacity-45 grayscale" : ""
                                  }`}
                                />
                              )}
                              <span
                                className={`text-sm font-semibold ${
                                  checked ? "text-[#A1A1AA] line-through" : "text-[#18181B]"
                                }`}
                              >
                                {item.name}
                              </span>
                            </div>

                            <div className="text-right">
                              <div
                                className={`text-sm font-bold ${
                                  checked ? "text-[#A1A1AA]" : "text-[#18181B]"
                                }`}
                              >
                                {formatGrams(item.total_grams)}
                              </div>
                              <div className="text-xs text-[#71717A]">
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
            <div className="space-y-4">
              {data.by_recipe.map((rec) => (
                <section
                  key={rec.recipe_id}
                  className="overflow-hidden rounded-2xl border border-[#ECEAE4] bg-white shadow-sm"
                >
                  <div className="flex items-center justify-between border-b border-[#F3F1EB] bg-[#FAF9F6] px-5 py-3">
                    <div>
                      <h3 className="text-sm font-bold text-[#18181B]">{rec.title}</h3>
                      <span className="text-xs text-[#71717A]">{rec.portions} portions au total</span>
                    </div>
                    <span className="text-xs font-bold text-[#1B4332]">
                      {rec.subtotal_cost.toFixed(2).replace(".", ",")} €
                    </span>
                  </div>

                  <ul className="divide-y divide-[#F3F1EB]">
                    {rec.items.map((item) => {
                      const key = `rec-${rec.recipe_id}-${item.ingredient_id}`;
                      const checked = Boolean(checkedItems[key]);
                      return (
                        <li key={key}>
                          <button
                            type="button"
                            onClick={() => toggleCheck(key)}
                            className="flex min-h-[54px] w-full items-center justify-between gap-3 px-5 py-2.5 text-left transition active:bg-[#FAF9F6]"
                          >
                            <div className="flex items-center gap-3.5">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border transition ${
                                  checked
                                    ? "border-[#1B4332] bg-[#1B4332] text-white"
                                    : "border-[#D6D3CB] bg-white"
                                }`}
                              >
                                {checked && <Check className="h-3.5 w-3.5" />}
                              </span>
                              <span
                                className={`text-sm font-semibold ${
                                  checked ? "text-[#A1A1AA] line-through" : "text-[#18181B]"
                                }`}
                              >
                                {item.name}
                              </span>
                            </div>

                            <div className="text-right">
                              <div
                                className={`text-sm font-bold ${
                                  checked ? "text-[#A1A1AA]" : "text-[#18181B]"
                                }`}
                              >
                                {formatGrams(item.total_grams)}
                              </div>
                              <div className="text-xs text-[#71717A]">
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
