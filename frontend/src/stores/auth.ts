import { create } from "zustand";
import type { User } from "../types";
import { getToken, setToken } from "../services/api";

interface AuthState {
  user: User | null;
  ready: boolean;
  setUser: (user: User | null) => void;
  signOut: () => void;
}

export const useAuth = create<AuthState>((set) => ({
  user: null,
  ready: Boolean(getToken()),
  setUser: (user) => set({ user, ready: true }),
  signOut: () => {
    setToken(null);
    set({ user: null, ready: true });
  },
}));
