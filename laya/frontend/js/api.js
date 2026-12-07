/**
 * HTTP API client wrapper for Laya FastAPI Backend (with Bearer auth).
 */
window.LayaAPI = (function () {
  const BASE = "";
  const TOKEN_KEY = "tp_auth_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  }

  async function request(path, options = {}) {
    const token = getToken();
    const headers = {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    };
    const res = await fetch(`${BASE}${path}`, {
      ...options,
      headers,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg =
        data.message ||
        (Array.isArray(data.detail)
          ? data.detail.map((d) => d.msg || String(d)).join("; ")
          : data.detail) ||
        `Request failed (${res.status})`;
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function qs(params) {
    const search = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== "") {
        search.set(k, String(v).trim());
      }
    });
    return search.toString();
  }

  return {
    getToken,
    setToken,
    health: () => request("/api/health"),

    // Auth
    register: (payload) =>
      request("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
    login: (payload) =>
      request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
    me: () => request("/api/auth/me"),
    updateProfile: (payload) =>
      request("/api/auth/profile", { method: "PATCH", body: JSON.stringify(payload) }),
    logout: () => request("/api/auth/logout", { method: "POST" }),

    // Discovery helpers
    suggestPlaces: (q, limit = 6) =>
      request(`/api/places/suggest?${qs({ q, limit })}`),
    getCurrencyRates: (base = "USD") =>
      request(`/api/currency/rates?${qs({ base })}`),
    searchFares: (payload) => request("/api/fares/search", { method: "POST", body: JSON.stringify(payload) }),
    resolveFareOrigin: (lat, lon) => request(`/api/fares/resolve-origin?${qs({ lat, lon })}`),
    searchHotels: (params) => request(`/api/search/hotels?${qs({ ...params, user_id: params?.user_id, persist: true })}`),
    searchPlaces: (params) => request(`/api/search/places?${qs({ ...params, user_id: params?.user_id })}`),
    searchRestaurants: (params) => request(`/api/search/restaurants?${qs({ ...params, user_id: params?.user_id })}`),
    getWeather: (params) => request(`/api/weather?${qs(params)}`),

    // AI Tourist Guide
    planGuidedTrip: (payload) =>
      request("/api/agent/plan", { method: "POST", body: JSON.stringify(payload) }),
    chatWithGuide: (payload) =>
      request("/api/agent/chat", { method: "POST", body: JSON.stringify(payload) }),
    interpretVoiceCommand: (message, context = {}) =>
      request("/api/agent/interpret", { method: "POST", body: JSON.stringify({ message, context }) }),
    loadTripGuide: (tripId, userId) =>
      request(`/api/agent/trips/${encodeURIComponent(tripId)}/guide?${qs({ user_id: userId })}`),

    // Preferences, Trips & History
    getPreferences: (userId) => request(`/api/preferences/${encodeURIComponent(userId)}`),
    savePreferences: (payload) =>
      request("/api/preferences", { method: "PUT", body: JSON.stringify(payload) }),
    getSearchHistory: (params) => request(`/api/search/history?${qs(params)}`),
    listTrips: (params) => request(`/api/trips?${qs(params)}`),
    updateTrip: (tripId, payload) =>
      request(`/api/trips/${encodeURIComponent(tripId)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    buildItinerary: (tripId, payload) =>
      request(`/api/trips/${encodeURIComponent(tripId)}/itinerary`, {
        method: "POST",
        body: JSON.stringify(payload || {}),
      }),
  };
})();
