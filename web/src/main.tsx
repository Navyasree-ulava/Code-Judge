import "@fontsource-variable/martian-mono";
import "@fontsource-variable/schibsted-grotesk";
import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Outlet, Route, Routes, useLocation } from "react-router";
import { AuthProvider, RequireLogin, useAuth } from "./auth";
import { LoadBoundary } from "./LoadBoundary";
import { Landing } from "./landing/Landing";
import { History } from "./pages/History";
import { Login } from "./pages/Login";
import { ProblemPage } from "./pages/ProblemPage";
import { Profile } from "./pages/Profile";
import { Problems } from "./pages/Problems";
import { SubmissionPage } from "./pages/SubmissionPage";
import { ThemeButton, ThemeProvider } from "./theme";
import "./styles.css";

function Header() {
  const { loggedIn } = useAuth();
  return (
    <header className="site-header">
      <Link to="/" className="brand">
        <img src="/icon.svg" alt="" width="24" height="24" />
        <span>Code Judge</span>
      </Link>
      <nav aria-label="Main">
        <NavLink to="/problems">Problems</NavLink>
        {loggedIn && <NavLink to="/submissions">Submissions</NavLink>}
      </nav>
      <div className="account">
        <ThemeButton />
        {loggedIn ? (
          <NavLink className="button quiet" to="/profile">
            Profile
          </NavLink>
        ) : (
          <Link className="button quiet" to="/login">
            Log in
          </Link>
        )}
      </div>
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
      <LoadBoundary key={pathname}>
        <Outlet />
      </LoadBoundary>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Landing />} />
              <Route path="login" element={<Login />} />
              <Route path="problems" element={<Problems />} />
              <Route path="problems/:slug" element={<ProblemPage />} />
              <Route
                path="profile"
                element={
                  <RequireLogin>
                    <Profile />
                  </RequireLogin>
                }
              />
              <Route
                path="submissions/:id"
                element={
                  <RequireLogin>
                    <SubmissionPage />
                  </RequireLogin>
                }
              />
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
    </ThemeProvider>
  </StrictMode>,
);
