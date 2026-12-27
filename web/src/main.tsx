import "@fontsource-variable/martian-mono";
import "@fontsource-variable/schibsted-grotesk";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation } from "react-router";
import { AuthProvider, RequireLogin, useAuth } from "./auth";
import { Landing } from "./landing/Landing";
import { History } from "./pages/History";
import { Login } from "./pages/Login";
import { Problems } from "./pages/Problems";
import "./styles.css";

// The code editor is large, so it is downloaded only when a problem is opened.
const ProblemPage = lazy(() => import("./pages/ProblemPage"));

function Header() {
  const { loggedIn, logOut } = useAuth();
  return (
    <header className="site-header">
      <Link to="/" className="brand">
        <img src="/icon.svg" alt="" width="26" height="26" />
        <span>Code Judge</span>
      </Link>
      <nav aria-label="Main">
        <NavLink to="/problems">Problems</NavLink>
        {loggedIn && <NavLink to="/submissions">Submissions</NavLink>}
        {loggedIn ? (
          <button className="link" onClick={logOut}>
            Log out
          </button>
        ) : (
          <NavLink to="/login">Log in</NavLink>
        )}
      </nav>
    </header>
  );
}

function Layout() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0); // in braces: newer browsers return a value React must not get
  }, [pathname]);
  return (
    <>
      <Header />
      <Suspense fallback={<main className="page">Loading…</main>}>
        <Outlet />
      </Suspense>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Landing />} />
            <Route path="login" element={<Login />} />
            <Route path="problems" element={<Problems />} />
            <Route path="problems/:slug" element={<ProblemPage />} />
            <Route
              path="submissions"
              element={
                <RequireLogin>
                  <History />
                </RequireLogin>
              }
            />
            <Route
              path="*"
              element={
                <main className="page">
                  <h1>Page not found</h1>
                  <Link to="/problems">See all problems</Link>
                </main>
              }
            />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
);
