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
    return hashlib.sha256(":".join(hash_elements).encode("utf-8")).hexdigest()
