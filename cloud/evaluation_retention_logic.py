"""Pure, dependency-free helpers for retention deletion previews."""
import hashlib
from typing import Iterable


def retention_deletion_preview_hash(
    class_id: str,
    version_ids: Iterable[str],
    answer_ids: Iterable[str],
    media_ids: Iterable[str],
    transcript_ids: Iterable[str],
    grading_ids: Iterable[str],
    deliberation_ids: Iterable[str],
    version_media_ids: Iterable[str],
    ai_authoring_job_ids: Iterable[str] = (),
    game_content_ids: Iterable[str] = (),
    classroom_diagnostic_ids: Iterable[str] = (),
    guardian_report_ids: Iterable[str] = (),
    guardian_engagement_ids: Iterable[str] = (),
) -> str:
    """Return the stable preview fingerprint used to fence deletion execution.

    Preserve the established hash layout: class ID followed by each sorted ID
    group, comma-delimited within a group and colon-delimited between groups.
    """
    hash_elements = [
        class_id,
        ",".join(sorted(version_ids)),
        ",".join(sorted(answer_ids)),
        ",".join(sorted(media_ids)),
        ",".join(sorted(transcript_ids)),
        ",".join(sorted(grading_ids)),
        ",".join(sorted(deliberation_ids)),
        ",".join(sorted(version_media_ids)),
    ]
    ai_job_ids = tuple(ai_authoring_job_ids)
    # Preserve the original fingerprint for existing previews with no AI jobs.
    if ai_job_ids:
        hash_elements.append(",".join(sorted(ai_job_ids)))
    game_ids = tuple(game_content_ids)
    if game_ids:
        hash_elements.append(",".join(sorted(game_ids)))
    diagnostic_ids = tuple(classroom_diagnostic_ids)
    if diagnostic_ids:
        hash_elements.append(",".join(sorted(diagnostic_ids)))
    guardian_ids = tuple(guardian_report_ids)
    if guardian_ids:
        hash_elements.append(",".join(sorted(guardian_ids)))
    engagement_ids = tuple(guardian_engagement_ids)
    if engagement_ids:
        hash_elements.append(",".join(sorted(engagement_ids)))
    return hashlib.sha256(":".join(hash_elements).encode("utf-8")).hexdigest()
