import { defineConfig } from "vite";

// In development the Flask backend runs on port 5000 (python app.py in backend/).
const backend = process.env.CARSENSE_API ?? "http://localhost:5000";

export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      "/api": backend,
      "/media": backend,
    },
  },
  preview: {
    proxy: {
      "/api": backend,
      "/media": backend,
    },
  },
});
