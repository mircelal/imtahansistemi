import axios from "axios";

/**
 * Boş / təyin edilməyibsə: nisbi URL (/api → eyni origin nginx gateway və ya Vite proxy).
 * Ayrıca backend hostu lazımdırsa .env-də VITE_API_BASE_URL təyin edin.
 */
function resolveBaseURL(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  if (raw != null && String(raw).trim() !== "") {
    return String(raw).trim().replace(/\/$/, "");
  }
  return "";
}

export const api = axios.create({
  baseURL: resolveBaseURL()
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("auth_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (error) => {
    const status = error?.response?.status;
    const url = String(error?.config?.url ?? "");
    const isAuthCall = url.includes("/api/auth/login") || url.includes("/api/auth/me");
    if (status === 401 && !isAuthCall && typeof window !== "undefined") {
      localStorage.removeItem("auth_token");
      localStorage.removeItem("auth_user");
      const path = window.location.pathname || "";
      if (path !== "/login" && !path.startsWith("/biletle") && !path.startsWith("/bilet/") && !path.startsWith("/verify/") && !path.startsWith("/public")) {
        const next = encodeURIComponent(path + window.location.search);
        window.location.assign(`/login?next=${next}`);
      }
    }
    return Promise.reject(error);
  }
);
