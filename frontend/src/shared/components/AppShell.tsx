import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  BookOpenCheck,
  FileText,
  GraduationCap,
  LogOut,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useAuthStore } from "@/core/store/authStore";
import type { Role } from "@/core/types/domain";
import { Button } from "@/shared/components/ui/Button";
import { Badge } from "@/shared/components/ui/Badge";

const roleLabels: Record<Role, string> = {
  ADMIN: "Quản trị viên",
  CREATOR: "Giảng viên",
  STUDENT: "Sinh viên",
};

export function AppShell() {
  const { user, logout } = useAuthStore();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const navItems =
    user?.role === "STUDENT"
      ? [{ to: "/room", label: "Phòng thi trực tuyến", icon: GraduationCap }]
      : [
          { to: "/documents", label: "Quản lý tài liệu", icon: FileText },
          { to: "/exams", label: "Đề thi & Đối chiếu", icon: BookOpenCheck },
          { to: "/analytics", label: "Thống kê & Benchmark", icon: BarChart3 },
          { to: "/room", label: "Phòng thi trực tuyến", icon: GraduationCap },
          ...(user?.role === "ADMIN"
            ? [{ to: "/admin", label: "Quản trị hệ thống", icon: ShieldCheck }]
            : []),
        ];

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col shrink-0">
        <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-indigo-600 flex items-center justify-center">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-white">DocuExam AI</div>
            <div className="text-xs text-slate-400">Nền tảng Hybrid RAG</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-indigo-600 text-white"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800 space-y-3">
          {user && (
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="text-sm font-medium text-white truncate">{user.full_name}</p>
                <p className="text-xs text-slate-400 truncate">{user.email}</p>
              </div>
              <Badge tone="info">{roleLabels[user.role]}</Badge>
            </div>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={handleLogout}
            className="w-full text-slate-300 hover:text-white hover:bg-slate-800"
          >
            <LogOut className="h-4 w-4" />
            Đăng xuất
          </Button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-7xl mx-auto p-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
