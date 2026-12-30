const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let detail = `Erreur serveur (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore JSON parse error
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function fetchStores() {
  return request("/api/stores");
}

export async function fetchIngredients(params = {}) {
  const query = new URLSearchParams();
  if (params.aisle) query.set("aisle", params.aisle);
  if (params.search) query.set("search", params.search);
  if (Array.isArray(params.diets)) {
    params.diets.forEach((d) => query.append("diet", d));
  }
  const qs = query.toString();
  return request(`/api/ingredients${qs ? `?${qs}` : ""}`);
}

export async function updateIngredientPrice(id, avgPricePerKg) {
  return request(`/api/ingredients/${id}/price`, {
    method: "PUT",
    body: JSON.stringify({ avg_price_per_kg: Number(avgPricePerKg) }),
  });
}

export async function generateRecipes(payload) {
  return request("/api/generate-recipes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchShoppingList(payload) {
  return request("/api/shopping-list", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
