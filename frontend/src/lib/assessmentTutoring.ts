import type { NodeEvaluationResult, QuizResult } from "@/api/assessment";

export interface AssessmentTutoringQuizQuestion {
  question?: string;
  answer?: string;
  correct_answer?: string;
  correctAnswer?: string;
  options?: string[];
}

export interface AssessmentWrongQuestion {
  index: number;
  question: string;
  studentAnswer: string;
  correctAnswer: string;
  options: string[];
}

export interface AssessmentAnswerReviewItem extends AssessmentWrongQuestion {
  isCorrect: boolean;
}

export interface AssessmentTutoringEvent {
  id: string;
  courseId: number;
  nodeId: number;
  nodeName: string;
  score: number;
  weakPoints: string[];
  recommendation: string;
  wrongQuestions: AssessmentWrongQuestion[];
}

export interface BuildAssessmentTutoringEventInput {
  id: string;
  courseId: number;
  nodeId: number;
  nodeName: string;
  quizQuestions: AssessmentTutoringQuizQuestion[];
  quizResults: QuizResult[];
  evaluation: NodeEvaluationResult;
}

function normalizeAnswer(value: string | undefined | null, fallback = "未作答") {
  const text = (value || "").trim();
  return text || fallback;
}

export function getAssessmentQuestionAnswer(question: AssessmentTutoringQuizQuestion | null | undefined) {
  return (question?.answer || question?.correct_answer || question?.correctAnswer || "").trim();
}

export function isAssessmentAnswerCorrect(studentAnswer: string | undefined | null, correctAnswer: string | undefined | null) {
  const student = (studentAnswer || "").trim();
  const correct = (correctAnswer || "").trim();
  if (!student || !correct) return false;
  return student === correct || student.startsWith(correct) || student.toLowerCase() === correct.toLowerCase();
}

export function buildAssessmentAnswerReviewItems(
  quizQuestions: AssessmentTutoringQuizQuestion[],
  quizResults: QuizResult[],
): AssessmentAnswerReviewItem[] {
  return quizResults.map((result, resultIndex) => {
    const question = quizQuestions[resultIndex];
    return {
      index: resultIndex + 1,
      question: result.question || question?.question || `第 ${resultIndex + 1} 题`,
      studentAnswer: normalizeAnswer(result.student_answer),
      correctAnswer: normalizeAnswer(result.correct_answer || getAssessmentQuestionAnswer(question), "未提供标准答案"),
      isCorrect: Boolean(result.is_correct),
      options: question?.options || [],
    };
  });
}
function toTutoringQuestion(
  result: QuizResult,
  question: AssessmentTutoringQuizQuestion | undefined,
  resultIndex: number,
): AssessmentWrongQuestion {
  return {
    index: resultIndex + 1,
    question: result.question || question?.question || `第 ${resultIndex + 1} 题`,
    studentAnswer: normalizeAnswer(result.student_answer),
    correctAnswer: normalizeAnswer(result.correct_answer || getAssessmentQuestionAnswer(question), "未提供标准答案"),
    options: question?.options || [],
  };
}


export type AssessmentSubmissionTarget =
  | { type: "node"; id: number }
  | { type: "branch"; id: number }
  | { type: "missing-branch"; id: null };

export interface ResolveAssessmentSubmissionTargetInput {
  isBranch: boolean;
  nodeId: number;
  nodeBranchId?: number | null;
  evaluationBranchId?: number | null;
}

export type AssessmentSubmitBlockedReason = "review" | "submitting" | "missing-questions";

export interface ResolveAssessmentSubmitReadinessInput {
  isReviewMode: boolean;
  isEvaluating: boolean;
  questionCount: number;
}

export type AssessmentSubmitReadiness =
  | { canSubmit: true; reason: null }
  | { canSubmit: false; reason: AssessmentSubmitBlockedReason };

export function resolveAssessmentSubmitReadiness(input: ResolveAssessmentSubmitReadinessInput): AssessmentSubmitReadiness {
  if (input.isReviewMode) return { canSubmit: false, reason: "review" };
  if (input.isEvaluating) return { canSubmit: false, reason: "submitting" };
  if (input.questionCount < 1) return { canSubmit: false, reason: "missing-questions" };
  return { canSubmit: true, reason: null };
}
export function resolveAssessmentSubmissionTarget(input: ResolveAssessmentSubmissionTargetInput): AssessmentSubmissionTarget {
  if (!input.isBranch) return { type: "node", id: input.nodeId };
  const branchId = input.nodeBranchId || input.evaluationBranchId || null;
  return branchId ? { type: "branch", id: branchId } : { type: "missing-branch", id: null };
}
export function buildAssessmentTutoringEvent(input: BuildAssessmentTutoringEventInput): AssessmentTutoringEvent | null {
  if (input.evaluation.passed) return null;

  const reviewQuestions = input.quizResults.map((result, resultIndex) =>
    toTutoringQuestion(result, input.quizQuestions[resultIndex], resultIndex),
  );
  const wrongQuestions = reviewQuestions.filter((_, resultIndex) => !input.quizResults[resultIndex].is_correct);
  const questionsForTutoring = wrongQuestions.length ? wrongQuestions : reviewQuestions;

  if (!questionsForTutoring.length) return null;

  return {
    id: input.id,
    courseId: input.courseId,
    nodeId: input.nodeId,
    nodeName: input.nodeName,
    score: input.evaluation.score,
    weakPoints: input.evaluation.weak_points || [],
    recommendation: input.evaluation.recommendation || "",
    wrongQuestions: questionsForTutoring,
  };
}

export function buildAssessmentTutoringPrompt(event: AssessmentTutoringEvent) {
  const weakPoints = event.weakPoints.length ? event.weakPoints.join("、") : "暂无明确薄弱环节";
  const wrongQuestionLines = event.wrongQuestions.map((item) => {
    const optionLine = item.options.length ? `\n选项：${item.options.join("；")}` : "";
    return [
      `${item.index}. ${item.question}`,
      `学生答案：${item.studentAnswer}`,
      `正确答案：${item.correctAnswer}${optionLine}`,
    ].join("\n");
  });

  return [
    "学生刚完成知识点学习评估，下面是答错或需要复盘的问题。请及时进行针对性辅导：",
    `知识点：${event.nodeName}`,
    `本次得分：${event.score} 分`,
    `薄弱环节：${weakPoints}`,
    event.recommendation ? `评估建议：${event.recommendation}` : "",
    "题目明细：",
    wrongQuestionLines.join("\n\n"),
    "请先指出学生可能的误解，再分步骤讲解正确思路，最后给出 2 道同类巩固练习。",
  ].filter(Boolean).join("\n\n");
}
