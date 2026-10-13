package com.antigravity.classroom.teacher;

import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import org.json.JSONObject;

/**
 * [교사용 대시보드 전용 네이티브 브리지]
 * Android WebView ↔ Java 메인 스레드 간 양방향 통신 어댑터
 */
public class TeacherWebViewBridge {
    private final WebView webView;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final OnTeacherActionListener listener;

    public interface OnTeacherActionListener {
        void onInterventionLogged(String studentId, String teacherMemo);
        void onSubjectChanged(String newSubject);
    }

    public TeacherWebViewBridge(WebView webView, OnTeacherActionListener listener) {
        this.webView = webView;
        this.listener = listener;
        this.webView.addJavascriptInterface(this, "AntigravityTeacherBridge");
    }

    /**
     * 학생 평가 결과 및 3축 레이더 차트 데이터를 대시보드 웹뷰로 푸시
     */
    public void pushReportToDashboard(JSONObject reportJson) {
        try {
            String js = String.format("if (window.updateDashboardView) window.updateDashboardView(%s);", reportJson.toString());
            mainHandler.post(() -> webView.evaluateJavascript(js, null));
        } catch (Exception ignored) {}
    }

    /**
     * 교사가 1:1 개별 지도 완료 시 호출되는 네이티브 인터페이스
     */
    @JavascriptInterface
    public void resolveIntervention(String studentId, String teacherMemo) {
        if (listener != null) {
            mainHandler.post(() -> listener.onInterventionLogged(studentId, teacherMemo));
        }
    }

    /**
     * 교사가 교과 변경 시 호출되는 네이티브 인터페이스
     */
    @JavascriptInterface
    public void onSubjectSelect(String subjectCode) {
        if (listener != null) {
            mainHandler.post(() -> listener.onSubjectChanged(subjectCode));
        }
    }
}
