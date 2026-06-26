import client from "./client";
import type { LearningPath } from "./path";

export interface QuizResult {
  question: string;
  student_answer: string;
  correct_answer: string;
  is_correct: boolean;
}

export interface CodePracticeResult {
  code: string;
  output: string;
  passed: boolean;
}

export interface RunCodeResponse {
  stdout: string;
  stderr: string;
  exit_code: number;
  timed_out: boolean;
  blocked: boolean;
  blocked_reason: string;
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
  path?: LearningPath | null;
  path_adjusted?: boolean;
  path_adjustment?: {
    adjusted: boolean;
    path_version: number;
    adjustments: Array<{
      action: string;
      target_node_id: string;
      before_node_id: string | null;
      depth: string;
      reason: string;
    }>;
    summary: string;
    next_node_suggestion: string;
  } | null;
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

export function evaluateNodeWithQuiz(nodeId: number, quizResults: QuizResult[], codePractice?: CodePracticeResult | null) {
  return client.post<{ code: number; message: string; data: NodeEvaluationResult }>(
    "/api/assessment/node",
    { node_id: nodeId, quiz_results: quizResults, code_practice: codePractice || null }
  );
}

export function evaluateBranchWithQuiz(branchId: number, quizResults: QuizResult[], codePractice?: CodePracticeResult | null) {
  return client.post<{ code: number; message: string; data: NodeEvaluationResult }>(
    "/api/assessment/branch",
    { branch_id: branchId, quiz_results: quizResults, code_practice: codePractice || null }
  );
}

export function runCode(code: string) {
  return client.post<{ code: number; message: string; data: RunCodeResponse }>(
    "/api/code/run",
    { code }
  );
}

export function assessCourse(courseId: number) {
  return client.post<{ code: number; message: string; data: CourseAssessmentResult }>(
    "/api/assessment/course",
    null,
    { params: { course_id: courseId } }
  );
}

export function getCourseAssessment(courseId: number) {
  return client.get<{ code: number; message: string; data: CourseAssessmentResult | null }>(
    "/api/assessment/course",
    { params: { course_id: courseId } }
  );
}
