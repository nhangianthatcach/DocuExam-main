import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { examsApi } from "@/features/exams/api/examsApi";
import { useVerificationStore } from "@/features/exams/stores/verificationStore";
import { roomApi } from "@/features/exam-room/api/roomApi";
import type { DifficultyLevel, Exam } from "@/core/types/domain";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Card, CardContent, CardHeader } from "@/shared/components/ui/Card";

const difficultyLabel: Record<DifficultyLevel, string> = {
  EASY: "Dễ",
  MEDIUM: "Trung bình",
  HARD: "Khó",
};

function highlightText(text: string, quote: string) {
  if (!quote.trim()) return text;
  const idx = text.toLowerCase().indexOf(quote.toLowerCase().slice(0, 40));
  if (idx === -1) return text;
  const end = Math.min(text.length, idx + quote.length);
  return (
    <>
      {text.slice(0, idx)}
      <mark className="bg-amber-200 text-slate-900 px-0.5 rounded">{text.slice(idx, end)}</mark>
      {text.slice(end)}
    </>
  );
}

export function ExamsPage() {
  const queryClient = useQueryClient();
  const [selectedExam, setSelectedExam] = useState<Exam | null>(null);
  const [showMatrixModal, setShowMatrixModal] = useState(false);
  const [title, setTitle] = useState("Đề kiểm tra giữa kỳ");
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [mcqCount, setMcqCount] = useState(3);
  const [essayCount, setEssayCount] = useState(2);
  const [topics, setTopics] = useState("");
  const [includeAnswersExport, setIncludeAnswersExport] = useState(true);
  const [roomCodeBanner, setRoomCodeBanner] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const { activeQuestionId, activeChunkId, highlightedQuote, selectCitation } =
    useVerificationStore();

  const { data: exams = [] } = useQuery({ queryKey: ["exams"], queryFn: examsApi.list });
  const { data: documents = [] } = useQuery({ queryKey: ["documents"], queryFn: documentsApi.list });
  const readyDocs = documents.filter((d) => d.status === "READY");

  const activeExam = selectedExam ?? exams[0] ?? null;
  const primaryDocId = activeExam?.document_ids[0];

  const { data: chunks = [] } = useQuery({
    queryKey: ["document-chunks", primaryDocId],
    queryFn: () => documentsApi.getChunks(primaryDocId!),
    enabled: Boolean(primaryDocId),
  });

  const generateMutation = useMutation({
    mutationFn: examsApi.generate,
    onSuccess: (created) => {
      setActionError(null);
      setSelectedExam(created);
      setShowMatrixModal(false);
      void queryClient.invalidateQueries({ queryKey: ["exams"] });
    },
    onError: () => {
      setActionError("Sinh đề thi thất bại. Vui lòng kiểm tra tài liệu nguồn và cấu hình Gemini API.");
    },
  });

  const regenMutation = useMutation({
    mutationFn: ({ examId, questionId }: { examId: string; questionId: string }) =>
      examsApi.regenerateQuestion(examId, questionId, "Generate a clearer alternative."),
    onSuccess: (updatedQuestion) => {
      setActionError(null);
      setSelectedExam((prev) =>
        prev
          ? {
              ...prev,
              questions: prev.questions.map((item) =>
                item.id === updatedQuestion.id ? updatedQuestion : item
              ),
            }
          : prev
      );
      void queryClient.invalidateQueries({ queryKey: ["exams"] });
    },
    onError: () => {
      setActionError("Không thể tái tạo câu hỏi. Vui lòng thử lại.");
    },
  });

  const createRoomMutation = useMutation({
    mutationFn: (exam: Exam) => {
      const now = new Date();
      const ends = new Date(now.getTime() + 4 * 60 * 60 * 1000);
      return roomApi.create({
        exam_id: exam.id,
        title: `Phòng thi: ${exam.title}`,
        duration_mins: 45,
        expires_at: ends.toISOString(),
        shuffle_questions: false,
        show_answers_after: true,
      });
    },
    onSuccess: (room) => {
      setActionError(null);
      setRoomCodeBanner(`Đã mở phòng thi thành công! Mã phòng chia sẻ cho sinh viên: ${room.room_code}`);
    },
    onError: () => {
      setActionError("Không thể mở phòng thi.");
    },
  });

  const handleGenerate = (e: FormEvent) => {
    e.preventDefault();
    if (selectedDocIds.length === 0) return;
    generateMutation.mutate({
      title,
      description: "Đề thi sinh tự động bằng Hybrid RAG",
      document_ids: selectedDocIds,
      matrix: {
        total_questions: mcqCount + essayCount,
        mcq_count: mcqCount,
        essay_count: essayCount,
        topics: topics
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      },
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Đề thi & Đối chiếu trích dẫn</h1>
          <p className="text-sm text-slate-500">
            Kiểm chứng song song liên kết từng câu hỏi AI sinh ra với đoạn tài liệu nguồn.
          </p>
        </div>
        <Button onClick={() => setShowMatrixModal(true)}>
          <Plus className="h-4 w-4" />
          Sinh đề thi AI
        </Button>
      </div>

      {roomCodeBanner && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm font-medium text-emerald-800">
          {roomCodeBanner}
        </div>
      )}

      {actionError && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 text-sm font-medium text-rose-700">
          {actionError}
        </div>
      )}

      {exams.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {exams.map((ex) => (
            <Button
              key={ex.id}
              size="sm"
              variant={activeExam?.id === ex.id ? "primary" : "outline"}
              onClick={() => setSelectedExam(ex)}
            >
              {ex.title}
            </Button>
          ))}
        </div>
      )}

      {activeExam && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-slate-200">
          <div>
            <h2 className="font-semibold text-slate-900">{activeExam.title}</h2>
            <p className="text-xs text-slate-500">{activeExam.questions.length} câu hỏi</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs text-slate-600 mr-1 cursor-pointer">
              <input
                type="checkbox"
                checked={includeAnswersExport}
                onChange={(e) => setIncludeAnswersExport(e.target.checked)}
              />
              Kèm đáp án & rubric
            </label>
            <Button
              variant="outline"
              size="sm"
              onClick={() => examsApi.exportFile(activeExam.id, "pdf", includeAnswersExport)}
            >
              <Download className="h-4 w-4" />
              Xuất PDF
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => examsApi.exportFile(activeExam.id, "docx", includeAnswersExport)}
            >
              <Download className="h-4 w-4" />
              Xuất DOCX
            </Button>
            <Button
              size="sm"
              onClick={() => createRoomMutation.mutate(activeExam)}
              disabled={createRoomMutation.isPending}
            >
              Mở phòng thi
            </Button>
          </div>
        </div>
      )}

      {activeExam ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 space-y-4">
            {activeExam.questions.map((q, idx) => {
              const isSelected = activeQuestionId === q.id;
              return (
                <Card
                  key={q.id}
                  onClick={() =>
                    selectCitation(q.id, q.chunk_id ?? null, q.citation_text ?? "")
                  }
                  className={`cursor-pointer transition-all ${
                    isSelected ? "ring-2 ring-indigo-500" : "hover:border-slate-300"
                  }`}
                >
                  <CardContent className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Badge tone="info">Câu {idx + 1}</Badge>
                        <Badge>{q.type === "MCQ" ? "Trắc nghiệm (MCQ)" : "Tự luận ngắn"}</Badge>
                        <Badge>{difficultyLabel[q.difficulty]}</Badge>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={q.is_verified ? "success" : "warning"}>
                          {q.is_verified ? (
                            <CheckCircle2 className="h-3 w-3 mr-1" />
                          ) : (
                            <ShieldAlert className="h-3 w-3 mr-1" />
                          )}
                          Khớp {q.match_score}%{q.page_num ? ` • Trang ${q.page_num}` : ""}
                        </Badge>
                        <Button
                          variant="ghost"
                          size="sm"
                          title="Tái tạo câu hỏi"
                          onClick={(e) => {
                            e.stopPropagation();
                            regenMutation.mutate({ examId: activeExam.id, questionId: q.id });
                          }}
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>

                    <p className="text-sm font-medium text-slate-900">{q.prompt}</p>

                    {q.options.length > 0 && (
                      <ul className="space-y-1 text-xs text-slate-700 pl-4 list-disc">
                        {q.options.map((opt, i) => (
                          <li key={i}>{opt}</li>
                        ))}
                      </ul>
                    )}

                    <div className="text-xs text-emerald-700 bg-emerald-50 rounded-md px-2.5 py-1.5 space-y-1">
                      <div>
                        <strong>Đáp án:</strong> {q.correct_answer}
                      </div>
                      {q.rubric && (
                        <div>
                          <strong>Tiêu chí chấm (Rubric):</strong> {q.rubric}
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          <Card className="lg:col-span-5 h-fit sticky top-6">
            <CardHeader>
              <h3 className="font-semibold text-slate-900">Đoạn nguồn được trích dẫn</h3>
              <p className="text-xs text-slate-500">
                Nhấp vào bất kỳ câu hỏi nào bên trái để nhảy tới đoạn trích dẫn gốc được đánh dấu.
              </p>
            </CardHeader>
            <CardContent className="max-h-[600px] overflow-y-auto space-y-3">
              {chunks.length === 0 ? (
                <p className="text-sm text-slate-500">Chưa có dữ liệu đoạn nguồn.</p>
              ) : (
                chunks.map((chunk) => {
                  const isMatch = activeChunkId === chunk.id;
                  return (
                    <div
                      key={chunk.id}
                      className={`rounded-lg border p-3 text-xs leading-relaxed transition-colors ${
                        isMatch
                          ? "border-indigo-500 bg-indigo-50/70"
                          : "border-slate-200 bg-slate-50"
                      }`}
                    >
                      <div className="font-medium text-slate-500 mb-1">
                        Đoạn #{chunk.chunk_index + 1} • Trang {chunk.page_num}
                      </div>
                      <p className="text-slate-800">
                        {isMatch ? highlightText(chunk.content, highlightedQuote) : chunk.content}
                      </p>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>
        </div>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-sm text-slate-500">
            Chưa có đề thi nào được tạo. Nhấn &quot;Sinh đề thi AI&quot; để cấu hình ma trận đề.
          </CardContent>
        </Card>
      )}

      {showMatrixModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <Card className="w-full max-w-lg">
            <CardHeader className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">Cấu hình ma trận sinh đề</h2>
              <Button variant="ghost" size="sm" onClick={() => setShowMatrixModal(false)}>
                Đóng
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleGenerate} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Tiêu đề đề thi
                  </label>
                  <input
                    required
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Tài liệu nguồn (Đã sẵn sàng)
                  </label>
                  <div className="max-h-32 overflow-y-auto space-y-1 border border-slate-200 rounded-lg p-2">
                    {readyDocs.length === 0 ? (
                      <p className="text-xs text-slate-500 p-1">Chưa có tài liệu nào sẵn sàng.</p>
                    ) : (
                      readyDocs.map((doc) => (
                        <label key={doc.id} className="flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={selectedDocIds.includes(doc.id)}
                            onChange={(e) =>
                              setSelectedDocIds((prev) =>
                                e.target.checked
                                  ? [...prev, doc.id]
                                  : prev.filter((id) => id !== doc.id)
                              )
                            }
                          />
                          <span className="truncate">{doc.filename}</span>
                        </label>
                      ))
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">
                      Số câu trắc nghiệm (MCQ)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={30}
                      value={mcqCount}
                      onChange={(e) => setMcqCount(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">
                      Số câu tự luận ngắn
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={20}
                      value={essayCount}
                      onChange={(e) => setEssayCount(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Chủ đề trọng tâm (phân cách bằng dấu phẩy)
                  </label>
                  <input
                    value={topics}
                    onChange={(e) => setTopics(e.target.value)}
                    placeholder="Ví dụ: Retrieval, Embeddings, RRF"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <Button
                  type="submit"
                  className="w-full"
                  disabled={generateMutation.isPending || selectedDocIds.length === 0}
                >
                  {generateMutation.isPending ? "Đang sinh đề bằng Gemini..." : "Bắt đầu sinh đề"}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
