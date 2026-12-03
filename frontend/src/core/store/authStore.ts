import { create } from "zustand";
import type { User } from "@/core/types/domain";

interface AuthState {
  user: User | null;
  token: string | null;
  setAuth: (token: string, user: User) => void;
  logout: () => void;
}

function loadInitialUser(): User | null {
  try {
    const raw = localStorage.getItem("docuexam_user");
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  user: loadInitialUser(),
  token: localStorage.getItem("docuexam_token"),
  setAuth: (token, user) => {
    localStorage.setItem("docuexam_token", token);
    localStorage.setItem("docuexam_user", JSON.stringify(user));
    set({ token, user });
  },
  logout: () => {
    localStorage.removeItem("docuexam_token");
    localStorage.removeItem("docuexam_user");
    set({ token: null, user: null });
  },
}));
