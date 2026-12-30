import { useMemo, useState } from "react";
import {
  Bookmark,
  Search,
  Trash2,
  Check,
  Plus,
  Utensils,
  ArrowRight,
} from "lucide-react";

function FavoriteBorderlessPhoto({ src, alt }) {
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

export default function FavoritesScreen({
  favorites = [],
  preselectedFavoriteIds = [],
  onTogglePreselectFavorite,
  onDeleteFavorite,
  onSelectRecipe,
  onGoConfig,
}) {
  const [search, setSearch] = useState("");

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return favorites;
    return favorites.filter((fav) => {
      const rec = fav.recipe || {};
      const titleMatch = (fav.title || "").toLowerCase().includes(q);
      const ingMatch = (rec.ingredients || []).some((i) =>
        (i.name || "").toLowerCase().includes(q)
      );
      return titleMatch || ingMatch;
    });
  }, [favorites, search]);

  if (!favorites.length) {
    return (
      <div className="py-16 text-center">
        <Bookmark className="mx-auto h-6 w-6 text-[#6B6860]" strokeWidth={1.5} />
        <h1 className="mt-4 font-serif text-3xl font-medium tracking-[-0.02em] text-[#141413]">
          Votre carnet est vide
        </h1>
        <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-[#6B6860]">
          Enregistrez vos recettes préférées depuis la semaine ou Mon Frigo grâce à l'icône
          signet pour les retrouver ici et les réutiliser en 1 clic.
        </p>
        <button
          type="button"
          onClick={onGoConfig}
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-[#1F3A2E] px-6 text-sm font-medium text-[#F7F5F0]"
        >
          <span>Composer ma semaine</span>
          <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-widest text-[#6B6860]">
            {favorites.length} {favorites.length > 1 ? "recettes enregistrées" : "recette enregistrée"}
          </p>
          <h1 className="font-serif text-4xl font-medium tracking-[-0.02em] text-[#141413] md:text-5xl">
            Mon Carnet
          </h1>
        </div>

        {preselectedFavoriteIds.length > 0 && (
          <button
            type="button"
            onClick={onGoConfig}
            className="inline-flex h-10 items-center gap-2 rounded-full bg-[#1F3A2E] px-5 text-xs font-medium text-[#F7F5F0]"
          >
            <span>
              {preselectedFavoriteIds.length} pré-sélectionnée(s) · Configurer la semaine
            </span>
            <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} />
          </button>
        )}
      </header>

      <div className="relative max-w-md">
        <Search
          className="absolute left-3.5 top-3 h-4 w-4 text-[#6B6860]"
          strokeWidth={1.5}
        />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Rechercher dans mon carnet"
          className="h-10 w-full rounded-full border border-[#E4E0D8] bg-[#FFFFFF] pl-10 pr-4 text-sm text-[#141413] placeholder:text-[#6B6860] focus:border-[#1F3A2E] focus:outline-none"
        />
      </div>

      {filtered.length === 0 ? (
        <p className="py-10 text-center text-sm text-[#6B6860]">
          Aucune recette ne correspond à « {search} ».
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((fav) => {
            const rec = fav.recipe || {};
            const totalMin = (rec.prep_time_min || 0) + (rec.cook_time_min || 0);
            const isPreselected = preselectedFavoriteIds.includes(fav.favorite_id);
            const canSelectMore = preselectedFavoriteIds.length < 3 || isPreselected;

            return (
              <article key={fav.favorite_id} className="group flex flex-col">
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => onSelectRecipe(rec)}
                    className="block w-full text-left focus-visible:outline-none"
                  >
                    <FavoriteBorderlessPhoto src={rec.image_url} alt={fav.title} />
                  </button>

                  <button
                    type="button"
                    onClick={() => onDeleteFavorite(fav.favorite_id)}
                    aria-label={`Supprimer ${fav.title} du carnet`}
                    className="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-full border border-[#E4E0D8]/70 bg-white/85 text-[#6B6860] backdrop-blur-md transition-colors duration-150 hover:bg-white hover:text-[#B43E2F]"
                  >
                    <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => onSelectRecipe(rec)}
                  className="mt-3 block text-left"
                >
                  <div className="text-[11px] font-medium uppercase tracking-wider tabular-nums text-[#6B6860]">
                    {totalMin} MIN · {Math.round(rec.kcal_per_portion || 0)} KCAL ·{" "}
                    {Math.round(rec.protein_per_portion || 0)}G PROT
                  </div>
                  <h3 className="mt-1.5 line-clamp-2 font-serif text-[19px] font-medium leading-snug tracking-[-0.02em] text-[#141413] transition-colors duration-150 group-hover:text-[#1F3A2E]">
                    {fav.title}
                  </h3>
                </button>

                <div className="mt-3">
                  <button
                    type="button"
                    onClick={() => onTogglePreselectFavorite(fav.favorite_id)}
                    disabled={!canSelectMore}
                    className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3.5 text-xs font-medium transition-colors duration-150 ${
                      isPreselected
                        ? "border-[#1F3A2E] bg-[#1F3A2E] text-[#F7F5F0]"
                        : "border-[#E4E0D8] bg-[#FFFFFF] text-[#141413] hover:border-[#1F3A2E] disabled:opacity-40"
                    }`}
                  >
                    {isPreselected ? (
                      <>
                        <Check className="h-3.5 w-3.5" strokeWidth={1.5} />
                        <span>Pré-sélectionnée pour ma semaine</span>
                      </>
                    ) : (
                      <>
                        <Plus className="h-3.5 w-3.5 text-[#1F3A2E]" strokeWidth={1.5} />
                        <span>Pré-sélectionner pour ma semaine</span>
                      </>
                    )}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
