# A11 — 영상 시간 위치 질문과 학생별 답변

Date: 2026-10-25
Cell: `A11-VIDEO-TIMESTAMP-QUESTIONS-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Let a teacher attach timestamp-anchored questions to a teacher-supplied HTTPS
video link, let each student answer per prompt, and keep the response tied to the
student, the prompt, the prompt version, the submission time, and the student's
own self-reported video position. Watching behavior must never be inferred or
reported as understanding.

## Required behaviour

- Teacher-only create/edit/list/detail of video activities for an accessible
  class. An activity contains a title, an HTTPS URL, an explicit rights
  attestation, and 1–20 prompts with positions from 0 to 86400 seconds.
- Reject non-HTTPS URLs, missing rights confirmation, empty/overlong prompts,
  positions outside the bound, and editing another teacher's activity.
- Increment a prompt version when prompt content changes. A student save carrying
  an old version returns 409 and the UI reloads the latest prompts.
- Student list shows only activities for classes the student actively belongs to,
  with prompt count and the number of prompts the student answered. The list must
  not expose the video URL; the per-activity detail may return it so the student
  can open the media.
- Student detail returns only the signed-in student's responses with prompt id,
  prompt version, response text, self-reported position, and timestamps.
- Teacher detail returns class responses with student name/number, prompt text and
  version, response, self-reported position, and saved time.
- Opening a video uses the stored URL with a `#t=<seconds>` fragment in a new
  window; the platform does not host, embed, download, or transcode video.
- Display an explicit statement that watch time is not judged as comprehension.
- Keep the existing assignment, inquiry, grading, statistics, and privacy flows
  unchanged.

## Verification

Local service tests, cloud service tests, backup scope/restore tests, cloud UI
smoke, static UI checks, JavaScript/Python syntax checks, and UTF-8/whitespace
checks. Tests use synthetic classes, teacher/student accounts, and URLs only.

## Out of scope / prohibited

No third-party video embed, hosting, download, DRM, transcript, analytics,
camera/microphone capture, watch-time measurement, automatic comprehension
judgement, cross-class browsing, public feed, student messaging, leaderboard, or
score derived from video behavior. No package install, production data, real
account, external upload, commit, push, merge, deploy, or schema version bump.
