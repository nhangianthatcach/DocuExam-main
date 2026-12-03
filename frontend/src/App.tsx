import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ProtectedRoute } from "@/core/guards/ProtectedRoute";
import { AppShell } from "@/shared/components/AppShell";
import { LoginPage } from "@/features/auth/pages/LoginPage";
import { RegisterPage } from "@/features/auth/pages/RegisterPage";
import { DocumentsPage } from "@/features/documents/pages/DocumentsPage";
import { ExamsPage } from "@/features/exams/pages/ExamsPage";
import { ExamRoomPage } from "@/features/exam-room/pages/ExamRoomPage";
import { AnalyticsPage } from "@/features/analytics/pages/AnalyticsPage";
import { AdminPage } from "@/features/admin/pages/AdminPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10_000,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route element={<ProtectedRoute />}>
            <Route element={<AppShell />}>
              <Route element={<ProtectedRoute allowedRoles={["CREATOR", "ADMIN"]} />}>
                <Route path="/documents" element={<DocumentsPage />} />
                <Route path="/exams" element={<ExamsPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
              </Route>

              <Route element={<ProtectedRoute allowedRoles={["ADMIN"]} />}>
                <Route path="/admin" element={<AdminPage />} />
              </Route>

              <Route path="/room" element={<ExamRoomPage />} />
            </Route>
          </Route>

          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
