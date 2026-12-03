import { defineConfig } from "vite";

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
