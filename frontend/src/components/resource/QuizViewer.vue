<script setup lang="ts">
import { ref, computed } from "vue";
import { CheckOutlined, CloseOutlined } from "@ant-design/icons-vue";

const props = defineProps<{ content: string }>();

interface Question {
  type: string;
  question: string;
  options?: string[];
  answer: string;
  explanation: string;
}

const questions = ref<Question[]>([]);
const parseError = ref(false);

try {
  const quiz = JSON.parse(props.content);
  questions.value = quiz.questions || [];
} catch {
  parseError.value = true;
}

// 用户答案
const answers = ref<Record<number, string>>({});
const submitted = ref(false);

function selectAnswer(qIndex: number, answer: string) {
  if (submitted.value) return;
  answers.value[qIndex] = answer;
}

const score = computed(() => {
  if (!submitted.value) return null;
  let correct = 0;
  questions.value.forEach((q, i) => {
    const userAnswer = (answers.value[i] || "").trim();
    const correctAnswer = q.answer.trim();
    const isCorrect =
      q.type === "choice"
        ? userAnswer.startsWith(correctAnswer) || userAnswer === correctAnswer
        : userAnswer.toLowerCase() === correctAnswer.toLowerCase();
    if (isCorrect) correct++;
  });
  return { correct, total: questions.value.length };
});

const canSubmit = computed(() => {
  return questions.value.every((_, i) => (answers.value[i] || "").trim() !== "");
});

function handleSubmit() {
  if (!canSubmit.value) return;
  submitted.value = true;
}

function handleRetry() {
  answers.value = {};
  submitted.value = false;
}

function isCorrect(qIndex: number): boolean | null {
  if (!submitted.value) return null;
  const userAnswer = (answers.value[qIndex] || "").trim();
  const correctAnswer = questions.value[qIndex].answer.trim();
  return userAnswer.startsWith(correctAnswer) || userAnswer === correctAnswer ||
    userAnswer.toLowerCase() === correctAnswer.toLowerCase();
}

function isWrong(qIndex: number): boolean | null {
  const r = isCorrect(qIndex);
  return r === null ? null : !r;
}
</script>

<template>
  <div v-if="parseError" class="quiz-error">
    <p>题目数据解析失败</p>
  </div>
  <div v-else class="quiz-root">
    <!-- 题目列表 -->
    <div v-for="(q, qi) in questions" :key="qi" class="quiz-question" :class="{ correct: isCorrect(qi), wrong: isWrong(qi) }">
      <div class="q-header">
        <span class="q-num">{{ qi + 1 }}.</span>
        <span class="q-type">[{{ q.type === "choice" ? "选择题" : q.type === "fill" ? "填空题" : "简答题" }}]</span>
        <span class="q-text">{{ q.question }}</span>
        <CheckOutlined v-if="isCorrect(qi)" class="q-icon correct-icon" />
        <CloseOutlined v-if="isWrong(qi)" class="q-icon wrong-icon" />
      </div>

      <!-- 选择题 -->
      <div v-if="q.type === 'choice' && q.options" class="q-options">
        <div
          v-for="(opt, oi) in q.options"
          :key="oi"
          class="q-option"
          :class="{
            selected: answers[qi] === opt,
            'answer-correct': submitted && opt.startsWith(q.answer),
            'answer-wrong': submitted && answers[qi] === opt && !opt.startsWith(q.answer),
          }"
          @click="selectAnswer(qi, opt)"
        >
          {{ opt }}
        </div>
      </div>

      <!-- 填空题 -->
      <div v-if="q.type === 'fill'" class="q-input-wrap">
        <input
          v-model="answers[qi]"
          class="q-input"
          :disabled="submitted"
          placeholder="请输入你的答案..."
          @keyup.enter="handleSubmit"
        />
      </div>

      <!-- 简答题 -->
      <div v-if="q.type === 'short_answer'" class="q-input-wrap">
        <textarea
          v-model="answers[qi]"
          class="q-textarea"
          :disabled="submitted"
          placeholder="请输入你的回答..."
          rows="3"
        />
      </div>

      <!-- 解析（提交后显示） -->
      <div v-if="submitted" class="q-explanation">
        <span class="explain-label">正确答案：</span>{{ q.answer }}
        <br />
        <span class="explain-label">解析：</span>{{ q.explanation }}
      </div>
    </div>

    <!-- 操作区 -->
    <div class="quiz-actions">
      <template v-if="!submitted">
        <a-button type="primary" :disabled="!canSubmit" @click="handleSubmit">
          提交答案
        </a-button>
        <span v-if="!canSubmit" class="hint-text">请完成所有题目后提交</span>
      </template>
      <template v-else>
        <div class="score-display">
          <span class="score-text">
            得分：<strong>{{ score!.correct }}</strong> / {{ score!.total }}
          </span>
          <a-progress :percent="Math.round(score!.correct / score!.total * 100)" :status="score!.correct === score!.total ? 'success' : 'normal'" style="width: 120px;" />
        </div>
        <a-button @click="handleRetry">重新作答</a-button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.quiz-root { max-width: 800px; }
.quiz-error { color: #ff4d4f; }

.quiz-question {
  margin-bottom: 16px;
  padding: 14px 16px;
  background: #fff;
  border: 1px solid #f0f0f0;
  border-radius: 10px;
  transition: border-color 0.3s, background 0.3s;
}
.quiz-question.correct { border-color: #b7eb8f; background: #f6ffed; }
.quiz-question.wrong { border-color: #ffccc7; background: #fff2f0; }

.q-header { display: flex; align-items: flex-start; gap: 6px; margin-bottom: 10px; flex-wrap: wrap; }
.q-num { font-weight: 700; color: #333; }
.q-type { font-size: 12px; color: #999; background: #f5f5f5; padding: 1px 6px; border-radius: 3px; }
.q-text { font-weight: 500; flex: 1; }
.q-icon { font-size: 16px; }
.correct-icon { color: #52c41a; }
.wrong-icon { color: #ff4d4f; }

.q-options { display: flex; flex-direction: column; gap: 6px; }
.q-option {
  padding: 8px 12px; border: 1px solid #e8e8e8; border-radius: 6px;
  cursor: pointer; transition: all 0.2s; font-size: 14px;
}
.q-option:hover:not(.answer-correct):not(.answer-wrong) { border-color: #1890ff; background: #f0f7ff; }
.q-option.selected { border-color: #1890ff; background: #e6f4ff; }
.q-option.answer-correct { border-color: #52c41a; background: #f6ffed; color: #52c41a; }
.q-option.answer-wrong { border-color: #ff4d4f; background: #fff2f0; color: #ff4d4f; }

.q-input-wrap { margin-top: 4px; }
.q-input {
  width: 100%; padding: 8px 12px; border: 1px solid #d9d9d9; border-radius: 6px;
  font-size: 14px; outline: none; transition: border-color 0.2s;
}
.q-input:focus { border-color: #1890ff; box-shadow: 0 0 0 2px rgba(24,144,255,.15); }
.q-textarea {
  width: 100%; padding: 8px 12px; border: 1px solid #d9d9d9; border-radius: 6px;
  font-size: 14px; resize: vertical; outline: none; font-family: inherit;
}
.q-textarea:focus { border-color: #1890ff; box-shadow: 0 0 0 2px rgba(24,144,255,.15); }

.q-explanation {
  margin-top: 10px; padding: 10px 12px; background: #fafafa; border-radius: 6px;
  font-size: 13px; line-height: 1.6;
}
.explain-label { font-weight: 600; color: #666; }

.quiz-actions {
  margin-top: 20px; display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
}
.hint-text { font-size: 12px; color: #bbb; }
.score-display { display: flex; align-items: center; gap: 12px; }
.score-text { font-size: 16px; }
</style>
