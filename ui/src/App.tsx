import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Analytics from "./pages/Analytics";
import CaseDetail from "./pages/CaseDetail";
import ClassificationReview from "./pages/ClassificationReview";
import Dashboard from "./pages/Dashboard";
import IdentityResolve from "./pages/IdentityResolve";
import Review from "./pages/Review";
import TrendDetail from "./pages/TrendDetail";
import Trends from "./pages/Trends";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/queue" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/case/:id" element={<CaseDetail />} />
        <Route path="/trends" element={<Trends />} />
        <Route path="/trends/:id" element={<TrendDetail />} />
        <Route path="/classification" element={<ClassificationReview />} />
        <Route path="/resolve" element={<IdentityResolve />} />
        <Route path="/resolve/:id" element={<IdentityResolve />} />
        <Route path="/review" element={<Review />} />
        <Route path="/review/:id" element={<Review />} />
        <Route path="/analytics" element={<Analytics />} />
      </Routes>
    </Layout>
  );
}
