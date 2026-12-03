import { apiClient } from "@/core/api/client";
import type { Exam, Question } from "@/core/types/domain";

export interface GenerateExamPayload {
  title: string;
  description: string;
  document_ids: string[];
  matrix: {
    total_questions: number;
    mcq_count: number;
    essay_count: number;
    topics: string[];
  };
}

export const examsApi = {
  list: async (): Promise<Exam[]> => {
    const { data } = await apiClient.get<Exam[]>("/exams");
    return data;
  },
  generate: async (payload: GenerateExamPayload): Promise<Exam> => {
    const { data } = await apiClient.post<Exam>("/exams/generate", payload);
    return data;
  },
  regenerateQuestion: async (
    examId: string,
    questionId: string,
    instruction: string
  ): Promise<Question> => {
    const { data } = await apiClient.post<Question>(
      `/exams/${examId}/questions/${questionId}/regenerate`,
      { instruction }
    );
    return data;
  },
  exportFile: async (examId: string, format: "pdf" | "docx", includeAnswers: boolean) => {
    const { data } = await apiClient.get<Blob>(`/exams/${examId}/export`, {
      params: { format, include_answers: includeAnswers },
      responseType: "blob",
    });
    const url = window.URL.createObjectURL(data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `exam-${examId}.${format}`;
    a.click();
    window.URL.revokeObjectURL(url);
  },
};
