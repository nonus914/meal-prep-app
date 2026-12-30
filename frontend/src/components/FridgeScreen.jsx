import { useEffect, useMemo, useState } from "react";
import {
  Plus,
  Minus,
  X,
  RefreshCw,
  ArrowRight,
  ArrowDown,
  Utensils,
  Bookmark,
  Trash2,
  DoorOpen,
  DoorClosed,
} from "lucide-react";
import {
  addFridgeInventoryItems,
  clearFridgeInventory,
  deleteFridgeInventoryItem,
  fetchFridgeInventory,
  fetchFridgeRecipes,
  parseVoiceFridge,
  updateFridgeInventoryItem,
} from "../api.js";
import VoiceNoteButton from "./VoiceNoteButton.jsx";

const FRIDGE_CACHE_KEY = "mealprep_fridge_cache_v1";

const ZONES = [
  { id: "frais", label: "Frais & Protéines" },
  { id: "legumes", label: "Fruits & Légumes" },
  { id: "placard", label: "Placard & Épicerie" },
  { id: "surgele", label: "Congélateur" },
];

const FLAVOR_OPTIONS = [
  { id: "sale", label: "Salé" },
  { id: "sucre", label: "Sucré" },
  { id: "neutre", label: "Neutre" },
];

function loadCachedFridge() {
  try {
    const raw = localStorage.getItem(FRIDGE_CACHE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch {
    // ignore storage errors
  }
  return [];
}

function FridgeBorderlessPhoto({ src, alt }) {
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

export default function FridgeScreen({
  ingredients = [],
  defaultPersons,
  profileExclusions,
  onSelectRecipe,
  isRecipeFavorited,
  onToggleFavorite,
}) {
  const [inventory, setInventory] = useState(loadCachedFridge);
  const [isOpen, setIsOpen] = useState(false);
  const [doorAnimating, setDoorAnimating] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);

  // Quick-add form state
  const [newName, setNewName] = useState("");
  const [newQty, setNewQty] = useState("");
  const [newZone, setNewZone] = useState("frais");
  const [editingId, setEditingId] = useState(null);
  const [editingQty, setEditingQty] = useState("");
  const [voiceSummary, setVoiceSummary] = useState(null);

  // Optional recipe generation state
  const [persons, setPersons] = useState(defaultPersons || 1);
  const [flavorProfile, setFlavorProfile] = useState("neutre");
  const [strictMode, setStrictMode] = useState(true);
  const [maxPrepMinutes, setMaxPrepMinutes] = useState("");
  const [recipes, setRecipes] = useState([]);
  const [seenTitles, setSeenTitles] = useState([]);
  const [loadingRecipes, setLoadingRecipes] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchFridgeInventory()
      .then((res) => {
        if (Array.isArray(res?.items)) {
          setInventory(res.items);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(FRIDGE_CACHE_KEY, JSON.stringify(inventory));
    } catch {
      // ignore storage errors
    }
  }, [inventory]);

  const openFridge = () => {
    if (isOpen || doorAnimating) return;
    setDoorAnimating(true);
    setTimeout(() => {
      setIsOpen(true);
      setDoorAnimating(false);
    }, 340);
  };

  const closeFridge = () => {
    setIsOpen(false);
    setDoorAnimating(false);
    setConfirmClear(false);
  };

  const suggestions = useMemo(() => {
    const q = newName.trim().toLowerCase();
    if (!q) return [];
    return ingredients
      .filter(
        (ing) =>
          ing.name.toLowerCase().includes(q) &&
          !inventory.some((it) => it.name.toLowerCase() === ing.name.toLowerCase())
      )
      .slice(0, 6);
  }, [ingredients, newName, inventory]);

  const handleAddSingle = async (nameOverride) => {
    const clean = (nameOverride ?? newName).trim();
    if (!clean) return;
    setError("");
    try {
      const res = await addFridgeInventoryItems({
        name: clean,
        quantity: newQty.trim() || null,
        zone: newZone,
      });
      if (Array.isArray(res?.all_items)) {
        setInventory(res.all_items);
      }
      setNewName("");
      setNewQty("");
    } catch (err) {
      setError(err.message || "Impossible d'ajouter cet article");
    }
  };

  const handleVoiceFridge = async (audioBlob, filename) => {
    const res = await parseVoiceFridge(audioBlob, filename);
    const parsedItems = res.items || [];
    if (parsedItems.length > 0) {
      const saved = await addFridgeInventoryItems({
        items: parsedItems.map((it) => ({
          name: it.name,
          quantity: it.quantity || null,
          zone: newZone,
        })),
      });
      if (Array.isArray(saved?.all_items)) {
        setInventory(saved.all_items);
      }
    }
    setVoiceSummary({
      transcript: res.transcript || "",
      count: parsedItems.length,
    });
    if (!isOpen) openFridge();
  };

  const commitQuantityEdit = async (item) => {
    setEditingId(null);
    const trimmed = editingQty.trim();
    try {
      const res = await updateFridgeInventoryItem(item.id, {
        quantity: trimmed,
      });
      if (res?.item) {
        setInventory((prev) =>
          prev.map((it) => (it.id === item.id ? res.item : it))
        );
      }
    } catch (err) {
      setError(err.message || "Impossible de modifier la quantité");
    }
  };

  const handleDeleteItem = async (itemId) => {
    try {
      await deleteFridgeInventoryItem(itemId);
      setInventory((prev) => prev.filter((it) => it.id !== itemId));
    } catch (err) {
      setError(err.message || "Impossible de supprimer cet article");
    }
  };

  const handleClearAll = async () => {
    try {
      await clearFridgeInventory();
      setInventory([]);
      setConfirmClear(false);
    } catch (err) {
      setError(err.message || "Impossible de vider le frigo");
    }
  };

  const runRecipeSearch = async (excludeTitles = []) => {
    if (inventory.length === 0) return;
    setLoadingRecipes(true);
    setError("");
    try {
      const res = await fetchFridgeRecipes({
        items: inventory.map((it) => ({
          name: it.name,
          quantity: it.quantity || null,
        })),
        persons,
        strict_mode: strictMode,
        flavor_profile: flavorProfile,
        exclusions: profileExclusions,
        max_prep_minutes: maxPrepMinutes ? Number(maxPrepMinutes) : null,
        exclude_recipe_titles: excludeTitles,
      });
      const nextRecipes = res.recipes || [];
      setRecipes(nextRecipes);
      setSeenTitles((prev) => {
        const merged = [...prev, ...nextRecipes.map((r) => r.title)];
        return Array.from(new Set(merged)).slice(-30);
      });
    } catch (err) {
      setError(err.message || "Impossible de générer des recettes avec votre stock");
    } finally {
      setLoadingRecipes(false);
    }
  };

  const nonEmptyShelves = useMemo(() => {
    return ZONES.map((z) => ({
      ...z,
      items: inventory.filter((it) => (it.zone || "frais") === z.id),
    })).filter((shelf) => shelf.items.length > 0);
  }, [inventory]);

  const scrollToCook = () => {
    const el = document.getElementById("cook-from-fridge");
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const trimmedName = newName.trim();

  return (
    <div className="space-y-12">
      {/* Editorial Hero */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-3">
          <h1 className="font-serif text-4xl font-medium tracking-[-0.02em] text-[#141413] md:text-5xl">
            Mon Frigo
          </h1>
          <p className="max-w-xl text-sm leading-relaxed text-[#6B6860]">
            Consultez votre stock réel par zone, ajustez vos quantités en un clic ou
            dictez vos courses rentrées à la maison.
          </p>
        </div>

        {isOpen && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={scrollToCook}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-3.5 text-xs font-medium text-[#141413] hover:border-[#1F3A2E]"
            >
              <span>Idées recettes</span>
              <ArrowDown className="h-3.5 w-3.5 text-[#1F3A2E]" strokeWidth={1.5} />
            </button>
            {inventory.length > 0 &&
              (confirmClear ? (
                <div className="inline-flex items-center gap-1.5 rounded-full border border-[#B43E2F]/40 bg-[#FFFFFF] px-3 py-1 text-xs">
                  <span className="text-[#B43E2F]">Tout vider ?</span>
                  <button
                    type="button"
                    onClick={handleClearAll}
                    className="font-semibold text-[#B43E2F] hover:underline"
                  >
                    Confirmer
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmClear(false)}
                    className="text-[#6B6860] hover:text-[#141413]"
                  >
                    Annuler
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmClear(true)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-3.5 text-xs font-medium text-[#6B6860] hover:border-[#B43E2F] hover:text-[#B43E2F]"
                >
                  <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Vider</span>
                </button>
              ))}
            <button
              type="button"
              onClick={closeFridge}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-3.5 text-xs font-medium text-[#6B6860] hover:text-[#141413]"
            >
              <DoorClosed className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Refermer</span>
            </button>
          </div>
        )}
      </header>

      {error && (
        <div className="border-l-2 border-[#B43E2F] pl-4 text-sm font-medium text-[#B43E2F]">
          {error}
        </div>
      )}

      {/* Architectural Closed Facade OR Open 3D Interior */}
      {!isOpen ? (
        <div className="fridge-stage mx-auto max-w-md py-4">
          <button
            type="button"
            onClick={openFridge}
            className={`fridge-door group relative flex h-[380px] w-full flex-col justify-between rounded-[28px] border border-[#D8D3C8] bg-[#EFECE5] p-8 text-left transition-colors hover:border-[#1F3A2E]/40 ${
              doorAnimating ? "fridge-door-open" : ""
            }`}
          >
            {/* Subtle top-bottom architectural divider line */}
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium uppercase tracking-widest text-[#6B6860]">
                Inventaire réfrigérateur
              </span>
              <span className="rounded-full border border-[#D8D3C8] bg-[#F7F5F0] px-3 py-1 text-xs font-medium tabular-nums text-[#141413]">
                {inventory.length}{" "}
                {inventory.length > 1 ? "produits stockés" : "produit stocké"}
              </span>
            </div>

            {/* Minimal vertical metal handle */}
            <div className="pointer-events-none absolute right-7 top-1/2 flex -translate-y-1/2 flex-col items-center gap-2">
              <span className="h-28 w-1.5 rounded-full bg-[#1F3A2E] transition-transform duration-200 group-hover:scale-y-105" />
            </div>

            <div className="space-y-3 pr-8">
              <p className="font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413]">
                Ouvrir mon frigo
              </p>
              <p className="text-xs leading-relaxed text-[#6B6860]">
                Accédez à vos clayettes Frais, Légumes, Placard et Congélateur.
              </p>
              <span className="inline-flex items-center gap-2 pt-1 text-xs font-medium text-[#1F3A2E]">
                <DoorOpen className="h-4 w-4" strokeWidth={1.5} />
                <span>Ouvrir la porte</span>
              </span>
            </div>
          </button>
        </div>
      ) : (
        <div className="space-y-10">
          {/* Quick-Add Bar + Voice Note */}
          <section className="fridge-shelf-enter space-y-4 rounded-2xl border border-[#E4E0D8] bg-[#FFFFFF] p-5">
            <div className="flex flex-wrap items-start gap-3">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && trimmedName) {
                    e.preventDefault();
                    handleAddSingle();
                  }
                }}
                placeholder="Ajouter un produit (ex. Blanc de poulet, Oeufs)"
                className="h-10 min-w-[210px] flex-1 rounded-full border border-[#E4E0D8] bg-[#F7F5F0]/60 px-4 text-sm text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:bg-[#FFFFFF] focus:outline-none"
              />
              <input
                type="text"
                value={newQty}
                onChange={(e) => setNewQty(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && trimmedName) {
                    e.preventDefault();
                    handleAddSingle();
                  }
                }}
                placeholder="Quantité (ex. 400g)"
                className="h-10 w-36 rounded-full border border-[#E4E0D8] bg-[#F7F5F0]/60 px-4 text-sm text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:bg-[#FFFFFF] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => handleAddSingle()}
                disabled={!trimmedName}
                className="inline-flex h-10 items-center gap-1.5 rounded-full bg-[#1F3A2E] px-5 text-xs font-medium text-[#F7F5F0] disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Ajouter</span>
              </button>
              <VoiceNoteButton
                label="Dicter mon frigo"
                onAudioReady={handleVoiceFridge}
              />
            </div>

            {/* Zone Selector Pills */}
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B6860]">
                Zone :
              </span>
              {ZONES.map((z) => {
                const active = newZone === z.id;
                return (
                  <button
                    key={z.id}
                    type="button"
                    onClick={() => setNewZone(z.id)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors duration-150 ${
                      active
                        ? "border-[#141413] bg-[#141413] text-[#F7F5F0]"
                        : "border-[#E4E0D8] bg-[#F7F5F0]/70 text-[#6B6860] hover:text-[#141413]"
                    }`}
                  >
                    {z.label}
                  </button>
                );
              })}
            </div>

            {suggestions.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {suggestions.map((ing) => (
                  <button
                    key={ing.id}
                    type="button"
                    onClick={() => handleAddSingle(ing.name)}
                    className="inline-flex items-center gap-1 rounded-full border border-[#E4E0D8] bg-[#F7F5F0] px-3 py-1 text-xs font-medium text-[#6B6860] hover:border-[#1F3A2E] hover:text-[#141413]"
                  >
                    <Plus className="h-3 w-3" strokeWidth={1.5} />
                    <span>{ing.name}</span>
                  </button>
                ))}
              </div>
            )}

            {voiceSummary && (
              <div className="flex items-start justify-between gap-3 border-l-2 border-[#1F3A2E] bg-[#EFECE5]/60 px-4 py-2.5 text-xs text-[#141413]">
                <div className="space-y-0.5">
                  {voiceSummary.transcript && (
                    <p className="text-[#6B6860]">« {voiceSummary.transcript} »</p>
                  )}
                  <p className="font-medium">
                    {voiceSummary.count > 0
                      ? `${voiceSummary.count} produit(s) enregistré(s) dans votre frigo.`
                      : "Aucun produit identifié dans la note."}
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
          </section>

          {/* Staggered Glass-Shelf Inventory */}
          {nonEmptyShelves.length === 0 ? (
            <div className="fridge-shelf-enter rounded-2xl border border-dashed border-[#D8D3C8] py-12 text-center">
              <p className="text-sm text-[#6B6860]">
                Votre frigo est vide pour le moment. Ajoutez ou dictez vos premiers produits
                ci-dessus.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {nonEmptyShelves.map((shelf, sIdx) => (
                <section
                  key={shelf.id}
                  style={{ animationDelay: `${sIdx * 65}ms` }}
                  className="fridge-shelf-enter rounded-2xl border border-[#E4E0D8] bg-[#FFFFFF]/80 p-5"
                >
                  <div className="mb-3 flex items-baseline justify-between border-b border-[#E4E0D8] pb-2.5">
                    <h2 className="font-serif text-lg font-medium tracking-[-0.02em] text-[#141413]">
                      {shelf.label}
                    </h2>
                    <span className="text-xs tabular-nums text-[#6B6860]">
                      {shelf.items.length}
                    </span>
                  </div>

                  <ul className="divide-y divide-[#E4E0D8]/70">
                    {shelf.items.map((item) => {
                      const isEditing = editingId === item.id;
                      return (
                        <li
                          key={item.id}
                          className="flex items-center justify-between gap-3 py-2.5"
                        >
                          <span className="text-sm font-medium text-[#141413]">
                            {item.name}
                          </span>

                          <div className="flex items-center gap-2">
                            {isEditing ? (
                              <input
                                type="text"
                                value={editingQty}
                                autoFocus
                                onChange={(e) => setEditingQty(e.target.value)}
                                onBlur={() => commitQuantityEdit(item)}
                                onKeyDown={(e) => {
                                  if (e.key === "Enter") commitQuantityEdit(item);
                                  if (e.key === "Escape") setEditingId(null);
                                }}
                                placeholder="ex. 250g"
                                className="h-7 w-28 rounded-lg border border-[#1F3A2E] bg-[#FFFFFF] px-2 text-xs text-[#141413] focus:outline-none"
                              />
                            ) : (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingId(item.id);
                                  setEditingQty(item.quantity || "");
                                }}
                                className="rounded-full border border-[#E4E0D8] bg-[#F7F5F0] px-3 py-1 text-xs tabular-nums text-[#6B6860] hover:border-[#1F3A2E] hover:text-[#141413]"
                              >
                                {item.quantity || "Quantité"}
                              </button>
                            )}

                            <button
                              type="button"
                              onClick={() => handleDeleteItem(item.id)}
                              aria-label={`Retirer ${item.name}`}
                              className="flex h-7 w-7 items-center justify-center rounded-full text-[#6B6860] hover:bg-[#EFECE5] hover:text-[#B43E2F]"
                            >
                              <X className="h-3.5 w-3.5" strokeWidth={1.5} />
                            </button>
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Optional Bottom Section: Cook From Fridge */}
      <section
        id="cook-from-fridge"
        className="space-y-8 border-t border-[#E4E0D8] pt-12"
      >
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-widest text-[#6B6860]">
            Optionnel
          </p>
          <h2 className="font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413]">
            Cuisiner avec mon frigo
          </h2>
          <p className="max-w-xl text-sm text-[#6B6860]">
            Générez 4 recettes à partir des {inventory.length} produit(s) de votre inventaire
            actuel.
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="inline-flex items-center rounded-full border border-[#E4E0D8] bg-[#EFECE5] p-0.5">
            {FLAVOR_OPTIONS.map((opt) => {
              const active = flavorProfile === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setFlavorProfile(opt.id)}
                  className={`rounded-full px-4 py-1.5 text-xs font-medium transition-colors duration-150 ${
                    active
                      ? "bg-[#FFFFFF] text-[#141413] shadow-sm"
                      : "text-[#6B6860] hover:text-[#141413]"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-2 py-1">
              <button
                type="button"
                onClick={() => setPersons((p) => Math.max(1, p - 1))}
                disabled={persons <= 1}
                aria-label="Retirer une personne"
                className="flex h-6 w-6 items-center justify-center rounded-full text-[#141413] hover:bg-[#EFECE5] disabled:opacity-35"
              >
                <Minus className="h-3 w-3" strokeWidth={1.5} />
              </button>
              <span className="min-w-[3.5rem] text-center text-xs font-medium tabular-nums text-[#141413]">
                {persons} pers.
              </span>
              <button
                type="button"
                onClick={() => setPersons((p) => Math.min(8, p + 1))}
                disabled={persons >= 8}
                aria-label="Ajouter une personne"
                className="flex h-6 w-6 items-center justify-center rounded-full text-[#141413] hover:bg-[#EFECE5] disabled:opacity-35"
              >
                <Plus className="h-3 w-3" strokeWidth={1.5} />
              </button>
            </div>

            <select
              value={maxPrepMinutes}
              onChange={(e) => setMaxPrepMinutes(e.target.value)}
              aria-label="Temps maximum"
              className="h-8 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-3 text-xs font-medium text-[#141413] focus:border-[#1F3A2E] focus:outline-none"
            >
              <option value="">Temps libre</option>
              <option value="15">15 min max</option>
              <option value="25">25 min max</option>
              <option value="40">40 min max</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setStrictMode(true)}
            className={`rounded-full border px-4 py-1.5 text-xs font-medium transition-colors duration-150 ${
              strictMode
                ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                : "border-[#E4E0D8] bg-[#FFFFFF] text-[#6B6860] hover:text-[#141413]"
            }`}
          >
            100 % mon frigo strict (+ sel, poivre, huile, eau)
          </button>
          <button
            type="button"
            onClick={() => setStrictMode(false)}
            className={`rounded-full border px-4 py-1.5 text-xs font-medium transition-colors duration-150 ${
              !strictMode
                ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                : "border-[#E4E0D8] bg-[#FFFFFF] text-[#6B6860] hover:text-[#141413]"
            }`}
          >
            Autoriser 1–2 ajouts
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => runRecipeSearch([])}
            disabled={loadingRecipes || inventory.length === 0}
            className="inline-flex h-11 items-center gap-2 rounded-full bg-[#1F3A2E] px-6 text-sm font-medium text-[#F7F5F0] transition-transform duration-150 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <span>
              {loadingRecipes
                ? "Recherche en cours"
                : "Proposer des recettes avec mon stock"}
            </span>
            <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
          </button>

          {recipes.length > 0 && (
            <button
              type="button"
              onClick={() => runRecipeSearch(seenTitles)}
              disabled={loadingRecipes}
              className="inline-flex h-11 items-center gap-2 rounded-full border border-[#E4E0D8] bg-[#FFFFFF] px-5 text-sm font-medium text-[#141413] transition-colors duration-150 hover:border-[#6B6860] disabled:opacity-45"
            >
              <RefreshCw className="h-4 w-4 text-[#6B6860]" strokeWidth={1.5} />
              <span>Autres idées</span>
            </button>
          )}
        </div>

        {recipes.length > 0 && (
          <div className="grid grid-cols-1 gap-x-6 gap-y-10 pt-4 sm:grid-cols-2">
            {recipes.map((rec) => {
              const totalMin = rec.prep_time_min + rec.cook_time_min;
              return (
                <article key={rec.id} className="group relative flex flex-col">
                  <div className="relative">
                    <button
                      type="button"
                      onClick={() => onSelectRecipe(rec)}
                      className="block w-full text-left"
                    >
                      <FridgeBorderlessPhoto src={rec.image_url} alt={rec.title} />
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
                  </div>

                  <button
                    type="button"
                    onClick={() => onSelectRecipe(rec)}
                    className="mt-3 block w-full text-left"
                  >
                    <div className="text-[11px] font-medium uppercase tracking-wider tabular-nums text-[#6B6860]">
                      {totalMin} MIN · {Math.round(rec.kcal_per_portion)} KCAL ·{" "}
                      {Math.round(rec.protein_per_portion)}G PROT
                    </div>

                    <h3 className="mt-1.5 line-clamp-2 font-serif text-[19px] font-medium leading-snug tracking-[-0.02em] text-[#141413] transition-colors duration-150 group-hover:text-[#1F3A2E]">
                      {rec.title}
                    </h3>

                    <p
                      className={`mt-1.5 text-xs font-medium ${
                        rec.is_100_percent_fridge ? "text-[#1F3A2E]" : "text-[#6B6860]"
                      }`}
                    >
                      {rec.is_100_percent_fridge
                        ? "100% frigo"
                        : `Manque : ${rec.missing_ingredients.join(", ")}`}
                    </p>
                  </button>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
