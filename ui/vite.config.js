import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// Dev proxy: the SPA calls /api/* and Vite forwards to the FastAPI backend (single worker).
export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        proxy: {
            "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
        },
    },
});
