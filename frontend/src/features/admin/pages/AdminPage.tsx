import { useQuery } from "@tanstack/react-query";
import { Activity, FileCheck2, FileWarning, Users } from "lucide-react";
import { adminApi } from "@/features/admin/api/adminApi";
import type { Role } from "@/core/types/domain";
import { Badge } from "@/shared/components/ui/Badge";
import { Card, CardContent, CardHeader } from "@/shared/components/ui/Card";

const roleNames: Record<Role, string> = {
  ADMIN: "Quản trị viên",
  CREATOR: "Giảng viên",
  STUDENT: "Sinh viên",
};

export function AdminPage() {
  const { data: users = [], isLoading: loadingUsers } = useQuery({
    queryKey: ["admin-users"],
    queryFn: adminApi.listUsers,
  });

  const { data: telemetry, isLoading: loadingTelemetry } = useQuery({
    queryKey: ["admin-telemetry"],
    queryFn: adminApi.getTelemetry,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Quản trị hệ thống & Telemetry</h1>
        <p className="text-sm text-slate-500">
          Giám sát trạng thái vận hành nền tảng, tiến độ xử lý tài liệu và danh sách người dùng.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Tổng số người dùng</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {loadingTelemetry ? "—" : (telemetry?.total_users ?? 0)}
              </p>
            </div>
            <Users className="h-6 w-6 text-indigo-500" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Tài liệu sẵn sàng</p>
              <p className="text-2xl font-bold text-emerald-600 mt-1">
                {loadingTelemetry ? "—" : (telemetry?.ready_documents ?? 0)} /{" "}
                {telemetry?.total_documents ?? 0}
              </p>
            </div>
            <FileCheck2 className="h-6 w-6 text-emerald-500" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Tài liệu bị lỗi</p>
              <p className="text-2xl font-bold text-rose-600 mt-1">
                {loadingTelemetry ? "—" : (telemetry?.failed_documents ?? 0)}
              </p>
            </div>
            <FileWarning className="h-6 w-6 text-rose-500" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Nhật ký AI Telemetry</p>
              <p className="text-2xl font-bold text-indigo-600 mt-1">
                {loadingTelemetry ? "—" : (telemetry?.total_telemetry_logs ?? 0)}
              </p>
            </div>
            <Activity className="h-6 w-6 text-indigo-500" />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex items-center justify-between">
          <h2 className="font-semibold text-slate-900">Danh sách người dùng đã đăng ký</h2>
          <Badge tone={telemetry?.status === "healthy" ? "success" : "info"}>
            Hệ thống: {telemetry?.status === "healthy" ? "Hoạt động ổn định" : "Đang kiểm tra"}
          </Badge>
        </CardHeader>
        <CardContent className="p-0 overflow-x-auto">
          {loadingUsers ? (
            <p className="p-5 text-sm text-slate-500">Đang tải danh sách người dùng...</p>
          ) : users.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">Chưa có người dùng nào đăng ký.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Họ và tên</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Vai trò</th>
                  <th className="px-5 py-3">Trạng thái</th>
                  <th className="px-5 py-3">Ngày tham gia</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-medium text-slate-900">{u.full_name}</td>
                    <td className="px-5 py-3 text-slate-600">{u.email}</td>
                    <td className="px-5 py-3">
                      <Badge tone={u.role === "ADMIN" ? "info" : "default"}>
                        {roleNames[u.role]}
                      </Badge>
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={u.is_active ? "success" : "danger"}>
                        {u.is_active ? "Đang hoạt động" : "Tạm khóa"}
                      </Badge>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {new Date(u.created_at).toLocaleDateString("vi-VN")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
