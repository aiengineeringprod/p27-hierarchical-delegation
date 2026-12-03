import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/redoc"].map(
    (path) => [path, `http://127.0.0.1:${process.env.P27_API_PORT || 8227}`],
  ),
);

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
