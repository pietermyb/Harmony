import { Routes, Route } from "react-router-dom";
import Layout from "./components/Layout";
import SearchPage from "./pages/SearchPage";
import VaultsPage from "./pages/VaultsPage";
import DocumentsPage from "./pages/DocumentsPage";
import KnowledgePage from "./pages/KnowledgePage";
import IndexingPage from "./pages/IndexingPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<SearchPage />} />
        <Route path="/vaults" element={<VaultsPage />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/indexing" element={<IndexingPage />} />
      </Route>
    </Routes>
  );
}
