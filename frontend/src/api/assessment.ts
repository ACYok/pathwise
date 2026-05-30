import client from "./client";

export interface QuizResult {
  question: string;
  student_answer: string;
  correct_answer: string;
  is_correct: boolean;
}

export interface NodeEvaluationResult {
  node_id: number;
  passed: boolean;
  score: number;
  dimension_scores: Record<string, number>;
  understanding_summary: string;
  weak_points: string[];
  recommendation: string;
  reinforcement_content: string | null;
  branch_id: number | null;
  path?: Record<string, unknown>;
}

export interface CourseAssessmentResult {
  id: number;
  overall_score: number;
  dimension_scores: Record<string, number>;
  strength_areas: string[];
  weakness_areas: string[];
  recommendation: string;
  assessed_at: string | null;
}

export function evaluateNodeWithQuiz(nodeId: number, quizResults: QuizResult[]) {
  return client.post<{ code: number; message: string; data: NodeEvaluationResult }>(
    "/api/assessment/node",
    { node_id: nodeId, quiz_results: quizResults }
  );
}

export function evaluateBranchWithQuiz(branchId: number, quizResults: QuizResult[]) {
  return client.post<{ code: number; message: string; data: NodeEvaluationResult }>(
    "/api/assessment/branch",
    { branch_id: branchId, quiz_results: quizResults }
  );
}

export function assessCourse(courseId: number = 1) {
  return client.post<{ code: number; message: string; data: CourseAssessmentResult }>(
    "/api/assessment/course",
    null,
    { params: { course_id: courseId } }
  );
}

export function getCourseAssessment(courseId: number = 1) {
  return client.get<{ code: number; message: string; data: CourseAssessmentResult | null }>(
    "/api/assessment/course",
    { params: { course_id: courseId } }
  );
}
