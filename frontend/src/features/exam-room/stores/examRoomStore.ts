import { create } from "zustand";

interface ExamRoomState {
  answers: Record<string, string>;
  activeIndex: number;
  remainingSeconds: number;
  lastSavedAt: string | null;
  setAnswer: (questionId: string, value: string) => void;
  setActiveIndex: (index: number) => void;
  setRemainingSeconds: (seconds: number) => void;
  tickSecond: () => void;
  markSaved: () => void;
  reset: (initialAnswers?: Record<string, string>, durationSeconds?: number) => void;
}

export const useExamRoomStore = create<ExamRoomState>((set) => ({
  answers: {},
  activeIndex: 0,
  remainingSeconds: 45 * 60,
  lastSavedAt: null,
  setAnswer: (questionId, value) =>
    set((state) => ({
      answers: { ...state.answers, [questionId]: value },
    })),
  setActiveIndex: (index) => set({ activeIndex: index }),
  setRemainingSeconds: (seconds) => set({ remainingSeconds: seconds }),
  tickSecond: () =>
    set((state) => ({
      remainingSeconds: Math.max(0, state.remainingSeconds - 1),
    })),
  markSaved: () => set({ lastSavedAt: new Date().toLocaleTimeString() }),
  reset: (initialAnswers = {}, durationSeconds = 45 * 60) =>
    set({
      answers: initialAnswers,
      activeIndex: 0,
      remainingSeconds: durationSeconds,
      lastSavedAt: null,
    }),
}));
