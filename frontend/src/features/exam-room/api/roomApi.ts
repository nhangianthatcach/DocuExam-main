import { apiClient } from "@/core/api/client";
import type { Exam, ExamRoom, Submission } from "@/core/types/domain";

export interface CreateRoomPayload {
  exam_id: string;
  title: string;
  duration_mins: number;
  expires_at: string;
  shuffle_questions?: boolean;
  show_answers_after?: boolean;
}

export const roomApi = {
  list: async (): Promise<ExamRoom[]> => {
    const { data } = await apiClient.get<ExamRoom[]>("/rooms");
    return data;
  },
  create: async (payload: CreateRoomPayload): Promise<ExamRoom> => {
    const { data } = await apiClient.post<ExamRoom>("/rooms", payload);
    return data;
  },
  join: async (roomCode: string): Promise<Submission> => {
    const { data } = await apiClient.post<Submission>("/rooms/join", {
      room_code: roomCode,
    });
    return data;
  },
  getRoomExam: async (roomId: string): Promise<Exam> => {
    const { data } = await apiClient.get<Exam>(`/rooms/${roomId}/exam`);
    return data;
  },
  autosave: async (
    submissionId: string,
    questionId: string,
    studentResponse: string
  ): Promise<Submission> => {
    const { data } = await apiClient.put<Submission>(
      `/rooms/submissions/${submissionId}/autosave`,
      { question_id: questionId, student_response: studentResponse }
    );
    return data;
  },
  submit: async (
    submissionId: string,
    answers: Array<{ question_id: string; student_response: string }>
  ): Promise<Submission> => {
    const { data } = await apiClient.post<Submission>(
      `/rooms/submissions/${submissionId}/submit`,
      { answers }
    );
    return data;
  },
};
