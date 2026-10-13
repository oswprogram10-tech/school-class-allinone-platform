package com.antigravity.classroom.core;

import com.antigravity.classroom.modules.evaluation.LessonRouterBridge;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

/**
 * Antigravity Core-Home: ModuleLifecycleManager
 * 교과별 평가 플러그인 및 확장 모듈의 동적 로드/언로드 및 라이프사이클 관리자
 */
public class ModuleLifecycleManager {
    private static final Logger logger = Logger.getLogger(ModuleLifecycleManager.class.getName());

    public enum ModuleState {
        REGISTERED,
        INITIALIZED,
        ACTIVE,
        PAUSED,
        UNLOADED
    }

    public interface IClassroomPlugin {
        String getId();
        String getName();
        void onInitialize(MainDashboard dashboard);
        void onLessonStart(MainDashboard.LessonSession session);
        void onLessonEnd(MainDashboard.LessonSession session);
        void onUnload();
    }

    public static class ModuleEntry {
        private final IClassroomPlugin plugin;
        private ModuleState state;

        public ModuleEntry(IClassroomPlugin plugin) {
            this.plugin = plugin;
            this.state = ModuleState.REGISTERED;
        }

        public IClassroomPlugin getPlugin() { return plugin; }
        public ModuleState getState() { return state; }
        public void setState(ModuleState state) { this.state = state; }
    }

    private final MainDashboard dashboard;
    private final Map<String, ModuleEntry> modules = new ConcurrentHashMap<>();
    private final List<LifecycleListener> listeners = new ArrayList<>();

    public interface LifecycleListener {
        void onModuleStateChanged(String moduleId, ModuleState newState);
    }

    public ModuleLifecycleManager(MainDashboard dashboard) {
        this.dashboard = dashboard;
    }

    public void addListener(LifecycleListener listener) {
        listeners.add(listener);
    }

    /**
     * 플러그인 등록
     */
    public void registerModule(IClassroomPlugin plugin) {
        if (modules.containsKey(plugin.getId())) {
            logger.warning("모듈이 이미 등록되어 있습니다: " + plugin.getId());
            return;
        }
        ModuleEntry entry = new ModuleEntry(plugin);
        modules.put(plugin.getId(), entry);
        logger.info("모듈 등록 완료: " + plugin.getName() + " (" + plugin.getId() + ")");
    }

    /**
     * 모듈 초기화 및 로드
     */
    public synchronized boolean loadModule(String moduleId) {
        ModuleEntry entry = modules.get(moduleId);
        if (entry == null) return false;

        try {
            entry.getPlugin().onInitialize(dashboard);
            entry.setState(ModuleState.INITIALIZED);
            notifyState(moduleId, ModuleState.INITIALIZED);
            logger.info("모듈 초기화 완료: " + moduleId);
            return true;
        } catch (Exception e) {
            logger.severe("모듈 로드 중 오류 발생 (" + moduleId + "): " + e.getMessage());
            return false;
        }
    }

    /**
     * 수업 차시 시작 시 활성 모듈에 이벤트 전파
     */
    public synchronized void onLessonSessionStarted(MainDashboard.LessonSession session) {
        logger.info("수업 차시 시작 브로드캐스트: " + session.getSubject().getCode() + " [" + session.getAchievementStandard() + "]");
        for (ModuleEntry entry : modules.values()) {
            if (entry.getState() == ModuleState.INITIALIZED || entry.getState() == ModuleState.ACTIVE) {
                entry.getPlugin().onLessonStart(session);
                entry.setState(ModuleState.ACTIVE);
                notifyState(entry.getPlugin().getId(), ModuleState.ACTIVE);
            }
        }
    }

    /**
     * 수업 차시 종료 시 이벤트 전파
     */
    public synchronized void onLessonSessionEnded(MainDashboard.LessonSession session) {
        logger.info("수업 차시 종료 브로드캐스트: " + session.getSessionId());
        for (ModuleEntry entry : modules.values()) {
            if (entry.getState() == ModuleState.ACTIVE) {
                entry.getPlugin().onLessonEnd(session);
                entry.setState(ModuleState.PAUSED);
                notifyState(entry.getPlugin().getId(), ModuleState.PAUSED);
            }
        }
    }

    /**
     * 모듈 언로드
     */
    public synchronized void unloadModule(String moduleId) {
        ModuleEntry entry = modules.get(moduleId);
        if (entry != null && entry.getState() != ModuleState.UNLOADED) {
            try {
                entry.getPlugin().onUnload();
                entry.setState(ModuleState.UNLOADED);
                notifyState(moduleId, ModuleState.UNLOADED);
                logger.info("모듈 언로드 완료: " + moduleId);
            } catch (Exception e) {
                logger.severe("모듈 언로드 실패 (" + moduleId + "): " + e.getMessage());
            }
        }
    }

    public ModuleState getModuleState(String moduleId) {
        ModuleEntry entry = modules.get(moduleId);
        return entry != null ? entry.getState() : ModuleState.UNLOADED;
    }

    public Map<String, ModuleEntry> getAllModules() {
        return Collections.unmodifiableMap(modules);
    }

    private void notifyState(String moduleId, ModuleState state) {
        for (LifecycleListener l : listeners) {
            l.onModuleStateChanged(moduleId, state);
        }
    }
}
