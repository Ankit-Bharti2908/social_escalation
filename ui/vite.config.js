import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
// Dev proxy: the SPA calls /api/* and Vite forwards to the FastAPI backend (single worker).
export default defineConfig({
    plugins: [react()],
    resolve: {
        alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    server: {
        host: true, // listen on 0.0.0.0 so the dev server is reachable on the LAN
        port: 5173,
        proxy: {
            // Proxy runs on the Vite host, so LAN clients reach the API via /api
            // without needing direct access to the backend port.
            "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
        },
    },
});
