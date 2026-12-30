const API_BASE = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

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

export async function fetchProfiles() {
  return request("/api/profiles");
}

export async function createProfile(name, config) {
  return request("/api/profiles", {
    method: "POST",
    body: JSON.stringify({ name, config }),
  });
}

export async function updateProfile(id, name, config) {
  return request(`/api/profiles/${id}`, {
    method: "PUT",
    body: JSON.stringify({ name, config }),
  });
}

export async function deleteProfile(id) {
  return request(`/api/profiles/${id}`, {
    method: "DELETE",
  });
}

export async function fetchFridgeRecipes(payload) {
  return request("/api/fridge-recipes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

async function uploadAudio(path, audioBlob, filename = "note.webm") {
  const formData = new FormData();
  formData.append("file", audioBlob, filename);

  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    body: formData,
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

export async function parseVoicePreferences(audioBlob, filename) {
  return uploadAudio("/api/voice/parse-preferences", audioBlob, filename);
}

export async function parseVoiceFridge(audioBlob, filename) {
  return uploadAudio("/api/voice/parse-fridge", audioBlob, filename);
}

// --- Favorite Recipes (Carnet) ---

export async function fetchFavorites() {
  return request("/api/favorites");
}

export async function saveFavorite(recipe) {
  return request("/api/favorites", {
    method: "POST",
    body: JSON.stringify({ recipe }),
  });
}

export async function deleteFavorite(favoriteId) {
  return request(`/api/favorites/${favoriteId}`, {
    method: "DELETE",
  });
}

// --- Persistent Fridge Inventory ---

export async function fetchFridgeInventory() {
  return request("/api/fridge");
}

export async function addFridgeInventoryItems(payload) {
  return request("/api/fridge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateFridgeInventoryItem(itemId, payload) {
  return request(`/api/fridge/${itemId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteFridgeInventoryItem(itemId) {
  return request(`/api/fridge/${itemId}`, {
    method: "DELETE",
  });
}

export async function clearFridgeInventory() {
  return request("/api/fridge", {
    method: "DELETE",
  });
}
