import { beforeEach, describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { App } from "@/App";
import { useAuthStore } from "@/core/store/authStore";
import { useVerificationStore } from "@/features/exams/stores/verificationStore";
import { useExamRoomStore } from "@/features/exam-room/stores/examRoomStore";
import { formatFileSize, formatSeconds } from "@/shared/lib/utils";

describe("DocuExam Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
    useAuthStore.getState().logout();
    useVerificationStore.getState().clearSelection();
    useExamRoomStore.getState().reset();
  });

  it("hiển thị trang đăng nhập mặc định khi chưa xác thực", () => {
    window.history.pushState({}, "", "/login");
    render(<App />);
    expect(screen.getByText(/Đăng nhập DocuExam AI/i)).toBeInTheDocument();
  });

  it("chặn vai trò STUDENT truy cập route của Giảng viên/Admin và chuyển về Phòng thi", () => {
    useAuthStore.getState().setAuth("jwt-token", {
      id: "u1",
      email: "student@ptit.edu.vn",
      full_name: "Sinh viên Một",
      role: "STUDENT",
      is_active: true,
      created_at: "2026-12-01T00:00:00Z",
    });
    window.history.pushState({}, "", "/documents");
    render(<App />);
    expect(screen.getByText(/Vào phòng thi trực tuyến/i)).toBeInTheDocument();
    expect(screen.queryByText(/Quản trị hệ thống/i)).not.toBeInTheDocument();
  });

  it("chỉ hiển thị trang Quản trị hệ thống cho vai trò ADMIN", () => {
    useAuthStore.getState().setAuth("jwt-token", {
      id: "u2",
      email: "admin@ptit.edu.vn",
      full_name: "Quản trị viên",
      role: "ADMIN",
      is_active: true,
      created_at: "2026-12-01T00:00:00Z",
    });
    window.history.pushState({}, "", "/admin");
    render(<App />);
    expect(screen.getByText(/Quản trị hệ thống & Telemetry/i)).toBeInTheDocument();
  });

  it("đồng bộ lựa chọn trích dẫn trong verificationStore", () => {
    useVerificationStore.getState().selectCitation("q1", "c1", "Hybrid RAG combines");
    const state = useVerificationStore.getState();
    expect(state.activeQuestionId).toBe("q1");
    expect(state.activeChunkId).toBe("c1");
    expect(state.highlightedQuote).toBe("Hybrid RAG combines");
  });

  it("lưu câu trả lời và đếm ngược đồng hồ trong examRoomStore", () => {
    useExamRoomStore.getState().reset({ q1: "A" }, 120);
    useExamRoomStore.getState().tickSecond();
    useExamRoomStore.getState().setAnswer("q2", "Bài tự luận ngắn");
    const state = useExamRoomStore.getState();
    expect(state.remainingSeconds).toBe(119);
    expect(state.answers.q1).toBe("A");
    expect(state.answers.q2).toBe("Bài tự luận ngắn");
  });

  it("định dạng dung lượng tệp và thời gian đếm ngược chính xác", () => {
    expect(formatFileSize(2048)).toBe("2.0 KB");
    expect(formatSeconds(125)).toBe("02:05");
  });
});
