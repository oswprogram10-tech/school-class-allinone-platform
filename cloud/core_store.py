"""Where the four core Firestore collections are named.

Every function here only builds a reference, exactly as callers used to write inline
(``db.collection(NAME)`` or ``db.collection(NAME).document(doc_id)``); it never talks to the
database. Reads, writes, queries and transactions stay with the caller, so the calls that
reach Firestore, and their order, are the same as before.
"""

AUDIT_LOGS = "auditLogs"
TEACHERS = "teachers"
CLASS_MEMBERSHIPS = "classMemberships"
CLASSES = "classes"


def audit_log_collection(db):
    return db.collection(AUDIT_LOGS)


def audit_log_doc(db, log_id):
    return db.collection(AUDIT_LOGS).document(log_id)


def teacher_collection(db):
    return db.collection(TEACHERS)


def teacher_doc(db, teacher_id):
    return db.collection(TEACHERS).document(teacher_id)


def class_membership_collection(db):
    return db.collection(CLASS_MEMBERSHIPS)


def class_membership_doc(db, membership_id):
    return db.collection(CLASS_MEMBERSHIPS).document(membership_id)


def class_collection(db):
    return db.collection(CLASSES)


def class_doc(db, class_id):
    return db.collection(CLASSES).document(class_id)
