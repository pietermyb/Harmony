import { lazy, Suspense } from "react";
import { Routes, Route } from "react-router-dom";
import ErrorBoundary from "./components/ErrorBoundary";
import Layout from "./components/Layout";
import SearchPage from "./pages/SearchPage";
import VaultsPage from "./pages/VaultsPage";
import DocumentsPage from "./pages/DocumentsPage";
import KnowledgePage from "./pages/KnowledgePage";
import IndexingPage from "./pages/IndexingPage";
import SettingsPage from "./pages/SettingsPage";
import MemoryPage from "./pages/MemoryPage";

// Lazy-load GraphPage so vis-network (~600 kB) is only fetched on demand
const GraphPage = lazy(() => import("./pages/GraphPage"));

function GraphFallback() {
  return (
    <div className="flex items-center justify-center h-full text-text-muted text-sm">
      Loading graph…
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<SearchPage />} />
          <Route path="/vaults" element={<VaultsPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/knowledge" element={<KnowledgePage />} />
          <Route path="/indexing" element={<IndexingPage />} />
          <Route
            path="/graph"
            element={
              <Suspense fallback={<GraphFallback />}>
                <GraphPage />
              </Suspense>
            }
          />
          <Route path="/memory" element={<MemoryPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  );
}
