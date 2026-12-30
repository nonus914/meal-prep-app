import { useMemo, useState } from "react";
import {
  Heart,
  Ban,
  Minus,
  Plus,
  Search,
  RotateCcw,
  Check,
  ArrowRight,
  X,
  Bookmark,
  Save,
  Trash2,
} from "lucide-react";
import VoiceNoteButton from "./VoiceNoteButton.jsx";
import { parseVoicePreferences } from "../api.js";

const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
const MEAL_TYPES = ["Petit-déjeuner", "Déjeuner", "Dîner"];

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
        className={`flex h-12 w-12 items-center justify-center rounded-xl bg-[#EFECE5] text-xs font-medium text-[#6B6860] ${
          isDisliked ? "opacity-40 grayscale" : ""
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
      className={`h-12 w-12 rounded-xl bg-[#EFECE5] object-cover transition-opacity duration-150 ${
        isDisliked ? "opacity-40 grayscale" : ""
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
  profiles = [],
  activeProfileId,
  onSelectProfile,
  onSaveNewProfile,
  onUpdateProfile,
  onDeleteProfile,
  profileBusy = false,
  favorites = [],
  preselectedFavoriteIds = [],
  onTogglePreselectFavorite,
  onGenerate,
  isGenerating,
  error,
}) {
  const [foodSearch, setFoodSearch] = useState("");
  const [aisleFilter, setAisleFilter] = useState("Tous");
  const [isNamingProfile, setIsNamingProfile] = useState(false);
  const [newProfileName, setNewProfileName] = useState("");
  const [voiceSummary, setVoiceSummary] = useState(null);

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

  const setCustomPref = (rawName, state) => {
    const clean = rawName.trim();
    if (!clean) return;
    setFoodPrefs((prev) => {
      const next = { ...prev };
      const existingKey = Object.keys(next).find(
        (k) => k.toLowerCase() === clean.toLowerCase()
      );
      if (existingKey) {
        next[existingKey] = state;
      } else {
        next[clean] = state;
      }
      return next;
    });
    setFoodSearch("");
  };

  const removePref = (name) => {
    setFoodPrefs((prev) => {
      const next = { ...prev };
      delete next[name];
      return next;
    });
  };

  const handleVoicePreferences = async (audioBlob, filename) => {
    const res = await parseVoicePreferences(audioBlob, filename);
    const normalizeExact = (val) =>
      String(val || "")
        .trim()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();

    const catalogMap = new Map(
      ingredients.map((ing) => [normalizeExact(ing.name), ing.name])
    );

    const resolveExactOrVerbatim = (raw) => {
      const clean = String(raw || "").trim();
      if (!clean) return "";
      return catalogMap.get(normalizeExact(clean)) || clean;
    };

    const nextLikes = (res.likes || []).map(resolveExactOrVerbatim).filter(Boolean);
    const nextDislikes = (res.dislikes || []).map(resolveExactOrVerbatim).filter(Boolean);

    setFoodPrefs((prev) => {
      const next = { ...prev };
      const deleteNormalized = (target) => {
        const targetKey = normalizeExact(target);
        for (const key of Object.keys(next)) {
          if (normalizeExact(key) === targetKey) {
            delete next[key];
          }
        }
      };
      for (const name of nextLikes) {
        deleteNormalized(name);
        next[name] = "like";
      }
      for (const name of nextDislikes) {
        deleteNormalized(name);
        next[name] = "dislike";
      }
      return next;
    });

    setVoiceSummary({
      transcript: res.transcript || "",
      likesCount: nextLikes.length,
      dislikesCount: nextDislikes.length,
    });
  };

  const filteredIngredients = useMemo(() => {
    const q = foodSearch.trim().toLowerCase();
    return ingredients.filter((ing) => {
      const matchAisle = aisleFilter === "Tous" || ing.aisle === aisleFilter;
      const matchSearch = !q || ing.name.toLowerCase().includes(q);
      return matchAisle && matchSearch;
    });
  }, [ingredients, aisleFilter, foodSearch]);

  const likedItems = Object.entries(foodPrefs)
    .filter(([, v]) => v === "like")
    .map(([k]) => k);
  const dislikedItems = Object.entries(foodPrefs)
    .filter(([, v]) => v === "dislike")
    .map(([k]) => k);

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
  const trimmedSearch = foodSearch.trim();

  return (
    <div className="space-y-12">
      {/* Discrete Profiles Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E0D8] pb-4">
        <div className="flex items-center gap-2.5">
          <Bookmark className="h-4 w-4 text-[#6B6860]" strokeWidth={1.5} />
          <select
            value={activeProfileId || ""}
            onChange={(e) => onSelectProfile?.(e.target.value ? Number(e.target.value) : null)}
            disabled={profileBusy}
            aria-label="Profil sauvegardé"
            className="h-8 rounded-lg border border-[#E4E0D8] bg-[#FFFFFF] px-3 text-xs font-medium text-[#141413] focus:border-[#1F3A2E] focus:outline-none"
          >
            <option value="">Dernière configuration</option>
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2">
          {isNamingProfile ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!newProfileName.trim()) return;
                onSaveNewProfile?.(newProfileName.trim());
                setNewProfileName("");
                setIsNamingProfile(false);
              }}
              className="flex items-center gap-2"
            >
              <input
                type="text"
                value={newProfileName}
                onChange={(e) => setNewProfileName(e.target.value)}
                placeholder="Nom du profil"
                autoFocus
                className="h-8 w-36 rounded-lg border border-[#E4E0D8] bg-[#FFFFFF] px-2.5 text-xs text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:outline-none"
              />
              <button
                type="submit"
                disabled={profileBusy || !newProfileName.trim()}
                aria-label="Enregistrer le profil"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#1F3A2E] px-3 text-xs font-medium text-[#F7F5F0] disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Enregistrer</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsNamingProfile(false);
                  setNewProfileName("");
                }}
                aria-label="Annuler"
                className="flex h-8 w-8 items-center justify-center rounded-lg text-[#6B6860] hover:bg-[#EFECE5]"
              >
                <X className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
            </form>
          ) : (
            <>
              <button
                type="button"
                onClick={() => setIsNamingProfile(true)}
                disabled={profileBusy}
                title="Enregistrer comme nouveau profil"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#E4E0D8] bg-[#FFFFFF] px-3 text-xs font-medium text-[#141413] transition-colors duration-150 hover:border-[#141413]/30"
              >
                <Save className="h-3.5 w-3.5 text-[#6B6860]" strokeWidth={1.5} />
                <span>Nouveau profil</span>
              </button>
              {activeProfileId && (
                <>
                  <button
                    type="button"
                    onClick={() => onUpdateProfile?.()}
                    disabled={profileBusy}
                    title="Mettre à jour ce profil"
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#1F3A2E]/10 px-3 text-xs font-medium text-[#1F3A2E] transition-colors duration-150 hover:bg-[#1F3A2E]/15"
                  >
                    <Check className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Mettre à jour</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteProfile?.()}
                    disabled={profileBusy}
                    aria-label="Supprimer le profil"
                    className="flex h-8 w-8 items-center justify-center rounded-lg text-[#6B6860] transition-colors duration-150 hover:bg-[#EFECE5] hover:text-[#B43E2F]"
                  >
                    <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                  </button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {/* Editorial Hero */}
      <header className="space-y-3">
        <h1 className="font-serif text-4xl font-medium tracking-[-0.02em] text-[#141413] md:text-5xl">
          Composer la semaine
        </h1>
        <p className="max-w-xl text-sm leading-relaxed text-[#6B6860]">
          Définissez votre enseigne, votre budget et vos préférences. Le carnet de{" "}
          {targetRecipeCount} recettes est calibré au gramme près selon les valeurs Ciqual.
        </p>
      </header>

      {error && (
        <div className="border-l-2 border-[#B43E2F] pl-4 text-sm font-medium text-[#B43E2F]">
          {error}
        </div>
      )}

      {/* 2-Column Editorial Parameters Layout */}
      <div className="grid grid-cols-1 gap-10 border-t border-[#E4E0D8] pt-10 md:grid-cols-2 md:gap-12">
        {/* Left Column: Store, Budget, Persons */}
        <div className="space-y-10">
          {/* Enseigne */}
          <section className="space-y-4">
            <div className="flex items-baseline justify-between">
              <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                Enseigne
              </h2>
              <span className="text-xs text-[#6B6860]">Indice prix magasin</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {stores.map((s) => {
                const active = config.store === s.name;
                const diffPct = Math.round((s.price_multiplier - 1) * 100);
                const badge =
                  diffPct === 0 ? "0%" : diffPct > 0 ? `+${diffPct}%` : `${diffPct}%`;
                return (
                  <button
                    key={s.name}
                    type="button"
                    onClick={() => setConfig((prev) => ({ ...prev, store: s.name }))}
                    className={`inline-flex items-center gap-2 rounded-full border px-4 py-2 text-xs font-medium transition-colors duration-150 ${
                      active
                        ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                        : "border-[#E4E0D8] bg-[#FFFFFF] text-[#141413] hover:border-[#6B6860]"
                    }`}
                  >
                    <span>{s.name}</span>
                    <span
                      className={`tabular-nums ${
                        active ? "text-[#F7F5F0]/75" : "text-[#6B6860]"
                      }`}
                    >
                      {badge}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          <hr className="border-[#E4E0D8]" />

          {/* Budget */}
          <section className="space-y-5">
            <div className="flex items-end justify-between gap-4">
              <div>
                <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                  Budget semaine
                </h2>
                <p className="mt-1 text-xs tabular-nums text-[#6B6860]">
                  Soit {costPerPersonPerDay.toFixed(2).replace(".", ",")} € / pers / jour
                </p>
              </div>
              <div className="flex items-baseline gap-1 border-b border-[#E4E0D8] pb-1 focus-within:border-[#1F3A2E]">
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
                  className="w-20 bg-transparent text-right font-serif text-3xl font-medium tabular-nums tracking-[-0.02em] text-[#141413] focus:outline-none"
                />
                <span className="font-serif text-xl text-[#6B6860]">€</span>
              </div>
            </div>

            <div>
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
              <div className="mt-2 flex justify-between text-[11px] tabular-nums text-[#6B6860]">
                <span>20 €</span>
                <span>150 €</span>
                <span>300 €</span>
              </div>
            </div>
          </section>

          <hr className="border-[#E4E0D8]" />

          {/* Personnes */}
          <section className="flex items-center justify-between gap-4">
            <div>
              <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                Foyer
              </h2>
              <p className="mt-1 text-xs text-[#6B6860]">
                Quantités ajustées par personne
              </p>
            </div>

            <div className="inline-flex items-center gap-3 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-2 py-1">
              <button
                type="button"
                onClick={() => handlePersonsChange(config.persons - 1)}
                disabled={config.persons <= 1}
                aria-label="Retirer une personne"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#141413] transition-colors duration-150 hover:bg-[#EFECE5] disabled:opacity-35"
              >
                <Minus className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
              <span className="min-w-[4rem] text-center text-sm font-medium tabular-nums text-[#141413]">
                {config.persons} {config.persons > 1 ? "pers." : "pers."}
              </span>
              <button
                type="button"
                onClick={() => handlePersonsChange(config.persons + 1)}
                disabled={config.persons >= 8}
                aria-label="Ajouter une personne"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#141413] transition-colors duration-150 hover:bg-[#EFECE5] disabled:opacity-35"
              >
                <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
            </div>
          </section>
        </div>

        {/* Right Column: Meal Grid & Nutrition Targets */}
        <div className="space-y-10">
          {/* Meal Grid */}
          <section className="space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                  Repas de la semaine
                </h2>
                <p className="mt-1 text-xs tabular-nums text-[#6B6860]">
                  {config.meal_slots.length} créneaux · ~{targetKcalPerMeal} kcal &amp;{" "}
                  {targetProtPerMeal} g prot / repas
                </p>
              </div>
              <div className="flex gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => applyPreset("dej_din")}
                  className="text-[#6B6860] underline-offset-4 hover:text-[#141413] hover:underline"
                >
                  Déj+Dîner
                </button>
                <span className="text-[#E4E0D8]">·</span>
                <button
                  type="button"
                  onClick={() => applyPreset("full")}
                  className="text-[#6B6860] underline-offset-4 hover:text-[#141413] hover:underline"
                >
                  Complet
                </button>
                <span className="text-[#E4E0D8]">·</span>
                <button
                  type="button"
                  onClick={() => applyPreset("lunches")}
                  className="text-[#6B6860] underline-offset-4 hover:text-[#141413] hover:underline"
                >
                  Midis
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[380px] text-center text-xs">
                <thead>
                  <tr className="text-[#6B6860]">
                    <th className="py-2 text-left font-medium" />
                    {DAYS.map((d) => (
                      <th key={d} className="py-2 font-medium">
                        {d.slice(0, 3)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E4E0D8]">
                  {MEAL_TYPES.map((mealType) => (
                    <tr key={mealType}>
                      <td className="py-2.5 pr-3 text-left text-xs font-medium text-[#141413]">
                        {mealType}
                      </td>
                      {DAYS.map((day) => {
                        const active = hasSlot(day, mealType);
                        return (
                          <td key={`${day}-${mealType}`} className="p-1">
                            <button
                              type="button"
                              onClick={() => toggleSlot(day, mealType)}
                              aria-label={`${day} ${mealType}`}
                              className={`mx-auto flex h-7 w-7 items-center justify-center rounded-full border transition-colors duration-150 ${
                                active
                                  ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                                  : "border-[#E4E0D8] bg-transparent text-[#6B6860] hover:border-[#6B6860]"
                              }`}
                            >
                              {active ? <Check className="h-3 w-3" strokeWidth={1.75} /> : "·"}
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

          <hr className="border-[#E4E0D8]" />

          {/* Calories & Protéines */}
          <section className="space-y-6">
            <div>
              <div className="mb-3 flex items-baseline justify-between">
                <span className="text-sm font-medium text-[#141413]">Calories par jour</span>
                <span className="font-serif text-xl font-medium tabular-nums text-[#1F3A2E]">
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
                className="editorial-range"
              />
            </div>

            <div>
              <div className="mb-3 flex items-baseline justify-between">
                <span className="text-sm font-medium text-[#141413]">
                  Protéines minimum / jour
                </span>
                <span className="font-serif text-xl font-medium tabular-nums text-[#1F3A2E]">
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
                className="editorial-range"
              />
            </div>
          </section>
        </div>
      </div>

      {/* Envies & Exclusions Section */}
      <section className="space-y-6 border-t border-[#E4E0D8] pt-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-serif text-2xl font-medium tracking-[-0.02em] text-[#141413]">
              Envies &amp; exclusions
            </h2>
            <p className="mt-1 text-xs text-[#6B6860]">
              Cliquez sur un aliment ou ajoutez n'importe quel ingrédient librement
            </p>
          </div>
          {(likedItems.length > 0 || dislikedItems.length > 0) && (
            <button
              type="button"
              onClick={() => setFoodPrefs({})}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#6B6860] hover:text-[#141413]"
            >
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Tout réinitialiser</span>
            </button>
          )}
        </div>

        {/* Active Chips */}
        {(likedItems.length > 0 || dislikedItems.length > 0) && (
          <div className="flex flex-wrap gap-2">
            {likedItems.map((name) => (
              <button
                key={`like-${name}`}
                type="button"
                onClick={() => removePref(name)}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#1F3A2E]/30 bg-[#1F3A2E]/10 px-3 py-1 text-xs font-medium text-[#1F3A2E]"
              >
                <Heart className="h-3 w-3" strokeWidth={1.5} />
                <span>{name}</span>
                <X className="h-3 w-3 opacity-70" strokeWidth={1.5} />
              </button>
            ))}
            {dislikedItems.map((name) => (
              <button
                key={`dislike-${name}`}
                type="button"
                onClick={() => removePref(name)}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#B43E2F]/30 bg-[#B43E2F]/10 px-3 py-1 text-xs font-medium text-[#B43E2F]"
              >
                <Ban className="h-3 w-3" strokeWidth={1.5} />
                <span>{name}</span>
                <X className="h-3 w-3 opacity-70" strokeWidth={1.5} />
              </button>
            ))}
          </div>
        )}

        {/* Minimalist Search + Voice Note + Instant Free-Text Add */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-start gap-3">
            <div className="relative min-w-[240px] flex-1 max-w-md">
              <Search
                className="absolute left-3.5 top-3 h-4 w-4 text-[#6B6860]"
                strokeWidth={1.5}
              />
              <input
                type="text"
                value={foodSearch}
                onChange={(e) => setFoodSearch(e.target.value)}
                placeholder="Rechercher ou ajouter (ex. porc, coriandre, mangue)"
                className="h-10 w-full rounded-full border border-[#E4E0D8] bg-[#FFFFFF] pl-10 pr-4 text-sm text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:outline-none"
              />
            </div>

            <VoiceNoteButton
              label="Dicter mes envies"
              onAudioReady={handleVoicePreferences}
            />
          </div>

          {voiceSummary && (
            <div className="flex items-start justify-between gap-3 border-l-2 border-[#1F3A2E] bg-[#EFECE5]/60 px-4 py-2.5 text-xs text-[#141413]">
              <div className="space-y-0.5">
                {voiceSummary.transcript && (
                  <p className="text-[#6B6860]">« {voiceSummary.transcript} »</p>
                )}
                <p className="font-medium">
                  Compris : {voiceSummary.likesCount} envie(s) et{" "}
                  {voiceSummary.dislikesCount} exclusion(s) appliquée(s).
                </p>
              </div>
              <button
                type="button"
                onClick={() => setVoiceSummary(null)}
                aria-label="Fermer le résumé vocal"
                className="text-[#6B6860] hover:text-[#141413]"
              >
                <X className="h-3.5 w-3.5" strokeWidth={1.5} />
              </button>
            </div>
          )}

          {trimmedSearch.length > 0 && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setCustomPref(trimmedSearch, "like")}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#1F3A2E] bg-[#1F3A2E]/10 px-3.5 py-1.5 text-xs font-medium text-[#1F3A2E]"
              >
                <Heart className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Ajouter « {trimmedSearch} » à mes envies</span>
              </button>
              <button
                type="button"
                onClick={() => setCustomPref(trimmedSearch, "dislike")}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#B43E2F] bg-[#B43E2F]/10 px-3.5 py-1.5 text-xs font-medium text-[#B43E2F]"
              >
                <Ban className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Ajouter « {trimmedSearch} » à mes exclusions</span>
              </button>
            </div>
          )}

          {/* Discrete Aisle Filters */}
          <div className="flex gap-2 overflow-x-auto pb-1">
            {AISLES.map((aisle) => {
              const active = aisleFilter === aisle;
              return (
                <button
                  key={aisle}
                  type="button"
                  onClick={() => setAisleFilter(aisle)}
                  className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium transition-colors duration-150 ${
                    active
                      ? "bg-[#141413] text-[#F7F5F0]"
                      : "text-[#6B6860] hover:bg-[#EFECE5] hover:text-[#141413]"
                  }`}
                >
                  {aisle}
                </button>
              );
            })}
          </div>
        </div>

        {/* Clean Visual Food Grid on #EFECE5 tiles */}
        <div className="max-h-96 overflow-y-auto pr-1">
          {filteredIngredients.length === 0 ? (
            <p className="py-8 text-center text-sm text-[#6B6860]">
              {ingredients.length === 0
                ? "Chargement du catalogue"
                : "Aucun aliment dans ce rayon pour cette recherche"}
            </p>
          ) : (
            <div className="grid grid-cols-3 gap-3 sm:grid-cols-4 md:grid-cols-6">
              {filteredIngredients.map((ing) => {
                const state = foodPrefs[ing.name];
                const isLiked = state === "like";
                const isDisliked = state === "dislike";
                return (
                  <button
                    key={ing.id}
                    type="button"
                    onClick={() => cycleFoodPref(ing.name)}
                    className={`relative flex flex-col items-center rounded-2xl border p-3 text-center transition-colors duration-150 ${
                      isLiked
                        ? "border-[#1F3A2E] bg-[#EFECE5]"
                        : isDisliked
                        ? "border-[#E4E0D8] bg-[#EFECE5]/60"
                        : "border-transparent bg-[#EFECE5]/75 hover:border-[#E4E0D8]"
                    }`}
                  >
                    {isLiked && (
                      <span className="absolute right-2 top-2 text-[#1F3A2E]">
                        <Heart className="h-3.5 w-3.5" strokeWidth={1.75} />
                      </span>
                    )}
                    {isDisliked && (
                      <span className="absolute right-2 top-2 text-[#B43E2F]">
                        <Ban className="h-3.5 w-3.5" strokeWidth={1.75} />
                      </span>
                    )}

                    <FoodThumbnail src={ing.image_url} alt={ing.name} isDisliked={isDisliked} />
                    <span
                      className={`mt-2 line-clamp-2 text-xs font-medium leading-snug ${
                        isDisliked ? "text-[#6B6860] line-through" : "text-[#141413]"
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

      {/* Discrete "Depuis mon Carnet" section */}
      {favorites.length > 0 && (
        <section className="space-y-4 border-t border-[#E4E0D8] pt-10">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h2 className="font-serif text-xl font-medium tracking-[-0.02em] text-[#141413]">
                Depuis mon Carnet
              </h2>
              <p className="mt-1 text-xs text-[#6B6860]">
                Cochez jusqu'à 3 plats favoris à inclure d'office cette semaine
              </p>
            </div>
            <span className="text-xs tabular-nums text-[#6B6860]">
              {preselectedFavoriteIds.length} / 3 sélectionné(s)
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            {favorites.map((fav) => {
              const active = preselectedFavoriteIds.includes(fav.favorite_id);
              const disabled = !active && preselectedFavoriteIds.length >= 3;
              return (
                <button
                  key={fav.favorite_id}
                  type="button"
                  onClick={() => onTogglePreselectFavorite?.(fav.favorite_id)}
                  disabled={disabled}
                  className={`inline-flex items-center gap-2 rounded-full border px-4 py-2 text-xs font-medium transition-colors duration-150 ${
                    active
                      ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                      : "border-[#E4E0D8] bg-[#FFFFFF] text-[#141413] hover:border-[#1F3A2E] disabled:opacity-40"
                  }`}
                >
                  <Bookmark
                    className={`h-3.5 w-3.5 ${active ? "fill-[#F7F5F0]" : "text-[#6B6860]"}`}
                    strokeWidth={1.5}
                  />
                  <span>{fav.title}</span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Primary Pill CTA */}
      <div className="flex justify-center pt-4">
        <button
          type="button"
          onClick={onGenerate}
          disabled={isGenerating}
          className="inline-flex h-12 items-center justify-center gap-2.5 rounded-full bg-[#1F3A2E] px-8 text-sm font-medium text-[#F7F5F0] transition-transform duration-150 hover:bg-[#162B22] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span>
            {isGenerating
              ? `Préparation des ${targetRecipeCount} recettes`
              : `Générer ${targetRecipeCount} recettes`}
          </span>
          <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
        </button>
      </div>
    </div>
  );
}
