package com.antigravity.classroom.modules.evaluation;

import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;

/**
 * Antigravity Native Layer: LessonRouterBridge
 * 비동기 HTTP 라우터 - Android/Java 환경에서 Google Apps Script 백엔드로 비동기 REST POST 통신을 수행합니다.
 */
public class LessonRouterBridge {
    private final String endpointUrl;
    private final ExecutorService executor = Executors.newFixedThreadPool(4);

    public enum Subject {
        KOREAN("korean"), 
        MATH("math"), 
        SCIENCE("science"), 
        SOCIAL("social"), 
        ENGLISH("english"), 
        ARTS("arts");

        private final String code;
        Subject(String code) { this.code = code; }
        public String getCode() { return code; }

        public static Subject fromCode(String code) {
            if (code == null) return KOREAN;
            for (Subject s : values()) {
                if (s.code.equalsIgnoreCase(code.trim())) return s;
            }
            return KOREAN;
        }
    }

    public static class EvaluationRequest {
        public Subject subject;
        public String gradeLevel, standard, conditions, studentId, studentName, submission;

        public EvaluationRequest(Subject subject, String gradeLevel, String standard, 
                                 String conditions, String studentId, String studentName, String submission) {
            this.subject = subject; 
            this.gradeLevel = gradeLevel; 
            this.standard = standard;
            this.conditions = conditions; 
            this.studentId = studentId; 
            this.studentName = studentName; 
            this.submission = submission;
        }

        public String toJson() {
            JSONObject j = new JSONObject();
            j.put("action", "evaluate");
            j.put("subject", subject.getCode());
            j.put("grade_level", gradeLevel);
            j.put("achievement_standard", standard);
            j.put("learning_conditions", conditions);
            j.put("student_id", studentId);
            j.put("student_name", studentName);
            j.put("student_submission", submission);
            return j.toString();
        }
    }

    public static class EvaluationResult {
        public boolean isSuccess;
        public String studentId, studentName, studentSubmission, studentFeedback, keyIssues, errorMessage;
        public int axis1Score, axis2Score, axis3Score;
        public String axis1Label, axis2Label, axis3Label;
        public boolean needIntervention;

        public EvaluationResult(String err) { 
            this.isSuccess = false; 
            this.errorMessage = err; 
        }

        public EvaluationResult() { 
            this.isSuccess = true; 
        }
    }

    public LessonRouterBridge(String endpointUrl) { 
        this.endpointUrl = endpointUrl; 
    }

    public CompletableFuture<EvaluationResult> evaluateAsync(EvaluationRequest req) {
        return CompletableFuture.supplyAsync(() -> {
            try {
                URL url = URI.create(endpointUrl).toURL();
                HttpURLConnection conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("POST");
                conn.setRequestProperty("Content-Type", "application/json; utf-8");
                conn.setDoOutput(true);
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(20000);

                try (OutputStream os = conn.getOutputStream()) {
                    os.write(req.toJson().getBytes(StandardCharsets.UTF_8));
                }

                BufferedReader br = new BufferedReader(new InputStreamReader(
                        conn.getResponseCode() < 300 ? conn.getInputStream() : conn.getErrorStream(),
                        StandardCharsets.UTF_8));
                StringBuilder sb = new StringBuilder();
                String line;
                while ((line = br.readLine()) != null) sb.append(line);

                JSONObject root = new JSONObject(sb.toString());
                if (!"success".equalsIgnoreCase(root.optString("status"))) {
                    return new EvaluationResult(root.optString("message", "평가 엔진 실패"));
                }

                JSONObject data = root.getJSONObject("data");
                JSONObject report = data.getJSONObject("teacher_report");
                JSONObject labels = report.getJSONObject("rubric_labels");
                JSONObject scores = report.getJSONObject("rubric_score");

                EvaluationResult res = new EvaluationResult();
                res.studentId = data.getString("student_id");
                res.studentName = data.getString("student_name");
                res.studentSubmission = data.getString("student_submission");
                res.studentFeedback = data.getString("student_feedback");
                res.axis1Label = labels.getString("axis_1");
                res.axis2Label = labels.getString("axis_2");
                res.axis3Label = labels.getString("axis_3");
                res.axis1Score = scores.getInt("axis_1");
                res.axis2Score = scores.getInt("axis_2");
                res.axis3Score = scores.getInt("axis_3");
                res.keyIssues = report.getString("key_issues");
                res.needIntervention = report.getBoolean("need_teacher_intervention");
                return res;
            } catch (Exception e) {
                return new EvaluationResult("통신 예외: " + e.getMessage());
            }
        }, executor);
    }

    public CompletableFuture<Boolean> logInterventionAsync(String studentId, String studentName, String subject,
                                                          String submission, JSONObject labels, JSONObject scores,
                                                          String keyIssues, String studentFeedback, String teacherMemo) {
        return CompletableFuture.supplyAsync(() -> {
            try {
                URL url = URI.create(endpointUrl).toURL();
                HttpURLConnection conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("POST");
                conn.setRequestProperty("Content-Type", "application/json; utf-8");
                conn.setDoOutput(true);
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(15000);

                JSONObject payload = new JSONObject();
                payload.put("action", "log_intervention");
                payload.put("student_id", studentId);
                payload.put("student_name", studentName);
                payload.put("subject", subject);
                payload.put("submission", submission);
                payload.put("labels", labels);
                payload.put("scores", scores);
                payload.put("key_issues", keyIssues);
                payload.put("student_feedback", studentFeedback);
                payload.put("teacher_memo", teacherMemo);

                try (OutputStream os = conn.getOutputStream()) {
                    os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
                }

                return conn.getResponseCode() < 300;
            } catch (Exception e) {
                return false;
            }
        }, executor);
    }

    public void shutdown() {
        executor.shutdown();
    }
}
