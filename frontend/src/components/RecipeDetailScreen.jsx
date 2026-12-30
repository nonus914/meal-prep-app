import { useState } from "react";
import { ArrowLeft, Clock, Youtube, Image as ImageIcon, Plus, Minus, Utensils } from "lucide-react";

export default function RecipeDetailScreen({
  recipe,
  persons,
  countInPlan,
  onUpdatePlan,
  onBack,
}) {
  const [heroFailed, setHeroFailed] = useState(false);

  if (!recipe) {
    return (
      <div className="rounded-2xl border border-[#ECEAE4] bg-white p-10 text-center shadow-sm">
        <p className="text-sm text-[#71717A]">
          Sélectionne une recette depuis le vivier pour consulter sa fiche détaillée.
        </p>
        <button
          type="button"
          onClick={onBack}
          className="mt-4 rounded-full bg-[#1B4332] px-5 py-2.5 text-sm font-semibold text-white"
        >
          Retour aux recettes
        </button>
      </div>
    );
  }

  const protKcal = recipe.protein_per_portion * 4;
  const carbsKcal = recipe.carbs_per_portion * 4;
  const fatKcal = recipe.fat_per_portion * 9;
  const macroKcalTotal = Math.max(1, protKcal + carbsKcal + fatKcal);

  const macroBars = [
    {
      label: "Protéines",
      grams: recipe.protein_per_portion,
      pct: Math.round((protKcal / macroKcalTotal) * 100),
      barColor: "bg-[#1B4332]",
    },
    {
      label: "Glucides",
      grams: recipe.carbs_per_portion,
      pct: Math.round((carbsKcal / macroKcalTotal) * 100),
      barColor: "bg-[#52796F]",
    },
    {
      label: "Lipides",
      grams: recipe.fat_per_portion,
      pct: Math.round((fatKcal / macroKcalTotal) * 100),
      barColor: "bg-[#A3B18A]",
    },
  ];

  const activePersons = persons || recipe.persons || recipe.servings || 1;

  return (
    <div className="space-y-6 pb-28 md:pb-14">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#71717A] transition hover:text-[#18181B]"
      >
        <ArrowLeft className="h-4 w-4" />
        Retour aux recettes
      </button>

      {/* Hero Photo */}
      <div className="overflow-hidden rounded-2xl border border-[#ECEAE4] bg-white shadow-sm">
        <div className="relative aspect-[16/9] max-h-[340px] w-full bg-[#F3F1EB]">
          {!heroFailed && recipe.image_url ? (
            <img
              src={recipe.image_url}
              alt={recipe.title}
              onError={() => setHeroFailed(true)}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-[#A1A1AA]">
              <Utensils className="h-10 w-10" />
            </div>
          )}
        </div>

        <div className="p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="rounded-full bg-[#EDF4F0] px-3 py-1 text-xs font-semibold text-[#1B4332]">
              {recipe.meal_type}
            </span>
            <span className="flex items-center gap-1.5 text-xs font-medium text-[#71717A]">
              <Clock className="h-3.5 w-3.5" />
              Prép {recipe.prep_time_min} min · Cuisson {recipe.cook_time_min} min
            </span>
          </div>

          <h1 className="mt-3 text-xl font-extrabold tracking-tight text-[#18181B] sm:text-2xl">
            {recipe.title}
          </h1>
          <p className="mt-1.5 text-sm leading-relaxed text-[#71717A]">{recipe.description}</p>

          {/* Discreet External Links + Planner Control */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#F3F1EB] pt-4">
            <div className="flex flex-wrap gap-2">
              <a
                href={recipe.youtube_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-3.5 py-1.5 text-xs font-semibold text-[#18181B] transition hover:border-[#1B4332]"
              >
                <Youtube className="h-3.5 w-3.5 text-[#DC2626]" />
                Tutoriel vidéo
              </a>
              <a
                href={recipe.google_images_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-3.5 py-1.5 text-xs font-semibold text-[#18181B] transition hover:border-[#1B4332]"
              >
                <ImageIcon className="h-3.5 w-3.5 text-[#71717A]" />
                Photos du plat
              </a>
            </div>

            <div className="flex items-center gap-2 rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-2 py-1">
              <button
                type="button"
                onClick={() => onUpdatePlan(recipe.id, -1)}
                disabled={countInPlan === 0}
                className="flex h-7 w-7 items-center justify-center rounded-full bg-white text-[#18181B] shadow-sm disabled:opacity-40"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <span className="min-w-[68px] text-center text-xs font-bold text-[#18181B]">
                {countInPlan > 0 ? `${countInPlan}× semaine` : "Ajouter"}
              </span>
              <button
                type="button"
                onClick={() => onUpdatePlan(recipe.id, 1)}
                className="flex h-7 w-7 items-center justify-center rounded-full bg-[#1B4332] text-white"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Visual Macros Block */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-[#18181B]">Apports par portion</h2>
            <p className="text-xs text-[#71717A]">Valeurs exactes Ciqual pour 1 personne</p>
          </div>
          <div className="text-right">
            <span className="text-2xl font-extrabold text-[#18181B]">
              {Math.round(recipe.kcal_per_portion)}
            </span>
            <span className="ml-1 text-xs font-semibold text-[#71717A]">kcal</span>
            <div className="text-xs font-semibold text-[#1B4332]">
              {recipe.cost_per_portion.toFixed(2).replace(".", ",")} € / pers. ·{" "}
              {recipe.total_cost.toFixed(2).replace(".", ",")} € ({activePersons} pers.)
            </div>
          </div>
        </div>

        <div className="mt-5 space-y-3">
          {macroBars.map((m) => (
            <div key={m.label}>
              <div className="mb-1 flex justify-between text-xs">
                <span className="font-semibold text-[#18181B]">{m.label}</span>
                <span className="font-medium text-[#71717A]">
                  <strong className="text-[#18181B]">{m.grams.toFixed(1)} g</strong> ({m.pct}%)
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-[#F3F1EB]">
                <div
                  className={`h-full rounded-full ${m.barColor}`}
                  style={{ width: `${Math.min(100, m.pct)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Ingredients adjusted for persons */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="text-base font-bold text-[#18181B]">
            Ingrédients pour {activePersons} {activePersons > 1 ? "personnes" : "personne"}
          </h2>
          <span className="text-xs font-semibold text-[#1B4332]">
            Total : {recipe.total_cost.toFixed(2).replace(".", ",")} €
          </span>
        </div>

        <ul className="divide-y divide-[#F3F1EB]">
          {recipe.ingredients.map((ing) => (
            <li key={ing.ingredient_id} className="flex items-center justify-between gap-3 py-3">
              <div className="flex items-center gap-3">
                {ing.image_url ? (
                  <img
                    src={ing.image_url}
                    alt={ing.name}
                    className="h-10 w-10 rounded-full object-cover ring-1 ring-[#ECEAE4]"
                  />
                ) : (
                  <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#F3F1EB] text-xs font-bold text-[#71717A]">
                    {ing.name.slice(0, 2).toUpperCase()}
                  </div>
                )}
                <div>
                  <div className="text-sm font-semibold text-[#18181B]">{ing.name}</div>
                  <div className="text-xs text-[#71717A]">{ing.aisle}</div>
                </div>
              </div>

              <div className="text-right">
                <div className="text-sm font-bold text-[#18181B]">
                  {Math.round(ing.total_grams)} g
                </div>
                <div className="text-xs text-[#71717A]">
                  {Math.round(ing.grams_per_portion)} g/pers ·{" "}
                  {ing.total_cost.toFixed(2).replace(".", ",")} €
                </div>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {/* Airy Numbered Steps */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <h2 className="mb-4 text-base font-bold text-[#18181B]">Préparation</h2>
        <ol className="space-y-4">
          {recipe.steps.map((step, idx) => (
            <li key={idx} className="flex gap-4">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#EDF4F0] text-xs font-extrabold text-[#1B4332]">
                {idx + 1}
              </span>
              <p className="pt-0.5 text-sm leading-relaxed text-[#18181B]">
                {step.replace(/^\d+\.\s*/, "")}
              </p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
