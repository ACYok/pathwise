import { describe, expect, it } from "vitest";
import {
  buildAssessmentAnswerReviewItems,
  buildAssessmentTutoringEvent,
  buildAssessmentTutoringPrompt,
  isAssessmentAnswerCorrect,
  resolveAssessmentSubmissionTarget,
  resolveAssessmentSubmitReadiness,
  type AssessmentTutoringQuizQuestion,
} from "./assessmentTutoring";
import type { NodeEvaluationResult, QuizResult } from "@/api/assessment";

const questions: AssessmentTutoringQuizQuestion[] = [
  {
    question: "McDiarmid不等式常用于什么方向的概率界？",
    options: ["A. 期望泛化误差", "B. 拉德马赫复杂度", "C. 经验风险最小化"],
    answer: "A. 期望泛化误差",
  },
  {
    question: "McDiarmid不等式的应用前提是函数满足什么条件？",
    answer: "有界差异",
  },
];

const results: QuizResult[] = [
  {
    question: questions[0].question!,
    student_answer: "B. 拉德马赫复杂度",
    correct_answer: "A. 期望泛化误差",
    is_correct: false,
  },
  {
    question: questions[1].question!,
    student_answer: "有界差异",
    correct_answer: "有界差异",
    is_correct: true,
  },
];

const failedEvaluation: NodeEvaluationResult = {
  node_id: 91,
  passed: false,
  score: 58,
  dimension_scores: { concept_understanding: 55 },
  understanding_summary: "对概率界适用场景理解不稳。",
  weak_points: ["概率界适用场景"],
  recommendation: "先区分 McDiarmid 与 Rademacher 复杂度的作用，再做两道辨析题。",
  reinforcement_content: null,
  branch_id: 12,
};

describe("assessmentTutoring", () => {
  it("builds a tutoring event from wrong assessment answers", () => {
    const event = buildAssessmentTutoringEvent({
      id: "assessment-91-1",
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      quizQuestions: questions,
      quizResults: results,
      evaluation: failedEvaluation,
    });

    expect(event).toMatchObject({
      id: "assessment-91-1",
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      score: 58,
      weakPoints: ["概率界适用场景"],
      recommendation: "先区分 McDiarmid 与 Rademacher 复杂度的作用，再做两道辨析题。",
    });
    expect(event?.wrongQuestions).toEqual([
      {
        index: 1,
        question: "McDiarmid不等式常用于什么方向的概率界？",
        studentAnswer: "B. 拉德马赫复杂度",
        correctAnswer: "A. 期望泛化误差",
        options: ["A. 期望泛化误差", "B. 拉德马赫复杂度", "C. 经验风险最小化"],
      },
    ]);
  });

  it("builds a tutor prompt that includes the wrong answer context", () => {
    const event = buildAssessmentTutoringEvent({
      id: "assessment-91-1",
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      quizQuestions: questions,
      quizResults: results,
      evaluation: failedEvaluation,
    });

    expect(event).not.toBeNull();
    const prompt = buildAssessmentTutoringPrompt(event!);

    expect(prompt).toContain("McDiarmid不等式");
    expect(prompt).toContain("McDiarmid不等式常用于什么方向的概率界？");
    expect(prompt).toContain("学生答案：B. 拉德马赫复杂度");
    expect(prompt).toContain("正确答案：A. 期望泛化误差");
    expect(prompt).toContain("薄弱环节：概率界适用场景");
    expect(prompt).toContain("先区分 McDiarmid 与 Rademacher 复杂度的作用");
  });


  it("builds answer review items for the assessment result page", () => {
    expect(buildAssessmentAnswerReviewItems(questions, results)).toEqual([
      {
        index: 1,
        question: questions[0].question,
        studentAnswer: results[0].student_answer,
        correctAnswer: results[0].correct_answer,
        isCorrect: false,
        options: questions[0].options,
      },
      {
        index: 2,
        question: questions[1].question,
        studentAnswer: results[1].student_answer,
        correctAnswer: results[1].correct_answer,
        isCorrect: true,
        options: [],
      },
    ]);
  });
  it("does not trigger tutoring when the assessment passed", () => {
    const event = buildAssessmentTutoringEvent({
      id: "assessment-91-2",
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      quizQuestions: questions,
      quizResults: results,
      evaluation: { ...failedEvaluation, passed: true, score: 86 },
    });

    expect(event).toBeNull();
  });

  it("falls back to review questions when failed evaluation has no local wrong answers", () => {
    const event = buildAssessmentTutoringEvent({
      id: "assessment-91-3",
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      quizQuestions: questions,
      quizResults: results.map((result) => ({ ...result, is_correct: true })),
      evaluation: failedEvaluation,
    });

    expect(event?.wrongQuestions).toHaveLength(2);
    expect(event?.wrongQuestions[0]).toMatchObject({
      question: "McDiarmid不等式常用于什么方向的概率界？",
      studentAnswer: "B. 拉德马赫复杂度",
      correctAnswer: "A. 期望泛化误差",
    });
  });

  it("does not treat a blank correct answer as correct", () => {
    expect(isAssessmentAnswerCorrect("任意答案", "")).toBe(false);
    expect(isAssessmentAnswerCorrect("", "")).toBe(false);
    expect(isAssessmentAnswerCorrect("A. 期望泛化误差", "A")).toBe(true);
  });

  it("uses the latest branch id when submitting a reinforcement assessment", () => {
    expect(resolveAssessmentSubmissionTarget({
      isBranch: true,
      nodeId: 91,
      nodeBranchId: null,
      evaluationBranchId: 12,
    })).toEqual({ type: "branch", id: 12 });

    expect(resolveAssessmentSubmissionTarget({
      isBranch: true,
      nodeId: 91,
      nodeBranchId: 15,
      evaluationBranchId: 12,
    })).toEqual({ type: "branch", id: 15 });
  });

  it("does not fall back to node assessment while in reinforcement mode", () => {
    expect(resolveAssessmentSubmissionTarget({
      isBranch: true,
      nodeId: 91,
      nodeBranchId: null,
      evaluationBranchId: null,
    })).toEqual({ type: "missing-branch", id: null });

    expect(resolveAssessmentSubmissionTarget({
      isBranch: false,
      nodeId: 91,
      nodeBranchId: null,
      evaluationBranchId: 12,
    })).toEqual({ type: "node", id: 91 });
  });
  it("blocks duplicate assessment submissions while a request is in flight", () => {
    expect(resolveAssessmentSubmitReadiness({
      isReviewMode: false,
      isEvaluating: true,
      questionCount: 5,
    })).toEqual({ canSubmit: false, reason: "submitting" });

    expect(resolveAssessmentSubmitReadiness({
      isReviewMode: false,
      isEvaluating: false,
      questionCount: 5,
    })).toEqual({ canSubmit: true, reason: null });
  });
});
