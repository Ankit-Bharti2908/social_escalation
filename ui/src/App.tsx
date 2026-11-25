import { lazy } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "@/components/Layout";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Cases = lazy(() => import("@/pages/Cases"));
const CaseDetail = lazy(() => import("@/pages/CaseDetail"));
const Analytics = lazy(() => import("@/pages/Analytics"));
const Agents = lazy(() => import("@/pages/Agents"));
const Connectors = lazy(() => import("@/pages/Connectors"));

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="cases" element={<Cases />} />
        <Route path="cases/:id" element={<CaseDetail />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="agents" element={<Agents />} />
        <Route path="connectors" element={<Connectors />} />
      </Route>
    </Routes>
  );
}
