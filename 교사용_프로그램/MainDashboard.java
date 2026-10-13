package com.antigravity.classroom.core;

import com.antigravity.classroom.modules.evaluation.LessonRouterBridge;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Antigravity Core-Home: MainDashboard
 * 학급 관리 메인 쉘 환경 - 기본 출결 관리, 1인 1역(학급 역할) 관리 및 수업 차시 생명주기 제어
 */
public class MainDashboard {

    public enum AttendanceStatus {
        PRESENT("출석"),
        ABSENT("결석"),
        TARDY("지각"),
        EARLY_LEAVE("조퇴");

        private final String displayName;
        AttendanceStatus(String displayName) { this.displayName = displayName; }
        public String getDisplayName() { return displayName; }
    }

    public static class Student {
        private final String id;
        private final String name;
        private AttendanceStatus attendance;
        private String classroomRole; // 1인 1역 (예: 환경도우미, 스마트기기 관리자 등)
        private String note;

        public Student(String id, String name, String classroomRole) {
            this.id = id;
            this.name = name;
            this.classroomRole = classroomRole;
            this.attendance = AttendanceStatus.PRESENT;
            this.note = "";
        }

        public String getId() { return id; }
        public String getName() { return name; }
        public AttendanceStatus getAttendance() { return attendance; }
        public void setAttendance(AttendanceStatus attendance) { this.attendance = attendance; }
        public String getClassroomRole() { return classroomRole; }
        public void setClassroomRole(String classroomRole) { this.classroomRole = classroomRole; }
        public String getNote() { return note; }
        public void setNote(String note) { this.note = note; }

        @Override
        public String toString() {
            return String.format("[%s] %s (%s, %s)", id, name, attendance.getDisplayName(), classroomRole);
        }
    }

    public static class LessonSession {
        private final String sessionId;
        private final LessonRouterBridge.Subject subject;
        private final String gradeLevel;
        private final String achievementStandard;
        private final String learningConditions;
        private final String startedAt;
        private boolean active;

        public LessonSession(LessonRouterBridge.Subject subject, String gradeLevel, 
                             String achievementStandard, String learningConditions) {
            this.sessionId = UUID.randomUUID().toString();
            this.subject = subject;
            this.gradeLevel = gradeLevel;
            this.achievementStandard = achievementStandard;
            this.learningConditions = learningConditions;
            this.startedAt = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"));
            this.active = true;
        }

        public String getSessionId() { return sessionId; }
        public LessonRouterBridge.Subject getSubject() { return subject; }
        public String getGradeLevel() { return gradeLevel; }
        public String getAchievementStandard() { return achievementStandard; }
        public String getLearningConditions() { return learningConditions; }
        public String getStartedAt() { return startedAt; }
        public boolean isActive() { return active; }
        public void completeSession() { this.active = false; }
    }

    private final Map<String, Student> students = new ConcurrentHashMap<>();
    private final ModuleLifecycleManager moduleManager;
    private LessonSession currentSession;

    public MainDashboard() {
        this.moduleManager = new ModuleLifecycleManager(this);
        initDefaultRoster();
    }

    /**
     * 기본 학급 명부 및 1인 1역 초기화
     */
    private void initDefaultRoster() {
        registerStudent(new Student("STD-01", "김민준", "스마트기기 충전 관리자"));
        registerStudent(new Student("STD-02", "이서연", "칠판 및 보드 정리"));
        registerStudent(new Student("STD-03", "박도윤", "온습도 및 환기 도우미"));
        registerStudent(new Student("STD-04", "최지우", "학급 도서 정리도우미"));
        registerStudent(new Student("STD-05", "정예준", "우유 및 급식 도우미"));
        registerStudent(new Student("STD-06", "강하은", "알림장 및 게시물 도우미"));
    }

    public void registerStudent(Student student) {
        students.put(student.getId(), student);
    }

    public Student getStudent(String studentId) {
        return students.get(studentId);
    }

    public Collection<Student> getAllStudents() {
        return Collections.unmodifiableCollection(students.values());
    }

    public void updateAttendance(String studentId, AttendanceStatus status) {
        Student s = students.get(studentId);
        if (s != null) {
            s.setAttendance(status);
        }
    }

    public void updateClassroomRole(String studentId, String newRole) {
        Student s = students.get(studentId);
        if (s != null) {
            s.setClassroomRole(newRole);
        }
    }

    /**
     * 차시 시작: 당일 교과와 성취기준, 학습 조건을 활성화하고 평가 모듈을 로드
     */
    public synchronized LessonSession startLesson(LessonRouterBridge.Subject subject, 
                                                 String gradeLevel, 
                                                 String achievementStandard, 
                                                 String learningConditions) {
        if (currentSession != null && currentSession.isActive()) {
            currentSession.completeSession();
        }
        currentSession = new LessonSession(subject, gradeLevel, achievementStandard, learningConditions);
        moduleManager.onLessonSessionStarted(currentSession);
        return currentSession;
    }

    public synchronized void endCurrentLesson() {
        if (currentSession != null) {
            currentSession.completeSession();
            moduleManager.onLessonSessionEnded(currentSession);
        }
    }

    public LessonSession getCurrentSession() {
        return currentSession;
    }

    public ModuleLifecycleManager getModuleManager() {
        return moduleManager;
    }
}
