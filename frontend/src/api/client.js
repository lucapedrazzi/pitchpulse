const TOKEN_STORAGE_KEY = "pitchpulse_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function buildQuery(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

/**
 * Wrapper centralizzato su fetch(): allega il token JWT e normalizza gli errori FastAPI/Pydantic.
 */
export async function apiFetch(path, options = {}) {
  const token = getStoredToken();
  const isFormData = options.body instanceof FormData;
  const headers = {
    ...(options.headers || {}),
  };

  if (!isFormData && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return null;
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    let message = `Errore HTTP ${response.status}`;
    if (data && typeof data.detail === "string") {
      message = data.detail;
    } else if (data && Array.isArray(data.detail)) {
      message = data.detail.map((item) => item.msg || "Dato non valido").join("; ");
    }
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  return data;
}

export const authApi = {
  loginJson: (email, password) =>
    apiFetch("/api/auth/login-json", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload) =>
    apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => apiFetch("/api/auth/me"),
  updateTelegram: (chatId) =>
    apiFetch(`/api/auth/me/telegram${buildQuery({ telegram_chat_id: chatId || "" })}`, {
      method: "PATCH",
    }),
  updatePreferences: (payload) =>
    apiFetch("/api/auth/me/preferences", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};

export const centersApi = {
  listApproved: (params = {}) => apiFetch(`/api/centers${buildQuery(params)}`),
  listMy: () => apiFetch("/api/centers/my"),
  listAllAdmin: () => apiFetch("/api/centers/admin/all"),
  getDetail: (id) => apiFetch(`/api/centers/${id}`),
  create: (payload) =>
    apiFetch("/api/centers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  update: (id, payload) =>
    apiFetch(`/api/centers/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  updatePartnership: (id, partnership_status) =>
    apiFetch(`/api/centers/${id}/partnership`, {
      method: "PATCH",
      body: JSON.stringify({ partnership_status }),
    }),
  remove: (id) => apiFetch(`/api/centers/${id}`, { method: "DELETE" }),
  createPitch: (centerId, payload) =>
    apiFetch(`/api/centers/${centerId}/pitches`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updatePitch: (pitchId, payload) =>
    apiFetch(`/api/centers/pitches/${pitchId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deletePitch: (pitchId) =>
    apiFetch(`/api/centers/pitches/${pitchId}`, { method: "DELETE" }),
  createConfig: (pitchId, payload) =>
    apiFetch(`/api/centers/pitches/${pitchId}/configs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  applyPreset: (pitchId, payload) =>
    apiFetch(`/api/centers/pitches/${pitchId}/apply-preset`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateConfig: (configId, payload) =>
    apiFetch(`/api/centers/configs/${configId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteConfig: (configId) =>
    apiFetch(`/api/centers/configs/${configId}`, { method: "DELETE" }),
};

export const bookingsApi = {
  getAvailability: (centerId, targetDate) =>
    apiFetch(
      `/api/bookings/availability${buildQuery({
        center_id: centerId,
        target_date: targetDate,
      })}`
    ),
  listLobby: (params = {}) => apiFetch(`/api/bookings/lobby${buildQuery(params)}`),
  listMy: () => apiFetch("/api/bookings/my"),
  listPendingSplits: () => apiFetch("/api/bookings/pending-splits"),
  create: (payload) =>
    apiFetch("/api/bookings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  decideSplit: (id, approve, manager_note = null) =>
    apiFetch(`/api/bookings/${id}/decision`, {
      method: "PATCH",
      body: JSON.stringify({ approve, manager_note }),
    }),
  update: (id, payload) =>
    apiFetch(`/api/bookings/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  cancel: (id) => apiFetch(`/api/bookings/${id}`, { method: "DELETE" }),
  joinLobby: (id, chosen_role) =>
    apiFetch(`/api/bookings/${id}/join`, {
      method: "POST",
      body: JSON.stringify({ chosen_role }),
    }),
  leaveLobby: (id) => apiFetch(`/api/bookings/${id}/leave`, { method: "DELETE" }),
};

export const ticketsApi = {
  list: (params = {}) => apiFetch(`/api/tickets${buildQuery(params)}`),
  createFormData: (formData) =>
    apiFetch("/api/tickets", {
      method: "POST",
      body: formData,
    }),
  update: (id, payload) =>
    apiFetch(`/api/tickets/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  remove: (id) => apiFetch(`/api/tickets/${id}`, { method: "DELETE" }),
};

export const weatherApi = {
  getForCenter: (centerId, targetDate) =>
    apiFetch(`/api/weather/center/${centerId}${buildQuery({ target_date: targetDate })}`),
};

export const notificationsApi = {
  list: () => apiFetch("/api/notifications"),
  markRead: (id) => apiFetch(`/api/notifications/${id}/read`, { method: "PATCH" }),
  markAllRead: () => apiFetch("/api/notifications/read-all", { method: "PATCH" }),
};
