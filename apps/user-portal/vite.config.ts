import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API v1 and engine result images are proxied to the backend.
// Today that is the dev fixture server (dev/fixture-server.ts); later server/.
const API = process.env.UNIVERSE_API ?? "http://localhost:8787";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/v1": API, "/results": API } },
});
