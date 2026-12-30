import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Clock,
  Youtube,
  Image as ImageIcon,
  Plus,
  Minus,
  Utensils,
  Bookmark,
  ChefHat,
  Check,
} from "lucide-react";

export default function RecipeDetailScreen({
  recipe,
  persons,
  countInPlan,
  onUpdatePlan,
  onBack,
  backLabel = "Retour aux recettes",
  hideWeekPlanner = false,
  isFavorite = false,
  onToggleFavorite,
}) {
  const [heroFailed, setHeroFailed] = useState(false);
  const [completedSteps, setCompletedSteps] = useState({});

  useEffect(() => {
    setHeroFailed(false);
    setCompletedSteps({});
  }, [recipe?.id]);

  const toggleStep = (idx) => {
    setCompletedSteps((prev) => ({
      ...prev,
      [idx]: !prev[idx],
    }));
  };

  if (!recipe) {
    return (
      <div className="py-16 text-center">
        <p className="text-sm text-[#6B6860]">
          Sélectionnez une recette pour consulter sa fiche complète
        </p>
        <button
          type="button"
          onClick={onBack}
          className="mt-5 inline-flex h-10 items-center rounded-full bg-[#1F3A2E] px-6 text-sm font-medium text-[#F7F5F0]"
        >
          {backLabel}
        </button>
      </div>
    );
  }

  const protKcal = recipe.protein_per_portion * 4;
  const carbsKcal = recipe.carbs_per_portion * 4;
  const fatKcal = recipe.fat_per_portion * 9;
  const macroKcalTotal = Math.max(1, protKcal + carbsKcal + fatKcal);

  const protPct = Math.round((protKcal / macroKcalTotal) * 100);
  const carbsPct = Math.round((carbsKcal / macroKcalTotal) * 100);
  const fatPct = Math.max(0, 100 - protPct - carbsPct);

  const macroLegend = [
    { label: "Protéines", grams: recipe.protein_per_portion, pct: protPct, color: "bg-[#1F3A2E]" },
    { label: "Glucides", grams: recipe.carbs_per_portion, pct: carbsPct, color: "bg-[#6B8074]" },
    { label: "Lipides", grams: recipe.fat_per_portion, pct: fatPct, color: "bg-[#C7BFB0]" },
  ];

  const activePersons = persons || recipe.persons || recipe.servings || 1;

  return (
    <div className="space-y-10">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-2 text-xs font-medium text-[#6B6860] transition-colors duration-150 hover:text-[#141413]"
      >
        <ArrowLeft className="h-4 w-4" strokeWidth={1.5} />
        <span>{backLabel}</span>
      </button>

      {/* Magazine Header + Full-Frame Rounded Photo */}
      <header className="space-y-6">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium uppercase tracking-wider tabular-nums text-[#6B6860]">
            <span>{recipe.meal_type}</span>
            <span>·</span>
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" strokeWidth={1.5} />
              PRÉP {recipe.prep_time_min} MIN · CUISSON {recipe.cook_time_min} MIN
            </span>
          </div>

          <h1 className="font-serif text-3xl font-medium leading-tight tracking-[-0.02em] text-[#141413] md:text-5xl">
            {recipe.title}
          </h1>

          <p className="max-w-2xl text-sm leading-relaxed text-[#6B6860]">
            {recipe.description}
          </p>

          <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
            <div className="flex flex-wrap gap-2">
              <a
                href={recipe.youtube_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-4 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#6B6860]"
              >
                <Youtube className="h-3.5 w-3.5 text-[#6B6860]" strokeWidth={1.5} />
                <span>Tutoriel vidéo</span>
              </a>
              <a
                href={recipe.google_images_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-4 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#6B6860]"
              >
                <ImageIcon className="h-3.5 w-3.5 text-[#6B6860]" strokeWidth={1.5} />
                <span>Photos du plat</span>
              </a>
              {onToggleFavorite && (
                <button
                  type="button"
                  onClick={() => onToggleFavorite(recipe)}
                  className={`inline-flex h-9 items-center gap-2 rounded-full border px-4 text-xs font-medium transition-colors duration-150 ${
                    isFavorite
                      ? "border-[#1F3A2E] bg-[#1F3A2E]/10 text-[#1F3A2E]"
                      : "border-[#E4E0D8] bg-[#FFFFFF] text-[#141413] hover:border-[#1F3A2E]"
                  }`}
                >
                  <Bookmark
                    className={`h-3.5 w-3.5 ${
                      isFavorite ? "fill-[#1F3A2E] text-[#1F3A2E]" : "text-[#6B6860]"
                    }`}
                    strokeWidth={1.5}
                  />
                  <span>{isFavorite ? "Enregistrée" : "Enregistrer"}</span>
                </button>
              )}
            </div>

            {!hideWeekPlanner && (
              <div className="inline-flex items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-2 py-1">
                <button
                  type="button"
                  onClick={() => onUpdatePlan(recipe.id, -1)}
                  disabled={countInPlan === 0}
                  aria-label="Retirer de la semaine"
                  className="flex h-7 w-7 items-center justify-center rounded-full text-[#141413] hover:bg-[#EFECE5] disabled:opacity-35"
                >
                  <Minus className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
                <span className="min-w-[4.5rem] text-center text-xs font-medium tabular-nums text-[#141413]">
                  {countInPlan > 0 ? `${countInPlan}× semaine` : "Ajouter"}
                </span>
                <button
                  type="button"
                  onClick={() => onUpdatePlan(recipe.id, 1)}
                  aria-label="Ajouter à la semaine"
                  className="flex h-7 w-7 items-center justify-center rounded-full bg-[#1F3A2E] text-[#F7F5F0]"
                >
                  <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
              </div>
            )}
          </div>
        </div>

        <div className="aspect-[16/9] max-h-96 w-full overflow-hidden rounded-2xl bg-[#EFECE5]">
          {!heroFailed && recipe.image_url ? (
            <img
              src={recipe.image_url}
              alt={recipe.title}
              onError={() => setHeroFailed(true)}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-[#6B6860]">
              <Utensils className="h-8 w-8" strokeWidth={1.5} />
            </div>
          )}
        </div>
      </header>

      {/* Thin Graphic Macros Bar */}
      <section className="space-y-4 border-y border-[#E4E0D8] py-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <span className="font-serif text-3xl font-medium tabular-nums text-[#141413]">
              {Math.round(recipe.kcal_per_portion)}
            </span>
            <span className="ml-1.5 text-xs uppercase tracking-wider text-[#6B6860]">
              kcal / portion
            </span>
          </div>
          <div className="text-xs tabular-nums text-[#6B6860]">
            {recipe.cost_per_portion.toFixed(2).replace(".", ",")} € / pers ·{" "}
            {recipe.total_cost.toFixed(2).replace(".", ",")} € ({activePersons} pers)
          </div>
        </div>

        <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-[#EFECE5]">
          {macroLegend.map((m) => (
            <div key={m.label} className={`h-full ${m.color}`} style={{ width: `${m.pct}%` }} />
          ))}
        </div>

        <div className="grid grid-cols-3 gap-4">
          {macroLegend.map((m) => (
            <div key={m.label} className="flex items-center gap-2">
              <span className={`h-2 w-2 shrink-0 rounded-full ${m.color}`} />
              <div className="text-xs">
                <span className="text-[#6B6860]">{m.label} </span>
                <span className="font-medium tabular-nums text-[#141413]">
                  {m.grams.toFixed(1).replace(".", ",")} g
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2-Column Magazine Body: Ingredients Left (#EFECE5/60) & Steps Right */}
      <div className="grid grid-cols-1 gap-10 md:grid-cols-12">
        {/* Left: Ingredients */}
        <aside className="md:col-span-5">
          <div className="rounded-2xl bg-[#EFECE5]/60 p-6">
            <div className="mb-4 flex items-baseline justify-between">
              <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                Ingrédients
              </h2>
              <span className="text-xs tabular-nums text-[#6B6860]">
                {activePersons} {activePersons > 1 ? "pers." : "pers."}
              </span>
            </div>

            <ul className="divide-y divide-[#E4E0D8]">
              {recipe.ingredients.map((ing) => (
                <li
                  key={ing.ingredient_id}
                  className="flex items-baseline justify-between gap-3 py-3 text-sm"
                >
                  <div>
                    <div className="font-medium text-[#141413]">{ing.name}</div>
                    <div className="text-[11px] text-[#6B6860]">{ing.aisle}</div>
                  </div>
                  <div className="text-right tabular-nums">
                    <div className="font-medium text-[#141413]">
                      {Math.round(ing.total_grams)} g
                    </div>
                    <div className="text-[11px] text-[#6B6860]">
                      {ing.total_cost.toFixed(2).replace(".", ",")} €
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </aside>

        {/* Right: Steps numbered in large Fraunces with interactive completion + Chef Tip */}
        <section className="md:col-span-7">
          <div className="mb-6 flex items-baseline justify-between gap-4">
            <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
              Préparation
            </h2>
            <span className="text-xs text-[#6B6860]">Cliquez sur une étape pour la cocher</span>
          </div>
          <ol className="space-y-5">
            {recipe.steps.map((step, idx) => {
              const done = Boolean(completedSteps[idx]);
              return (
                <li
                  key={idx}
                  className="border-b border-[#E4E0D8] pb-5 last:border-b-0"
                >
                  <button
                    type="button"
                    onClick={() => toggleStep(idx)}
                    className="group flex w-full items-start gap-5 text-left"
                  >
                    <span
                      className={`flex w-8 shrink-0 items-center justify-start pt-0.5 font-serif text-2xl font-medium tabular-nums transition-colors duration-150 ${
                        done ? "text-[#6B6860]/50" : "text-[#1F3A2E]"
                      }`}
                    >
                      {done ? <Check className="h-5 w-5 text-[#1F3A2E]" strokeWidth={1.75} /> : idx + 1}
                    </span>
                    <p
                      className={`pt-1 text-sm leading-relaxed transition-opacity duration-150 ${
                        done
                          ? "text-[#6B6860] line-through opacity-60"
                          : "text-[#141413]"
                      }`}
                    >
                      {step.replace(/^\d+\.\s*/, "")}
                    </p>
                  </button>
                </li>
              );
            })}
          </ol>

          {recipe.chef_tip && (
            <div className="mt-8 border-l-2 border-[#1F3A2E] bg-[#EFECE5]/60 px-5 py-4">
              <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#1F3A2E]">
                <ChefHat className="h-4 w-4" strokeWidth={1.5} />
                <span>Astuce du chef</span>
              </div>
              <p className="mt-1.5 text-sm leading-relaxed text-[#141413]">
                {recipe.chef_tip}
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
