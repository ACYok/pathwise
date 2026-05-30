<script setup lang="ts">
import { ref, watch } from "vue";
import { CodeOutlined, CaretRightOutlined, CheckCircleOutlined } from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { runCode, type CodePracticeResult } from "@/api/assessment";

const emit = defineEmits<{
  submit: [result: CodePracticeResult];
  skip: [];
}>();

const code = ref("");
const running = ref(false);
const output = ref("");
const hasRun = ref(false);
const runSuccess = ref(false);
const runError = ref("");
const sampleCode = `# 在此编写你的 Python 代码
# 例如：实现一个简单的线性回归
import numpy as np

def predict(x, w, b):
    return w * x + b

# 测试
x = np.array([1, 2, 3, 4, 5])
y = np.array([2, 4, 6, 8, 10])
w, b = 2, 0
pred = predict(x, w, b)
print("预测结果:", pred)
print("实际值:", y)
`;

const codePlaceholder = ref(sampleCode);

async function handleRun() {
  if (!code.value.trim()) {
    message.warning("请先编写代码");
    return;
  }
  running.value = true;
  output.value = "";
  runError.value = "";
  try {
    const { data } = await runCode(code.value);
    if (data.code === 0 && data.data) {
      const result = data.data;
      if (result.blocked) {
        runError.value = result.blocked_reason || "代码包含禁止的操作";
        runSuccess.value = false;
      } else if (result.timed_out) {
        runError.value = `代码执行超时`;
        output.value = result.stderr || "";
        runSuccess.value = false;
      } else if (result.exit_code !== 0) {
        runError.value = `代码执行出错 (exit code: ${result.exit_code})`;
        output.value = result.stderr || result.stdout || "";
        runSuccess.value = false;
      } else {
        output.value = result.stdout || "(无输出)";
        runSuccess.value = true;
      }
    } else {
      runError.value = data.message || "执行失败";
      runSuccess.value = false;
    }
    hasRun.value = true;
  } catch {
    runError.value = "请求执行服务失败";
    runSuccess.value = false;
    hasRun.value = true;
  } finally {
    running.value = false;
  }
}

function handleSubmit() {
  emit("submit", {
    code: code.value,
    output: output.value,
    passed: runSuccess.value,
  });
}

function handleSkip() {
  emit("skip");
}
</script>

<template>
  <div class="code-practice-card">
    <div class="code-header">
      <CodeOutlined style="color: #52c41a; font-size: 16px;" />
      <span class="code-title">代码练习</span>
      <a-tag color="green">实践能力</a-tag>
    </div>

    <div class="code-desc">
      请根据当前知识点编写相应的 Python 代码，运行验证后提交。代码将作为评估 application 维度的依据。
    </div>

    <div class="code-editor-wrap">
      <a-textarea
        v-model:value="code"
        :placeholder="codePlaceholder"
        :rows="12"
        class="code-editor"
        :auto-size="{ minRows: 8, maxRows: 20 }"
      />
    </div>

    <div class="code-actions">
      <a-space>
        <a-button
          type="primary"
          :loading="running"
          @click="handleRun"
        >
          <CaretRightOutlined /> 运行代码
        </a-button>
        <a-button
          v-if="hasRun"
          type="primary"
          ghost
          @click="handleSubmit"
        >
          <CheckCircleOutlined /> 提交并继续
        </a-button>
        <a-button @click="handleSkip">
          跳过代码练习
        </a-button>
      </a-space>
    </div>

    <!-- 运行输出 -->
    <div v-if="hasRun || running" class="code-output">
      <div class="output-header">
        <span>运行结果</span>
        <a-tag v-if="runSuccess" color="success">通过</a-tag>
        <a-tag v-else-if="runError" color="error">错误</a-tag>
        <a-spin v-if="running" size="small" />
      </div>
      <div v-if="runError" class="output-error">{{ runError }}</div>
      <pre v-if="output" class="output-content">{{ output }}</pre>
    </div>

    <div class="code-note">
      提示：代码执行超时 10 秒，输出截断 5000 字符。禁止 import os、subprocess、open 等危险操作。
    </div>
  </div>
</template>

<style scoped>
.code-practice-card {
  border: 1px solid #e8e8e8;
  border-radius: 10px;
  padding: 20px;
  background: #fafafa;
}

.code-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.code-title {
  font-size: 16px;
  font-weight: 600;
}

.code-desc {
  font-size: 13px;
  color: #666;
  margin-bottom: 14px;
  line-height: 1.6;
}

.code-editor-wrap {
  margin-bottom: 12px;
}

.code-editor :deep(textarea) {
  font-family: 'Consolas', 'Monaco', 'Courier New', monospace !important;
  font-size: 13px !important;
  line-height: 1.6 !important;
  background: #1e1e1e !important;
  color: #d4d4d4 !important;
  border-radius: 8px !important;
  padding: 14px !important;
  border: 1px solid #333 !important;
  tab-size: 4;
}

.code-actions {
  margin-bottom: 14px;
}

.code-output {
  background: #fff;
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  padding: 12px 16px;
  margin-bottom: 12px;
}

.output-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 8px;
}

.output-error {
  color: #ff4d4f;
  font-size: 13px;
  font-family: 'Consolas', 'Monaco', monospace;
  padding: 8px;
  background: #fff2f0;
  border-radius: 6px;
  border: 1px solid #ffccc7;
}

.output-content {
  font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.6;
  background: #f5f5f5;
  padding: 10px;
  border-radius: 6px;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 300px;
  overflow-y: auto;
}

.code-note {
  font-size: 12px;
  color: #999;
}
</style>
