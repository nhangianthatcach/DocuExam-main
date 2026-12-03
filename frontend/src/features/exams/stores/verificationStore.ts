import { create } from "zustand";

interface VerificationState {
  activeQuestionId: string | null;
  activeChunkId: string | null;
  highlightedQuote: string;
  selectCitation: (questionId: string, chunkId: string | null, quote: string) => void;
  clearSelection: () => void;
}

export const useVerificationStore = create<VerificationState>((set) => ({
  activeQuestionId: null,
  activeChunkId: null,
  highlightedQuote: "",
  selectCitation: (questionId, chunkId, quote) =>
    set({ activeQuestionId: questionId, activeChunkId: chunkId, highlightedQuote: quote }),
  clearSelection: () =>
    set({ activeQuestionId: null, activeChunkId: null, highlightedQuote: "" }),
}));
