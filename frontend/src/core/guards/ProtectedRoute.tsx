import { Navigate, Outlet } from "react-router-dom";
import { useAuthStore } from "@/core/store/authStore";
import type { Role } from "@/core/types/domain";

interface ProtectedRouteProps {
  allowedRoles?: Role[];
}

export function ProtectedRoute({ allowedRoles }: ProtectedRouteProps) {
  const { user, token } = useAuthStore();

  if (!token || !user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to={user.role === "STUDENT" ? "/room" : "/documents"} replace />;
  }

  return <Outlet />;
}
