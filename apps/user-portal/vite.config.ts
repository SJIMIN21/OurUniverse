import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API v1 and engine result images are proxied to the backend.
// Default: the shared FastAPI dev server (apps/admin-portal/dev_server, port 8000) that the admin portal also uses.
// `pnpm dev:fixtures` points it at the UI-only fixture server (dev/fixture-server.ts, port 8787) instead.
const API = process.env.UNIVERSE_API ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { "/v1": API, "/results": API } },
});
