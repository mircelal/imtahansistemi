import { create } from "zustand";

type AuthUser = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  linked_student_id?: number | null;
};

type AuthState = {
  token: string | null;
  user: AuthUser | null;
  setToken: (token: string | null) => void;
  setUser: (user: AuthState["user"]) => void;
  logout: () => void;
};

const USER_STORAGE_KEY = "auth_user";

function readCachedUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthUser;
    if (!parsed || typeof parsed.id !== "number" || typeof parsed.role !== "string") return null;
    return parsed;
  } catch {
    return null;
  }
}

function writeCachedUser(user: AuthUser | null) {
  if (user) localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  else localStorage.removeItem(USER_STORAGE_KEY);
}

export const useAuthStore = create<AuthState>((set) => ({
  token: localStorage.getItem("auth_token"),
  // Refresh/F5: token + cached user → AuthBootScreen flaşı olmasın; /me yeniləyir
  user: localStorage.getItem("auth_token") ? readCachedUser() : null,
  setToken: (token) => {
    if (token) {
      localStorage.setItem("auth_token", token);
    } else {
      localStorage.removeItem("auth_token");
      writeCachedUser(null);
    }
    set({ token });
  },
  setUser: (user) => {
    writeCachedUser(user);
    set({ user });
  },
  logout: () => {
    localStorage.removeItem("auth_token");
    writeCachedUser(null);
    set({ token: null, user: null });
  }
}));
