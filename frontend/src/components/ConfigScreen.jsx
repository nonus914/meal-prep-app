import { useMemo, useState } from "react";
import {
  Heart,
  Ban,
  Minus,
  Plus,
  Search,
  Sparkles,
  RotateCcw,
  Check,
} from "lucide-react";

const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
const MEAL_TYPES = ["Petit-déjeuner", "Déjeuner", "Dîner"];

const DIET_OPTIONS = [
  { id: "halal", label: "Halal" },
  { id: "vegetarien", label: "Végétarien" },
  { id: "vegan", label: "Végan" },
  { id: "pescetarien", label: "Pescétarien" },
  { id: "sans_gluten", label: "Sans gluten" },
  { id: "sans_lactose", label: "Sans lactose" },
  { id: "sans_porc", label: "Sans porc" },
  { id: "sans_poisson", label: "Sans poisson" },
  { id: "low_carb", label: "Low-carb" },
];

const AISLES = [
  "Tous",
  "Fruits & Légumes",
  "Boucherie/Poissonnerie",
  "Frais",
  "Épicerie",
  "Surgelés",
];

function FoodThumbnail({ src, alt, isDisliked }) {
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
    return (
      <div
        className={`flex h-14 w-14 items-center justify-center rounded-full bg-[#F3F1EB] text-sm font-bold text-[#71717A] ${
          isDisliked ? "opacity-50 grayscale" : ""
        }`}
      >
        {alt.slice(0, 2).toUpperCase()}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`h-14 w-14 rounded-full object-cover ring-1 ring-[#ECEAE4] transition ${
        isDisliked ? "opacity-45 grayscale" : ""
      }`}
    />
  );
}

export default function ConfigScreen({
  config,
  setConfig,
  stores,
  ingredients,
  foodPrefs,
  setFoodPrefs,
  onGenerate,
  isGenerating,
  error,
}) {
  const [foodSearch, setFoodSearch] = useState("");
  const [aisleFilter, setAisleFilter] = useState("Tous");

  const hasSlot = (day, mealType) =>
    config.meal_slots.some((s) => s.day === day && s.meal_type === mealType);

  const toggleSlot = (day, mealType) => {
    const exists = hasSlot(day, mealType);
    const nextSlots = exists
      ? config.meal_slots.filter((s) => !(s.day === day && s.meal_type === mealType))
      : [...config.meal_slots, { day, meal_type: mealType }];
    setConfig((prev) => ({ ...prev, meal_slots: nextSlots }));
  };

  const applyPreset = (mode) => {
    if (mode === "dej_din") {
      const slots = DAYS.flatMap((day) => [
        { day, meal_type: "Déjeuner" },
        { day, meal_type: "Dîner" },
      ]);
      setConfig((prev) => ({ ...prev, meal_slots: slots }));
    } else if (mode === "full") {
      const slots = DAYS.flatMap((day) =>
        MEAL_TYPES.map((meal_type) => ({ day, meal_type }))
      );
      setConfig((prev) => ({ ...prev, meal_slots: slots }));
    } else {
      const slots = DAYS.slice(0, 5).map((day) => ({ day, meal_type: "Déjeuner" }));
      setConfig((prev) => ({ ...prev, meal_slots: slots }));
    }
  };

  const handlePersonsChange = (nextPersons) => {
    const clamped = Math.min(8, Math.max(1, nextPersons));
    setConfig((prev) => {
      if (clamped === prev.persons) return prev;
      const scaled = Math.round((prev.weekly_budget * (clamped / prev.persons)) / 5) * 5;
      const nextBudget = Math.min(300, Math.max(20, scaled));
      return { ...prev, persons: clamped, weekly_budget: nextBudget };
    });
  };

  const handleBudgetInput = (rawValue) => {
    if (rawValue === "") {
      setConfig((prev) => ({ ...prev, weekly_budget: "" }));
      return;
    }
    const parsed = Number(rawValue);
    if (!Number.isNaN(parsed)) {
      setConfig((prev) => ({ ...prev, weekly_budget: Math.max(0, parsed) }));
    }
  };

  const toggleDiet = (dietId) => {
    setConfig((prev) => {
      const exists = prev.diets.includes(dietId);
      return {
        ...prev,
        diets: exists ? prev.diets.filter((d) => d !== dietId) : [...prev.diets, dietId],
      };
    });
  };

  const cycleFoodPref = (name) => {
    setFoodPrefs((prev) => {
      const current = prev[name];
      const next = { ...prev };
      if (!current) next[name] = "like";
      else if (current === "like") next[name] = "dislike";
      else delete next[name];
      return next;
    });
  };

  const filteredIngredients = useMemo(() => {
    const q = foodSearch.trim().toLowerCase();
    return ingredients.filter((ing) => {
      const matchAisle = aisleFilter === "Tous" || ing.aisle === aisleFilter;
      const matchSearch = !q || ing.name.toLowerCase().includes(q);
      const matchDiet = config.diets.every((d) => {
        const flag = `is_${d}`;
        return ing[flag] !== false;
      });
      return matchAisle && matchSearch && matchDiet;
    });
  }, [ingredients, aisleFilter, foodSearch, config.diets]);

  const likedCount = Object.values(foodPrefs).filter((v) => v === "like").length;
  const dislikedCount = Object.values(foodPrefs).filter((v) => v === "dislike").length;

  const numericBudget = Number(config.weekly_budget) || 0;
  const distinctDays = Math.max(1, new Set(config.meal_slots.map((s) => s.day)).size || 7);
  const costPerPersonPerDay =
    config.persons > 0 ? numericBudget / config.persons / distinctDays : 0;

  const mealsPerDay = config.meal_slots.length
    ? Math.max(1, config.meal_slots.length / distinctDays)
    : 2;
  const targetKcalPerMeal = Math.round(config.target_kcal_per_day / mealsPerDay);
  const targetProtPerMeal = Math.round(config.min_protein_per_day / mealsPerDay);

  const totalSlots = config.meal_slots.length || 14;
  const targetRecipeCount = Math.min(24, Math.max(20, totalSlots + 6));

  return (
    <div className="space-y-8 pb-28 md:pb-14">
      {/* Editorial Header */}
      <div className="space-y-1.5">
        <p className="text-xs font-semibold uppercase tracking-widest text-[#1B4332]">
          Planification hebdomadaire
        </p>
        <h1 className="text-2xl font-extrabold tracking-tight text-[#18181B] sm:text-3xl">
          Compose ta semaine sur mesure
        </h1>
        <p className="max-w-2xl text-sm text-[#71717A]">
          Ajuste ton budget, tes objectifs nutritionnels et tes envies visuelles. Nous générons un
          vivier de {targetRecipeCount} recettes calibrées au gramme près.
        </p>
      </div>

      {error && (
        <div className="rounded-2xl border border-[#DC2626]/25 bg-[#FEF2F2] p-4 text-sm font-medium text-[#DC2626]">
          {error}
        </div>
      )}

      {/* 1. Enseigne */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="text-base font-bold text-[#18181B]">Enseigne favorite</h2>
          <span className="text-xs text-[#71717A]">Prix ajustés selon le magasin</span>
        </div>
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
          {stores.map((s) => {
            const active = config.store === s.name;
            const diffPct = Math.round((s.price_multiplier - 1) * 100);
            const badge =
              diffPct === 0 ? "Std" : diffPct > 0 ? `+${diffPct}%` : `${diffPct}%`;
            return (
              <button
                key={s.name}
                type="button"
                onClick={() => setConfig((prev) => ({ ...prev, store: s.name }))}
                className={`flex items-center justify-between rounded-2xl border px-4 py-3 text-left transition ${
                  active
                    ? "border-[#1B4332] bg-[#EDF4F0]/60 text-[#18181B] shadow-sm"
                    : "border-[#ECEAE4] bg-white text-[#18181B] hover:border-[#D6D3CB]"
                }`}
              >
                <span className={`text-sm ${active ? "font-bold" : "font-medium"}`}>
                  {s.name}
                </span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    active
                      ? "bg-[#1B4332] text-white"
                      : "bg-[#F4F3EE] text-[#71717A]"
                  }`}
                >
                  {badge}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* 2. Personnes & Budget */}
      <section className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <div className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
          <h2 className="text-base font-bold text-[#18181B]">Nombre de personnes</h2>
          <p className="mt-0.5 text-xs text-[#71717A]">
            Les quantités et la liste de courses s'adaptent automatiquement.
          </p>

          <div className="mt-5 flex items-center justify-between rounded-2xl border border-[#ECEAE4] bg-[#FAF9F6] px-4 py-3">
            <button
              type="button"
              onClick={() => handlePersonsChange(config.persons - 1)}
              disabled={config.persons <= 1}
              aria-label="Retirer une personne"
              className="flex h-10 w-10 items-center justify-center rounded-full border border-[#ECEAE4] bg-white text-[#18181B] shadow-sm transition hover:border-[#1B4332] disabled:opacity-40"
            >
              <Minus className="h-4 w-4" />
            </button>

            <div className="text-center">
              <span className="text-2xl font-extrabold text-[#18181B]">{config.persons}</span>
              <span className="ml-1.5 text-sm font-medium text-[#71717A]">
                {config.persons > 1 ? "personnes" : "personne"}
              </span>
            </div>

            <button
              type="button"
              onClick={() => handlePersonsChange(config.persons + 1)}
              disabled={config.persons >= 8}
              aria-label="Ajouter une personne"
              className="flex h-10 w-10 items-center justify-center rounded-full border border-[#ECEAE4] bg-white text-[#18181B] shadow-sm transition hover:border-[#1B4332] disabled:opacity-40"
            >
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-[#18181B]">Budget semaine</h2>
              <p className="mt-0.5 text-xs text-[#71717A]">
                Soit{" "}
                <span className="font-semibold text-[#1B4332]">
                  {costPerPersonPerDay.toFixed(2).replace(".", ",")} €
                </span>{" "}
                / pers. / jour
              </p>
            </div>

            <div className="flex items-center rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] px-3 py-1.5 focus-within:border-[#1B4332]">
              <input
                type="number"
                min={10}
                max={600}
                value={config.weekly_budget}
                onChange={(e) => handleBudgetInput(e.target.value)}
                onBlur={() => {
                  if (!config.weekly_budget || Number(config.weekly_budget) < 20) {
                    setConfig((prev) => ({ ...prev, weekly_budget: 20 }));
                  }
                }}
                className="w-16 bg-transparent text-right text-lg font-extrabold text-[#18181B] focus:outline-none"
              />
              <span className="ml-1 text-sm font-bold text-[#71717A]">€</span>
            </div>
          </div>

          <div className="mt-5">
            <input
              type="range"
              min={20}
              max={300}
              step={5}
              value={Math.min(300, Math.max(20, numericBudget || 20))}
              onChange={(e) =>
                setConfig((prev) => ({ ...prev, weekly_budget: Number(e.target.value) }))
              }
              className="editorial-range"
            />
            <div className="mt-2 flex justify-between text-[11px] font-medium text-[#71717A]">
              <span>20 €</span>
              <span>150 €</span>
              <span>300 €</span>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Grille des repas */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-[#18181B]">
              Planning des repas ({config.meal_slots.length} créneaux)
            </h2>
            <p className="text-xs text-[#71717A]">
              Cible calculée : ~{targetKcalPerMeal} kcal &amp; {targetProtPerMeal}g prot. / repas
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => applyPreset("dej_din")}
              className="rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-3 py-1 text-xs font-semibold text-[#18181B] hover:border-[#1B4332]"
            >
              Déj + Dîner (14)
            </button>
            <button
              type="button"
              onClick={() => applyPreset("full")}
              className="rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-3 py-1 text-xs font-semibold text-[#18181B] hover:border-[#1B4332]"
            >
              Complet (21)
            </button>
            <button
              type="button"
              onClick={() => applyPreset("lunches")}
              className="rounded-full border border-[#ECEAE4] bg-[#FAF9F6] px-3 py-1 text-xs font-semibold text-[#18181B] hover:border-[#1B4332]"
            >
              Midis (5)
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[480px] text-center text-xs">
            <thead>
              <tr className="text-[#71717A]">
                <th className="py-2 text-left font-medium">Créneau</th>
                {DAYS.map((d) => (
                  <th key={d} className="py-2 font-semibold">
                    {d.slice(0, 3)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F3F1EB]">
              {MEAL_TYPES.map((mealType) => (
                <tr key={mealType}>
                  <td className="py-2.5 text-left font-semibold text-[#18181B]">{mealType}</td>
                  {DAYS.map((day) => {
                    const active = hasSlot(day, mealType);
                    return (
                      <td key={`${day}-${mealType}`} className="p-1">
                        <button
                          type="button"
                          onClick={() => toggleSlot(day, mealType)}
                          aria-label={`${day} ${mealType}`}
                          className={`mx-auto flex h-8 w-full max-w-[44px] items-center justify-center rounded-xl border transition ${
                            active
                              ? "border-[#1B4332] bg-[#1B4332] text-white"
                              : "border-[#ECEAE4] bg-[#FAF9F6] text-[#A1A1AA] hover:border-[#D6D3CB]"
                          }`}
                        >
                          {active ? <Check className="h-3.5 w-3.5" /> : "·"}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Objectifs nutritionnels */}
      <section className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <div className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#18181B]">Calories cibles / jour</h2>
            <span className="text-base font-extrabold text-[#1B4332]">
              {config.target_kcal_per_day} kcal
            </span>
          </div>
          <input
            type="range"
            min={1200}
            max={3500}
            step={50}
            value={config.target_kcal_per_day}
            onChange={(e) =>
              setConfig((prev) => ({
                ...prev,
                target_kcal_per_day: Number(e.target.value),
              }))
            }
            className="editorial-range mt-4"
          />
        </div>

        <div className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#18181B]">Protéines minimum / jour</h2>
            <span className="text-base font-extrabold text-[#1B4332]">
              {config.min_protein_per_day} g
            </span>
          </div>
          <input
            type="range"
            min={40}
            max={220}
            step={5}
            value={config.min_protein_per_day}
            onChange={(e) =>
              setConfig((prev) => ({
                ...prev,
                min_protein_per_day: Number(e.target.value),
              }))
            }
            className="editorial-range mt-4"
          />
        </div>
      </section>

      {/* 5. Régimes alimentaires */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <h2 className="mb-3 text-base font-bold text-[#18181B]">Régimes &amp; préférences</h2>
        <div className="flex flex-wrap gap-2">
          {DIET_OPTIONS.map((d) => {
            const active = config.diets.includes(d.id);
            return (
              <button
                key={d.id}
                type="button"
                onClick={() => toggleDiet(d.id)}
                className={`rounded-full border px-4 py-2 text-xs font-semibold transition sm:text-sm ${
                  active
                    ? "border-[#1B4332] bg-[#1B4332] text-white"
                    : "border-[#ECEAE4] bg-[#FAF9F6] text-[#18181B] hover:border-[#D6D3CB]"
                }`}
              >
                {d.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* 6. Sélecteur visuel d'aliments par photos */}
      <section className="rounded-2xl border border-[#ECEAE4] bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#18181B]">
              Tes envies &amp; exclusions en un clic
            </h2>
            <p className="mt-0.5 text-xs text-[#71717A]">
              Clique sur un aliment : Neutre → ❤️ J'aime → 🚫 Je n'aime pas.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs font-semibold">
            {likedCount > 0 && (
              <span className="rounded-full bg-[#EDF4F0] px-2.5 py-1 text-[#1B4332]">
                ❤️ {likedCount}
              </span>
            )}
            {dislikedCount > 0 && (
              <span className="rounded-full bg-[#FEF2F2] px-2.5 py-1 text-[#DC2626]">
                🚫 {dislikedCount}
              </span>
            )}
            {(likedCount > 0 || dislikedCount > 0) && (
              <button
                type="button"
                onClick={() => setFoodPrefs({})}
                className="inline-flex items-center gap-1 rounded-full border border-[#ECEAE4] px-2.5 py-1 text-[#71717A] hover:text-[#18181B]"
              >
                <RotateCcw className="h-3 w-3" />
                Réinitialiser
              </button>
            )}
          </div>
        </div>

        {/* Barre recherche + filtres rayons */}
        <div className="mt-4 space-y-3">
          <div className="relative">
            <Search className="absolute left-3.5 top-3 h-4 w-4 text-[#71717A]" />
            <input
              type="text"
              value={foodSearch}
              onChange={(e) => setFoodSearch(e.target.value)}
              placeholder="Rechercher un aliment (ex. poulet, avocat, saumon...)"
              className="w-full rounded-full border border-[#ECEAE4] bg-[#FAF9F6] py-2.5 pl-10 pr-4 text-sm text-[#18181B] placeholder:text-[#A1A1AA] focus:border-[#1B4332] focus:bg-white focus:outline-none"
            />
          </div>

          <div className="flex gap-1.5 overflow-x-auto pb-1">
            {AISLES.map((aisle) => {
              const active = aisleFilter === aisle;
              return (
                <button
                  key={aisle}
                  type="button"
                  onClick={() => setAisleFilter(aisle)}
                  className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "border-[#1B4332] bg-[#1B4332] text-white"
                      : "border-[#ECEAE4] bg-[#FAF9F6] text-[#71717A] hover:text-[#18181B]"
                  }`}
                >
                  {aisle}
                </button>
              );
            })}
          </div>
        </div>

        {/* Grille visuelle scrollable */}
        <div className="mt-4 max-h-80 overflow-y-auto pr-1">
          {filteredIngredients.length === 0 ? (
            <p className="py-8 text-center text-sm text-[#71717A]">
              {ingredients.length === 0
                ? "Chargement des aliments depuis le serveur..."
                : "Aucun aliment ne correspond à ces critères."}
            </p>
          ) : (
            <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-4 md:grid-cols-6">
              {filteredIngredients.map((ing) => {
                const state = foodPrefs[ing.name];
                const isLiked = state === "like";
                const isDisliked = state === "dislike";
                return (
                  <button
                    key={ing.id}
                    type="button"
                    onClick={() => cycleFoodPref(ing.name)}
                    className={`relative flex flex-col items-center rounded-2xl border p-2.5 text-center transition ${
                      isLiked
                        ? "border-[#1B4332] bg-[#EDF4F0]/55"
                        : isDisliked
                        ? "border-[#DC2626] bg-[#FEF2F2]/70"
                        : "border-[#ECEAE4] bg-white hover:border-[#D6D3CB]"
                    }`}
                  >
                    {isLiked && (
                      <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-[#1B4332] text-white">
                        <Heart className="h-3 w-3 fill-current" />
                      </span>
                    )}
                    {isDisliked && (
                      <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-[#DC2626] text-white">
                        <Ban className="h-3 w-3" />
                      </span>
                    )}

                    <FoodThumbnail src={ing.image_url} alt={ing.name} isDisliked={isDisliked} />
                    <span
                      className={`mt-2 line-clamp-2 text-[11px] font-semibold leading-tight ${
                        isDisliked ? "text-[#71717A] line-through" : "text-[#18181B]"
                      }`}
                    >
                      {ing.name}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* Primary CTA */}
      <div className="pt-2">
        <button
          type="button"
          onClick={onGenerate}
          disabled={isGenerating}
          className="flex w-full items-center justify-center gap-2 rounded-full bg-[#1B4332] px-6 py-4 text-sm font-bold text-white shadow-sm transition hover:bg-[#143326] disabled:cursor-not-allowed disabled:opacity-60 sm:text-base"
        >
          <Sparkles className="h-4 w-4" />
          {isGenerating
            ? `Génération de vos ${targetRecipeCount} recettes...`
            : `Générer mes ${targetRecipeCount} recettes`}
        </button>
      </div>
    </div>
  );
}
