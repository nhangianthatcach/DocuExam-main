export type Role = "ADMIN" | "CREATOR" | "STUDENT";

export type DocumentStatus = "PROCESSING" | "READY" | "FAILED";

export type QuestionType = "MCQ" | "SHORT_ESSAY";

export type DifficultyLevel = "EASY" | "MEDIUM" | "HARD";

export type SubmissionStatus = "IN_PROGRESS" | "SUBMITTED";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface DocumentItem {
  id: string;
  owner_id: string;
  filename: string;
  file_hash: string;
  status: DocumentStatus;
  page_count: number;
  pages_content: Array<{ page_num: number; text: string }>;
  error_message: string | null;
  created_at: string;
}

export interface DocumentChunk {
  id: string;
  doc_id: string;
  page_num: number;
  chunk_index: number;
  content: string;
}

export interface Question {
  id: string;
  exam_id: string;
  type: QuestionType;
  difficulty: DifficultyLevel;
  prompt: string;
  options: string[];
  correct_answer: string;
  rubric: string;
  max_score: number;
  citation_text: string;
  page_num: number | null;
  match_score: number;
  chunk_id: string | null;
  is_verified: boolean;
  order_index: number;
}

export interface Exam {
  id: string;
  creator_id: string;
  title: string;
  description: string;
  document_ids: string[];
  questions: Question[];
  created_at: string;
}

export interface ExamRoom {
  id: string;
  exam_id: string;
  room_code: string;
  title: string;
  duration_mins: number;
  shuffle_questions: boolean;
  show_answers_after: boolean;
  is_open: boolean;
  expires_at: string;
}

export interface AnswerItem {
  id: string;
  submission_id: string;
  question_id: string;
  student_response: string;
  score: number;
  max_score: number;
  ai_feedback: string;
  is_manually_adjusted: boolean;
}

export interface Submission {
  id: string;
  room_id: string;
  student_id: string;
  answers: AnswerItem[];
  total_score: number;
  max_total_score: number;
  status: SubmissionStatus;
  started_at: string;
  submitted_at: string | null;
}

export interface RoomStatistics {
  room_id: string;
  total_submissions: number;
  average_score: number;
  max_score_achieved: number;
  min_score_achieved: number;
  score_distribution: Array<{ range: string; count: number }>;
  question_accuracy: Array<{
    question_id: string;
    accuracy_pct: number;
    attempts: number;
  }>;
}

export interface BenchmarkHit {
  chunk_id: string;
  page_num: number;
  content_preview: string;
  vector_rank: number | null;
  fts_rank: number | null;
  rrf_score: number;
}

export interface BenchmarkResult {
  query: string;
  latency_ms: number;
  hits: BenchmarkHit[];
}

export interface AdminTelemetry {
  total_users: number;
  total_documents: number;
  ready_documents: number;
  processing_documents: number;
  failed_documents: number;
  total_telemetry_logs: number;
  status: string;
}
