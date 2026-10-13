/**
 * @file Code.gs
 * [최종 통합 명세서] 다교과 동적 프롬프트 조립 및 평가 데이터 누적 엔진
 * 
 * 1. 2022 개정 교육과정 기반 6대 교과(국어, 수학, 과학, 사회, 영어, 예체능) 3축 루브릭 레지스트리
 * 2. Google Gemini 1.5 Flash API를 활용한 정량 루브릭 채점(1~5점) 및 3문장 스캐폴딩 피드백 생성
 * 3. LockService 기반 Google Sheets 동시성 제어 1:1 개별지도 시계열 원장 누적
 */

// ==========================================
// [설정 영역] 배포 시 사용자 환경에 맞게 키/ID 설정
// ==========================================
const GEMINI_API_KEY = "YOUR_GEMINI_API_KEY_HERE";
const SPREADSHEET_ID = "YOUR_SPREADSHEET_ID_HERE";
const LOG_SHEET_NAME = "1대1_개별지도_누적기록";

// ==========================================
// [6대 교과 다차원 루브릭 레지스트리]
// ==========================================
const REGISTRY = {
  korean: {
    labels: { axis_1: "내용", axis_2: "구조", axis_3: "표현" },
    spec: "- axis_1 (내용): 주제 연관성 및 아이디어 독창성 (1~5)\n- axis_2 (구조): 문단 구성 및 논리적 연결 (1~5)\n- axis_3 (표현): 어휘 선택 및 문장 호응 (1~5)"
  },
  math: {
    labels: { axis_1: "개념 이해", axis_2: "풀이 과정", axis_3: "수학적 표현" },
    spec: "- axis_1 (개념 이해): 연산 원리 적용 및 오개념 유무 (1~5)\n- axis_2 (풀이 과정): 문제 해결 전략의 논리성과 타당성 (1~5)\n- axis_3 (수학적 표현): 기호, 식, 단위 표기의 정확성 (1~5)"
  },
  science: {
    labels: { axis_1: "가설", axis_2: "관찰", axis_3: "결론" },
    spec: "- axis_1 (가설): 탐구 문제에 맞는 가설 설정 (1~5)\n- axis_2 (관찰): 실험 데이터의 객관적 기록 (1~5)\n- axis_3 (결론): 타당한 과학 원리 도출 및 오개념 여부 (1~5)"
  },
  social: {
    labels: { axis_1: "개념", axis_2: "관점", axis_3: "해결" },
    spec: "- axis_1 (개념): 사회 핵심 사실 이해 (1~5)\n- axis_2 (관점): 다각적 시각 분석 (1~5)\n- axis_3 (해결): 타당한 대안 제시 (1~5)"
  },
  english: {
    labels: { axis_1: "소통", axis_2: "어휘", axis_3: "정확성" },
    spec: "- axis_1 (소통): 전달 목적 부합성 (1~5)\n- axis_2 (어휘): 상황별 적절한 어휘 사용 (1~5)\n- axis_3 (정확성): 철자, 대소문자, 기본 문법 (1~5)"
  },
  arts: {
    labels: { axis_1: "의도", axis_2: "창의", axis_3: "성찰" },
    spec: "- axis_1 (의도): 주제 표현의 명확성 (1~5)\n- axis_2 (창의): 독창적 발상과 접근 (1~5)\n- axis_3 (성찰): 제작 과정 성찰 및 배운 점 (1~5)"
  }
};

const MASTER_PROMPT_TEMPLATE = `
# Role & Persona
당신은 초등학교 교실에서 학생 개별 성장을 돕는 친절한 'AI 학습 페이스메이커'이자 교사 보조 평가관입니다.

# Guidelines & Constraints
1. 학생 피드백: 직접 정답이나 수정문을 주지 말고, 스스로 사고할 수 있는 힌트형 발문으로 3문장 이내 작성.
2. 교사 리포트: 아래 3축 루브릭 기준에 따라 1~5점 정수로 평가하고, 심각한 오개념/이탈 발생 시 need_teacher_intervention을 true로 지정.

# Rubric Criteria
$[DYNAMIC_RUBRIC_SPEC]

# Input Context
- 학년: $[GRADE_LEVEL]
- 성취기준: $[ACHIEVEMENT_STANDARD]
- 학습 조건: $[LEARNING_CONDITIONS]
- 학생 제출물: $[STUDENT_SUBMISSION]

# Strict Output Format (Pure JSON Only)
{
  "student_feedback": "3문장 이내 격려 및 힌트 발문",
  "teacher_report": {
    "rubric_score": {
      "axis_1": 1~5,
      "axis_2": 1~5,
      "axis_3": 1~5
    },
    "key_issues": "영역별 점수 사유 및 핵심 지도 포인트 요약",
    "need_teacher_intervention": true/false
  }
}`;

function doPost(e) {
  try {
    const payload = JSON.parse(e.postData.contents);
    const action = payload.action || "evaluate";

    if (action === "log_intervention") {
      return handleLogIntervention(payload);
    } else {
      return handleEvaluation(payload);
    }
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: err.toString()
    })).setMimeType(ContentService.MimeType.JSON);
  }
}

function doGet(e) {
  return ContentService.createTextOutput(JSON.stringify({
    status: "success",
    message: "Antigravity Classroom Suite Backend Engine is active.",
    supported_subjects: Object.keys(REGISTRY),
    server_time: new Date().toISOString()
  })).setMimeType(ContentService.MimeType.JSON);
}

function handleEvaluation(payload) {
  const config = REGISTRY[payload.subject] || REGISTRY.korean;
  const prompt = MASTER_PROMPT_TEMPLATE
    .replace("$[DYNAMIC_RUBRIC_SPEC]", config.spec)
    .replace("$[GRADE_LEVEL]", payload.grade_level || "초등학교 5학년")
    .replace("$[ACHIEVEMENT_STANDARD]", payload.achievement_standard || "교과 핵심 성취기준")
    .replace("$[LEARNING_CONDITIONS]", payload.learning_conditions || "기본 학습 조건")
    .replace("$[STUDENT_SUBMISSION]", payload.student_submission || "");

  const url = `https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key=${GEMINI_API_KEY}`;
  const response = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    payload: JSON.stringify({
      contents: [{ parts: [{ text: prompt }] }],
      generationConfig: { responseMimeType: "application/json" }
    }),
    muteHttpExceptions: true
  });

  const resCode = response.getResponseCode();
  if (resCode >= 300) {
    throw new Error(`Gemini API Error (HTTP ${resCode}): ${response.getContentText()}`);
  }

  const resJson = JSON.parse(response.getContentText());
  const parsedLLM = JSON.parse(resJson.candidates[0].content.parts[0].text);

  const finalOutput = {
    status: "success",
    data: {
      student_id: payload.student_id,
      student_name: payload.student_name,
      student_submission: payload.student_submission,
      student_feedback: parsedLLM.student_feedback,
      teacher_report: {
        rubric_labels: config.labels,
        rubric_score: parsedLLM.teacher_report.rubric_score,
        key_issues: parsedLLM.teacher_report.key_issues,
        need_teacher_intervention: parsedLLM.teacher_report.need_teacher_intervention
      }
    }
  };

  return ContentService.createTextOutput(JSON.stringify(finalOutput))
    .setMimeType(ContentService.MimeType.JSON);
}

function handleLogIntervention(payload) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);

  try {
    const ss = SPREADSHEET_ID === "YOUR_SPREADSHEET_ID_HERE" 
               ? SpreadsheetApp.getActiveSpreadsheet() 
               : SpreadsheetApp.openById(SPREADSHEET_ID);
    let sheet = ss.getSheetByName(LOG_SHEET_NAME);
    if (!sheet) sheet = initLogSheet(ss);

    const timestamp = Utilities.formatDate(new Date(), "Asia/Seoul", "yyyy-MM-dd HH:mm:ss");
    const scores = payload.scores || {};
    const labels = payload.labels || {};

    sheet.appendRow([
      timestamp,
      payload.student_id || "-",
      payload.student_name || "-",
      payload.subject || "-",
      payload.submission || "-",
      `${labels.axis_1 || '축1'}: ${scores.axis_1 || '-'}점`,
      `${labels.axis_2 || '축2'}: ${scores.axis_2 || '-'}점`,
      `${labels.axis_3 || '축3'}: ${scores.axis_3 || '-'}점`,
      payload.key_issues || "-",
      payload.student_feedback || "-",
      payload.teacher_memo || "지도 완료",
      "완료"
    ]);

    return ContentService.createTextOutput(JSON.stringify({ 
      status: "success", 
      logged_at: timestamp,
      student_id: payload.student_id 
    })).setMimeType(ContentService.MimeType.JSON);
  } finally {
    lock.releaseLock();
  }
}

function initLogSheet(ss) {
  const sheet = ss.insertSheet(LOG_SHEET_NAME);
  const headers = ["일시", "학생ID", "이름", "교과", "제출내용", "지표1", "지표2", "지표3", "진단사유", "안내발문", "교사메모", "상태"];
  sheet.appendRow(headers);
  sheet.getRange(1, 1, 1, headers.length)
       .setBackground("#1E293B")
       .setFontColor("#FFFFFF")
       .setFontWeight("bold");
  sheet.setFrozenRows(1);
  return sheet;
}
