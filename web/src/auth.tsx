import { createContext, useContext, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { api, clearToken, getToken, saveToken } from "./api";

type Auth = {
  loggedIn: boolean;
  logIn: (email: string, password: string) => Promise<void>;
  logOut: () => void;
};

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loggedIn, setLoggedIn] = useState(() => getToken() !== null);

  async function logIn(email: string, password: string) {
    saveToken((await api.login(email, password)).access_token);
    setLoggedIn(true);
  }

  function logOut() {
    clearToken();
    setLoggedIn(false);
  }

  return <AuthContext value={{ loggedIn, logIn, logOut }}>{children}</AuthContext>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside AuthProvider");
  return auth;
}

/** Shows the page only to logged-in users. The API makes the real check. */
export function RequireLogin({ children }: { children: ReactNode }) {
  const { loggedIn } = useAuth();
  const { pathname } = useLocation();
  return loggedIn ? children : <Navigate to="/login" state={{ from: pathname }} replace />;
}
