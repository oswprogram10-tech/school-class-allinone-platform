package com.antigravity.classroom.student;

import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import org.json.JSONObject;

/**
 * [학생용 단말기 전용 네이티브 브리지]
 * Android WebView ↔ Java 메인 스레드 간 양방향 통신 어댑터
 */
public class StudentWebViewBridge {
    private final WebView webView;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final OnStudentActionListener listener;

    public interface OnStudentActionListener {
        void onSubmitThought(String subject, String text);
    }

    public StudentWebViewBridge(WebView webView, OnStudentActionListener listener) {
        this.webView = webView;
        this.listener = listener;
        this.webView.addJavascriptInterface(this, "AntigravityBridge");
    }

    /**
     * AI 3문장 스캐폴딩 피드백을 학생 화면에 주입
     */
    public void pushFeedback(String feedback) {
        try {
            String escaped = JSONObject.quote(feedback != null ? feedback : "");
            String js = String.format("if (window.setStudentFeedback) window.setStudentFeedback(%s);", escaped);
            mainHandler.post(() -> webView.evaluateJavascript(js, null));
        } catch (Exception ignored) {}
    }

    /**
     * 교사가 지정한 당일 교과 및 과제를 학생 화면에 동기화
     */
    public void updateLessonTask(String subjectCode, String taskTitle) {
        try {
            String js = String.format("if (window.switchSubject) window.switchSubject('%s');", subjectCode);
            mainHandler.post(() -> webView.evaluateJavascript(js, null));
        } catch (Exception ignored) {}
    }

    /**
     * 교사의 1:1 개별 지도 완료 알림을 학생 화면에 통지
     */
    public void notifyTeacherResolved(String teacherMemo) {
        try {
            String escaped = JSONObject.quote(teacherMemo != null ? teacherMemo : "지도 완료");
            String js = String.format(
                "const b = document.getElementById('teacherAlert'); " +
                "if (b) { b.innerText = '🎉 선생님께서 1:1 개별 지도를 완료하셨습니다! 소견: ' + %s; b.style.display = 'block'; }", 
                escaped
            );
            mainHandler.post(() -> webView.evaluateJavascript(js, null));
        } catch (Exception ignored) {}
    }

    /**
     * JavaScript에서 학생의 음성/텍스트 생각 제출 시 호출되는 인터페이스
     */
    @JavascriptInterface
    public void submitForEvaluation(String subject, String text) {
        if (listener != null) {
            mainHandler.post(() -> listener.onSubmitThought(subject, text));
        }
    }
}
