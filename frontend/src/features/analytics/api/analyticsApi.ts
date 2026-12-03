import { apiClient } from "@/core/api/client";
import type { BenchmarkResult, RoomStatistics } from "@/core/types/domain";

export const analyticsApi = {
  getRoomStats: async (roomId: string): Promise<RoomStatistics> => {
    const { data } = await apiClient.get<RoomStatistics>(`/analytics/rooms/${roomId}`);
    return data;
  },
  runBenchmark: async (
    documentIds: string[],
    query: string,
    topK: number = 5
  ): Promise<BenchmarkResult> => {
    const { data } = await apiClient.post<BenchmarkResult>("/analytics/benchmark", {
      document_ids: documentIds,
      query,
      top_k: topK,
    });
    return data;
  },
};
