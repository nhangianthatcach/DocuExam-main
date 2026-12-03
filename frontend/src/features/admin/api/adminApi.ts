import { apiClient } from "@/core/api/client";
import type { AdminTelemetry, User } from "@/core/types/domain";

export const adminApi = {
  listUsers: async (): Promise<User[]> => {
    const { data } = await apiClient.get<User[]>("/admin/users");
    return data;
  },
  getTelemetry: async (): Promise<AdminTelemetry> => {
    const { data } = await apiClient.get<AdminTelemetry>("/admin/telemetry");
    return data;
  },
};
