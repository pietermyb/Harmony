import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3001,
    proxy: {
      "/api": "http://localhost:8001",
      "/mcp": "http://localhost:8001",
    },
  },
  build: {
    // vis-network standalone bundles vis-data + hammerjs and can't be split further.
    // It's only loaded on demand (lazy GraphPage), so the large chunk is acceptable.
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (
            id.includes("/vis-network/") ||
            id.includes("/vis-data/") ||
            id.includes("/hammerjs/")
          ) {
            return "vis-vendor";
          }
          if (
            id.includes("/react/") ||
            id.includes("/react-dom/") ||
            id.includes("/react-router") ||
            id.includes("/scheduler/")
          ) {
            return "react-vendor";
          }
        },
      },
    },
  },
});
