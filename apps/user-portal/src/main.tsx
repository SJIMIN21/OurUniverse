import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./i18n";
import "./styles.css";
import { AuthProvider } from "./lib/auth";
import Layout from "./components/Layout";
import Landing from "./pages/Landing";
import Join from "./pages/Join";
import SignIn from "./pages/SignIn";
import Dashboard from "./pages/Dashboard";
import Contribution from "./pages/Contribution";
import Explore from "./pages/Explore";
import Settings from "./pages/Settings";
import Community from "./pages/Community";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Landing />} />
            <Route path="join" element={<Join />} />
            <Route path="signin" element={<SignIn />} />
            <Route path="me" element={<Dashboard />} />
            <Route path="me/history" element={<Contribution />} />
            <Route path="explore" element={<Explore />} />
            <Route path="community" element={<Community />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<main className="page"><h1 className="page-title">Page not found</h1></main>} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>,
);
