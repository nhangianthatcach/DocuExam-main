import { apiClient } from "@/core/api/client";
import type { DocumentChunk, DocumentItem } from "@/core/types/domain";

export const documentsApi = {
  list: async (): Promise<DocumentItem[]> => {
    const { data } = await apiClient.get<DocumentItem[]>("/documents");
    return data;
  },
  upload: async (file: File): Promise<DocumentItem> => {
    const formData = new FormData();
    formData.append("file", file);
    const { data } = await apiClient.post<DocumentItem>("/documents/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },
  getChunks: async (documentId: string): Promise<DocumentChunk[]> => {
    const { data } = await apiClient.get<DocumentChunk[]>(`/documents/${documentId}/chunks`);
    return data;
  },
  remove: async (documentId: string): Promise<void> => {
    await apiClient.delete(`/documents/${documentId}`);
  },
};
