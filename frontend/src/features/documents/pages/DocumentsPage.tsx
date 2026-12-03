import { useState, type DragEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { Eye, FileText, Trash2, UploadCloud } from "lucide-react";
import { documentsApi } from "@/features/documents/api/documentsApi";
import type { DocumentStatus } from "@/core/types/domain";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Card, CardContent, CardHeader } from "@/shared/components/ui/Card";

const statusTone: Record<DocumentStatus, "info" | "success" | "danger"> = {
  PROCESSING: "info",
  READY: "success",
  FAILED: "danger",
};

const statusLabel: Record<DocumentStatus, string> = {
  PROCESSING: "Đang xử lý",
  READY: "Sẵn sàng",
  FAILED: "Thất bại",
};

const errorCodeMessages: Record<string, string> = {
  UNSUPPORTED_FILE_TYPE: "Định dạng không hỗ trợ: Chỉ chấp nhận tệp PDF hoặc DOCX.",
  EMPTY_FILE: "Tệp rỗng: Không thể tải lên tệp dung lượng 0 KB.",
  FILE_TOO_LARGE: "Vượt quá dung lượng: Kích thước tối đa cho phép là 20 MB.",
  PASSWORD_PROTECTED_PDF: "Tệp PDF được bảo vệ bằng mật khẩu không được hỗ trợ.",
  SCANNED_PDF_NO_TEXT: "Tệp PDF dạng ảnh scan không có lớp văn bản trích xuất được.",
  INVALID_DOCX: "Tệp DOCX bị hỏng hoặc đang được đặt mật khẩu.",
  EMPTY_DOCUMENT_TEXT: "Tài liệu không chứa nội dung văn bản hợp lệ.",
};

const MAX_BYTES = 20 * 1024 * 1024;

export function DocumentsPage() {
  const queryClient = useQueryClient();
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const { data: documents = [], isLoading } = useQuery({
    queryKey: ["documents"],
    queryFn: documentsApi.list,
    refetchInterval: (query) => {
      const items = query.state.data ?? [];
      return items.some((d) => d.status === "PROCESSING") ? 3000 : false;
    },
  });

  const { data: chunks = [] } = useQuery({
    queryKey: ["document-chunks", selectedDocId],
    queryFn: () => documentsApi.getChunks(selectedDocId!),
    enabled: Boolean(selectedDocId),
  });

  const uploadMutation = useMutation({
    mutationFn: documentsApi.upload,
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (err: unknown) => {
      if (axios.isAxiosError(err)) {
        const data = err.response?.data as { error_code?: string; message?: string } | undefined;
        if (data?.error_code && errorCodeMessages[data.error_code]) {
          setUploadError(errorCodeMessages[data.error_code]);
          return;
        }
        if (data?.message) {
          setUploadError(`Lỗi tải lên: ${data.message}`);
          return;
        }
      }
      setUploadError("Tải lên thất bại. Vui lòng kiểm tra tệp PDF hoặc DOCX hợp lệ (≤ 20 MB).");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: documentsApi.remove,
    onSuccess: () => {
      if (selectedDocId) setSelectedDocId(null);
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const file = files[0];
    const ext = file.name.toLowerCase();
    if (!ext.endsWith(".pdf") && !ext.endsWith(".docx")) {
      setUploadError(errorCodeMessages.UNSUPPORTED_FILE_TYPE);
      return;
    }
    if (file.size === 0) {
      setUploadError(errorCodeMessages.EMPTY_FILE);
      return;
    }
    if (file.size > MAX_BYTES) {
      setUploadError(errorCodeMessages.FILE_TOO_LARGE);
      return;
    }
    uploadMutation.mutate(file);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Quản lý tài liệu tri thức</h1>
        <p className="text-sm text-slate-500">
          Tải lên tài liệu PDF hoặc DOCX (≤ 20 MB). Hệ thống xử lý bất đồng bộ qua Celery để tách đoạn và tạo vector nhúng cho Hybrid RAG.
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          isDragging ? "border-indigo-500 bg-indigo-50" : "border-slate-300 bg-white"
        }`}
      >
        <UploadCloud className="mx-auto h-10 w-10 text-indigo-500 mb-3" />
        <p className="text-sm font-medium text-slate-800">
          Kéo và thả tệp PDF hoặc DOCX vào đây, hoặc bấm để chọn tệp
        </p>
        <p className="text-xs text-slate-500 mt-1">
          Tối đa 20 MB • Không hỗ trợ tệp PDF khóa mật khẩu hoặc PDF scan chỉ có hình ảnh
        </p>
        <label className="mt-4 inline-block">
          <input
            type="file"
            accept=".pdf,.docx"
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <span className="inline-flex items-center px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 cursor-pointer">
            {uploadMutation.isPending ? "Đang kiểm tra & tải lên..." : "Chọn tệp tài liệu"}
          </span>
        </label>
        {uploadError && (
          <p className="mt-3 text-sm font-medium text-rose-600">{uploadError}</p>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-7">
          <CardHeader>
            <h2 className="font-semibold text-slate-900">Tài liệu đã tải lên</h2>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100 p-0">
            {isLoading ? (
              <p className="p-5 text-sm text-slate-500">Đang tải danh sách tài liệu...</p>
            ) : documents.length === 0 ? (
              <p className="p-5 text-sm text-slate-500">Chưa có tài liệu nào được tải lên.</p>
            ) : (
              documents.map((doc) => (
                <div key={doc.id} className="p-4 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText className="h-5 w-5 text-slate-400 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900 truncate">{doc.filename}</p>
                      <p className="text-xs text-slate-500">
                        {doc.page_count} trang • Mã băm: {doc.file_hash.slice(0, 10)}…
                      </p>
                      {doc.error_message && (
                        <p className="text-xs text-rose-600 truncate">{doc.error_message}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Badge tone={statusTone[doc.status]}>{statusLabel[doc.status]}</Badge>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSelectedDocId(doc.id)}
                      disabled={doc.status !== "READY"}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Xem chi tiết
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      title="Xóa tài liệu"
                      onClick={() => deleteMutation.mutate(doc.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <h2 className="font-semibold text-slate-900">Xem chi tiết Chunk</h2>
          </CardHeader>
          <CardContent className="max-h-[460px] overflow-y-auto space-y-3">
            {!selectedDocId ? (
              <p className="text-sm text-slate-500">
                Chọn một tài liệu ở trạng thái Sẵn sàng để xem các đoạn văn bản (Chunk) đã tách.
              </p>
            ) : chunks.length === 0 ? (
              <p className="text-sm text-slate-500">Không tìm thấy đoạn văn bản nào.</p>
            ) : (
              chunks.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-200 p-3 bg-slate-50">
                  <div className="flex items-center justify-between text-xs text-slate-500 mb-1">
                    <span>Đoạn #{c.chunk_index + 1}</span>
                    <span>Trang {c.page_num}</span>
                  </div>
                  <p className="text-xs text-slate-700 leading-relaxed">{c.content}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
