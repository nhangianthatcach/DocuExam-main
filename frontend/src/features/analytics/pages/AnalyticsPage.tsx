import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { roomApi } from "@/features/exam-room/api/roomApi";
import { analyticsApi } from "@/features/analytics/api/analyticsApi";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Card, CardContent, CardHeader } from "@/shared/components/ui/Card";

export function AnalyticsPage() {
  const [selectedRoomId, setSelectedRoomId] = useState<string>("");
  const [queryText, setQueryText] = useState("");

  const { data: rooms = [] } = useQuery({ queryKey: ["rooms"], queryFn: roomApi.list });
  const { data: documents = [] } = useQuery({ queryKey: ["documents"], queryFn: documentsApi.list });

  const activeRoomId = selectedRoomId || rooms[0]?.id || "";

  const { data: stats } = useQuery({
    queryKey: ["room-stats", activeRoomId],
    queryFn: () => analyticsApi.getRoomStats(activeRoomId),
    enabled: Boolean(activeRoomId),
  });

  const benchmarkMutation = useMutation({
    mutationFn: () => {
      const readyIds = documents.filter((d) => d.status === "READY").map((d) => d.id);
      return analyticsApi.runBenchmark(readyIds, queryText, 5);
    },
  });

  const handleBenchmark = (e: FormEvent) => {
    e.preventDefault();
    if (!queryText.trim()) return;
    benchmarkMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Thống kê & Benchmark RAG</h1>
        <p className="text-sm text-slate-500">
          Theo dõi phổ điểm phòng thi, độ chính xác từng câu và xếp hạng truy xuất Hybrid RAG (RRF).
        </p>
      </div>

      {rooms.length > 0 && (
        <div className="flex items-center gap-3">
          <label className="text-sm font-medium text-slate-700">Chọn phòng thi:</label>
          <select
            value={activeRoomId}
            onChange={(e) => setSelectedRoomId(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm bg-white"
          >
            {rooms.map((r) => (
              <option key={r.id} value={r.id}>
                {r.title} ({r.room_code})
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Tổng số bài đã chấm</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">
              {stats?.total_submissions ?? 0}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Điểm trung bình</p>
            <p className="text-2xl font-bold text-indigo-600 mt-1">{stats?.average_score ?? 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Điểm cao nhất</p>
            <p className="text-2xl font-bold text-emerald-600 mt-1">
              {stats?.max_score_achieved ?? 0}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <h2 className="font-semibold text-slate-900">Phổ điểm bài thi</h2>
        </CardHeader>
        <CardContent className="h-72">
          {stats && stats.score_distribution.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats.score_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="range" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex items-center justify-center text-sm text-slate-500">
              Chưa có bài nộp nào được chấm trong phòng thi này.
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="font-semibold text-slate-900">Chế độ Benchmark Hybrid RAG (RRF)</h2>
          <p className="text-xs text-slate-500">
            So sánh thứ hạng pgvector Cosine với PostgreSQL tsvector FTS khi hợp nhất bằng RRF.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleBenchmark} className="flex gap-2">
            <input
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              placeholder="Nhập câu truy vấn thử nghiệm trên các tài liệu đã sẵn sàng..."
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit" disabled={benchmarkMutation.isPending}>
              {benchmarkMutation.isPending ? "Đang chạy..." : "Chạy Benchmark"}
            </Button>
          </form>

          {benchmarkMutation.data && (
            <div className="space-y-3">
              <div className="text-xs text-slate-500">
                Độ trễ: <strong>{benchmarkMutation.data.latency_ms} ms</strong> • Số kết quả:{" "}
                <strong>{benchmarkMutation.data.hits.length}</strong>
              </div>
              {benchmarkMutation.data.hits.map((hit) => (
                <div key={hit.chunk_id} className="rounded-lg border border-slate-200 p-3 bg-slate-50">
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <Badge tone="info">Trang {hit.page_num}</Badge>
                    <Badge>Hạng Vector: {hit.vector_rank ?? "—"}</Badge>
                    <Badge>Hạng FTS: {hit.fts_rank ?? "—"}</Badge>
                    <Badge tone="success">Điểm RRF: {hit.rrf_score}</Badge>
                  </div>
                  <p className="text-xs text-slate-700">{hit.content_preview}...</p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
