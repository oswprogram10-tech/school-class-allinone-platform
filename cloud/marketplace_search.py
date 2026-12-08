"""Search section of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceSearchMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
import collections
import json

from .identity import IdentityError
from .marketplace_shared import (DEFAULT_PAGE_SIZE, DURATION_FILTERS, MAX_SCAN_PER_REQUEST,
                                 PAGE_SIZES, REVIEW_FILTERS, _iso_text, normalize_search_text)


class MarketplaceSearchMixin:
    """Search methods of ``MarketplaceService``."""

    # ------------------------------------------------------------------ search
    def _problem_row(self, teacher_id, share_id, share):
        return {
            "type": "problem",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "unit": share.get("unit", ""),
            "tags": share.get("tags") if isinstance(share.get("tags"), list) else [],
            "bundle": share.get("problem_count", 1) > 1,
            "problem_count": share.get("problem_count", 1),
            "version": share.get("version", ""),
            "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("content_sha256", ""),
            "fit": self._fit(share, "problem"),
        }

    def _game_row(self, teacher_id, share_id, share):
        return {
            "type": "game",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "category": share.get("category", ""),
            "tags": share.get("tags") if isinstance(share.get("tags"), list) else [],
            "runtime": "static",
            "source_type": share.get("source_type", ""),
            "ready_to_run": share.get("source_type") in {"approved_catalog", "trusted_signature",
                                                         "approved_submission"},
            "is_published": True,
            "can_download": True,
            "can_run": share.get("source_type") in {"approved_catalog", "trusted_signature",
                                                     "approved_submission"},
            "not_ready_reason": None,
            "version": share.get("version", ""),
            "package_bytes": share.get("package_bytes"),
            "file_count": share.get("file_count"),
            "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("package_hash", ""),
            "fit": self._fit(share, "game"),
            # 설치판 호환 (P5): None for snapshots published before the check existed.
            "local_compat": share.get("local_compat") if isinstance(share.get("local_compat"), dict) else None,
        }

    def _server_game_row(self, teacher_id, share_id, share):
        return {
            "type": "game", "id": share_id, "title": share.get("title", ""),
            "description": share.get("description", ""), "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""), "category": share.get("category", "서버형 게임"),
            "tags": share.get("tags", []), "runtime": "server",
            "source_type": "approved_server_submission", "ready_to_run": False,
            "is_published": True, "can_download": True, "can_run": False,
            "not_ready_reason": "게임 관제실에서 수업에 추가한 뒤 실행 가능",
            "version": share.get("version", ""), "package_bytes": share.get("package_bytes"),
            "file_count": share.get("file_count"),
            "published_at": _iso_text(share.get("published_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("package_hash", ""),
            "fit": self._fit(share, "game"),
        }

    def _game_content_row(self, teacher_id, share_id, share):
        """Public fields only: no body, object path, generation or owner id."""
        return {
            "type": "game_content",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "tags": list(share.get("tags")) if isinstance(share.get("tags"), list) else [],
            "game_id": share.get("game_id", ""),
            "kind": share.get("kind", ""),
            "bytes": share.get("bytes"),
            "published_at": _iso_text(share.get("published_at")),
            "is_owner": share.get("owner_id") == teacher_id,
        }

    def _game_content_stream(self, cursor_pair=None):
        return self._typed_stream(self.learning.db.collection("gameContentShares"), cursor_pair)

    def _typed_stream(self, collection, cursor_pair, extra_filter=None):
        """Return a bounded, stable newest-first batch after a document watermark.

        Firestore resumes from the consumed snapshot, which includes its document
        name as a tie breaker. The in-memory fixture has no cursor API, so it sorts
        and filters by the same (timestamp, id) pair locally.
        """
        base = (collection.where("status", "==", "published")
                .order_by("published_at", direction="DESCENDING"))
        if hasattr(base, "start_after"):
            base = base.order_by("__name__", direction="DESCENDING")
            if cursor_pair:
                try:
                    snapshot = collection.document(cursor_pair[1]).get()
                    if not snapshot.exists:
                        raise ValueError("cursor document is unavailable")
                    base = base.start_after(snapshot)
                except Exception as exc:
                    raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST") from exc
            snapshots = list(base.limit(MAX_SCAN_PER_REQUEST).stream())
            has_more = len(snapshots) == MAX_SCAN_PER_REQUEST
        else:
            snapshots = list(base.stream())
            rows = []
            for snap in snapshots:
                share = snap.to_dict() or {}
                published = _iso_text(share.get("published_at") or share.get("updated_at"))
                pair = (published, snap.id)
                if cursor_pair and not pair < tuple(cursor_pair):
                    continue
                rows.append((pair, snap, share))
            rows.sort(key=lambda item: item[0], reverse=True)
            has_more = len(rows) > MAX_SCAN_PER_REQUEST
            snapshots = [(snap, share) for _, snap, share in rows[:MAX_SCAN_PER_REQUEST]]
            return [
                (snap.id, share, (_iso_text(share.get("published_at") or share.get("updated_at")), snap.id))
                for snap, share in snapshots
            ], has_more

        rows = []
        for snap in snapshots:
            share = snap.to_dict() or {}
            published = _iso_text(share.get("published_at") or share.get("updated_at"))
            rows.append((snap.id, share, (published, snap.id)))
        return rows, has_more

    def _problem_stream(self, cursor_pair=None):
        return self._typed_stream(self.learning.db.collection("problemShares"), cursor_pair)

    def _game_stream(self, cursor_pair=None):
        return self._typed_stream(self.games.db.collection("gameShares"), cursor_pair,
                                  extra_filter=self.games._share_submission_is_current)

    @staticmethod
    def _server_share_view(service, share_id, doc):
        """The public-share shape of a marketplace-shared server game submission."""
        share_current = service._marketplace_share_is_current(doc)
        share_meta = doc.get("marketplace_share") or {}
        return {
            "id": share_id, "status": "published", "owner_id": doc.get("owner_id"),
            "title": doc.get("title", ""), "description": share_meta.get("description", ""),
            "subject": share_meta.get("subject", ""), "grade_band": share_meta.get("grade_band", ""),
            "category": doc.get("category", "서버형 게임"),
            "tags": share_meta.get("tags") if isinstance(share_meta.get("tags"), list) else [],
            "version": doc.get("version", ""), "package_hash": doc.get("package_hash", ""),
            "package_bytes": doc.get("package_bytes"), "file_count": doc.get("file_count"),
            "published_at": doc.get("marketplace_published_at"),
            "test_price_krw": share_meta.get("test_price_krw"),
            "search_blob": share_meta.get("search_blob", ""),
            "source_type": "approved_server_submission", "runtime": "server",
            "_share_current": share_current,
        }

    def _server_stream(self, cursor_pair=None):
        service = self._server_game_service()
        if service is None:
            return [], False
        collection = service.db.collection("serverGameSubmissions")
        base = (collection.where("marketplace_shared", "==", True)
                .order_by("marketplace_published_at", direction="DESCENDING"))
        if hasattr(base, "start_after"):
            base = base.order_by("__name__", direction="DESCENDING")
            if cursor_pair:
                try:
                    snapshot = collection.document(cursor_pair[1]).get()
                    if not snapshot.exists:
                        raise ValueError("cursor document is unavailable")
                    base = base.start_after(snapshot)
                except Exception as exc:
                    raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST") from exc
            snapshots = list(base.limit(MAX_SCAN_PER_REQUEST).stream())
            has_more = len(snapshots) == MAX_SCAN_PER_REQUEST
        else:
            snapshots = list(base.stream())
            candidates = []
            for snap in snapshots:
                doc = snap.to_dict() or {}
                published = _iso_text(doc.get("marketplace_published_at"))
                pair = (published, snap.id)
                if cursor_pair and not pair < tuple(cursor_pair):
                    continue
                candidates.append((pair, snap, doc))
            candidates.sort(key=lambda item: item[0], reverse=True)
            has_more = len(candidates) > MAX_SCAN_PER_REQUEST
            snapshots = [(snap, doc) for _, snap, doc in candidates[:MAX_SCAN_PER_REQUEST]]
        rows = []
        items = ([(snap, snap.to_dict() or {}) for snap in snapshots]
                 if hasattr(base, "start_after") else snapshots)
        for snap, doc in items:
            share = self._server_share_view(service, snap.id, doc)
            pair = (_iso_text(share.get("published_at")), snap.id)
            rows.append((snap.id, share, pair))
        return rows, has_more

    @staticmethod
    def _parse_cursor(raw):
        if not raw:
            return {"p": None, "g": None, "s": None, "c": None, "done": set(), "no_c": False}
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        if (not isinstance(data, dict)
                or set(data) - {"p", "g", "s", "c", "done"}
                or any(data.get(key) is not None and not (
                    isinstance(data.get(key), list) and len(data.get(key)) == 2
                    and all(isinstance(part, str) for part in data.get(key)))
                    for key in ("p", "g", "s", "c"))
                or ("done" in data and (not isinstance(data["done"], list)
                    or any(key not in {"p", "g", "s", "c"} for key in data["done"])) )):
            raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        return {"p": tuple(data["p"]) if data.get("p") else None,
                "g": tuple(data["g"]) if data.get("g") else None,
                "s": tuple(data["s"]) if data.get("s") else None,
                "c": tuple(data["c"]) if data.get("c") else None,
                "done": set(data.get("done") or []),
                # A cursor without the "c" slot was made before game content shares
                # existed (or for a search without them): it continues exactly as before.
                "no_c": "c" not in data}

    @staticmethod
    def _problem_question_type(share):
        stored = share.get("question_type")
        if isinstance(stored, str) and stored:
            return stored
        package = share.get("package") or {}
        if package.get("format") == "think-grow-problem-bundle/v1":
            return "bundle-mixed"
        problem = package.get("problem") or {}
        value = problem.get("question_type", "essay")
        return value if isinstance(value, str) and value else "essay"

    def search(self, actor, query):
        """Cursor-paginated unified search; every row carries ``cover`` (one batched read per page)."""
        result = self._search(actor, query)
        if isinstance(result, dict) and isinstance(result.get("items"), list):
            self._with_covers(result["items"])
        return result

    def _search(self, actor, query):
        """Cursor-paginated unified search.

        The cursor records the (published_at, id) watermark of the last consumed
        document per type, so publishes between pages never create gaps or
        duplicates and there is no per-type result cap.
        """
        teacher_id = self._teacher(actor)
        q = lambda key, default="": (query.get(key, [default])[0] if query.get(key) else default)
        needle = normalize_search_text(q("q"))
        kind = q("type", "all")
        if kind not in {"all", "problem", "game", "class_material", "game_content"}:
            raise IdentityError("자료 유형을 확인해 주세요.", 400, "INVALID_REQUEST")
        subject = normalize_search_text(q("subject"))
        grade = normalize_search_text(q("grade"))
        category = normalize_search_text(q("category"))
        runtime = q("runtime", "")
        bundle = q("bundle", "")
        qtype = q("qtype", "")
        ready = q("ready", "")
        if ready not in {"", "ready", "source"}:
            raise IdentityError("준비 상태 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        standard = q("standard", "").strip()
        if len(standard) > 100:
            raise IdentityError("성취기준 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        duration = q("duration", "")
        if duration not in DURATION_FILTERS:
            raise IdentityError("예상 소요 시간 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        device = q("device", "").strip()
        material = q("material", "").strip()
        if len(device) > 100 or len(material) > 100:
            raise IdentityError("기기·준비물 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        review = q("review", "")
        if review not in REVIEW_FILTERS:
            raise IdentityError("검토 상태 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        fit_filters = {"standard": standard, "duration": duration, "device": device,
                       "material": material, "review": review}
        sort = q("sort", "newest")
        if sort not in {"newest", "popular"}:
            raise IdentityError("정렬 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        try:
            page_size = int(q("page_size", str(DEFAULT_PAGE_SIZE)))
        except ValueError:
            raise IdentityError("페이지 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        page_size = min(max(page_size, 1), PAGE_SIZES[-1])
        if kind == "class_material" and sort != "popular":
            if self.class_materials is not None:
                res = self.class_materials.search(actor, query)
                items = res.get("items", [])
                return {"items": items[:page_size], "next_cursor": None, "page_size": page_size}
            return {"items": [], "next_cursor": None, "page_size": page_size}
        cursor = self._parse_cursor(q("cursor")) if sort != "popular" else None
        want_problems = kind in {"all", "problem"}
        want_games = kind in {"all", "game"}
        want_static_games = want_games and runtime in {"", "static"}
        want_server_games = want_games and runtime in {"", "server"}
        # Game content has no game/problem/classroom-fit metadata, so those filters skip it.
        want_game_content = (kind in {"all", "game_content"} and not category and not runtime
                             and not ready and not qtype and not bundle
                             and not any(fit_filters.values()))

        def game_content_matches(row, share):
            if needle and needle not in self._blob(share):
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            return True

        def problem_matches(row, share):
            blob = self._blob(share)
            if needle and needle not in blob:
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            if bundle == "single" and row["problem_count"] > 1:
                return False
            if bundle == "bundle" and row["problem_count"] <= 1:
                return False
            if qtype and row["question_type"] != qtype:
                return False
            if not self._fit_matches(row["fit"], fit_filters):
                return False
            return True

        def game_matches(row, share):
            blob = self._blob(share)
            if needle and needle not in blob:
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            if category and category not in normalize_search_text(row["category"]):
                return False
            if runtime and row["runtime"] != runtime and not (
                    row["runtime"] == "builtin" and runtime == "static"
                    and row.get("play_kind") == "browser"):
                return False
            if ready == "ready" and not row["ready_to_run"]:
                return False
            if ready == "source" and row["ready_to_run"]:
                return False
            if not self._fit_matches(row["fit"], fit_filters):
                return False
            return True

        if sort == "popular":
            material_ids = []

            def popular_accepts(row_kind, row, share):
                """Same kind and condition filters as the newest-first search above."""
                if row_kind == "problem":
                    return want_problems and problem_matches(row, share)
                if row_kind == "game":
                    if not want_games:
                        return False
                    if row.get("runtime") == "builtin":
                        if qtype or bundle or any(fit_filters.values()):
                            return False
                    elif row.get("runtime") == "server" and not want_server_games:
                        return False
                    elif row.get("runtime") == "static" and not want_static_games:
                        return False
                    return game_matches(row, share)
                if row_kind == "game_content":
                    return want_game_content and game_content_matches(row, share)
                if row_kind == "class_material":
                    if kind not in {"all", "class_material"} or self.class_materials is None:
                        return False
                    if not material_ids:
                        material_ids.append({item.get("id") for item in
                                             self.class_materials.search(actor, query).get("items", [])})
                    return row.get("id") in material_ids[0]
                return False

            return self._search_popular(actor, teacher_id, q("cursor"), page_size, popular_accepts)

        page, next_cursor = self._search_newest_page(
            actor, query, q, kind, qtype, bundle, fit_filters, page_size, teacher_id, cursor,
            want_problems, want_games, want_static_games, want_server_games, want_game_content,
            problem_matches, game_matches, game_content_matches)
        return {"items": page, "next_cursor": next_cursor, "page_size": page_size}

    def _search_newest_page(self, actor, query, q, kind, qtype, bundle, fit_filters, page_size,
                            teacher_id, cursor, want_problems, want_games, want_static_games,
                            want_server_games, want_game_content, problem_matches, game_matches,
                            game_content_matches):
        """Newest-first merge of the active streams into one page and its cursor."""
        streams = {}
        if want_problems and "p" not in cursor["done"]:
            streams["p"] = self._problem_stream(cursor["p"])
        if want_static_games and "g" not in cursor["done"]:
            streams["g"] = self._game_stream(cursor["g"])
        if want_server_games and self._server_games is not None and "s" not in cursor["done"]:
            streams["s"] = self._server_stream(cursor["s"])
        if want_game_content and not cursor["no_c"] and "c" not in cursor["done"]:
            streams["c"] = self._game_content_stream(cursor["c"])
        rows_by_type = {}
        batch_has_more = {}
        for key in streams:
            rows_by_type[key], batch_has_more[key] = streams[key]
        positions = {key: 0 for key in streams}
        scanned = {key: 0 for key in streams}
        safe_watermark = {key: cursor[key] for key in streams}
        ready_rows = {key: collections.deque() for key in streams}
        page_entries = []

        def pull(key):
            """Return the next matching row without advancing past it in the cursor."""
            if key not in streams:
                return None
            if ready_rows[key]:
                return ready_rows[key][0][0]
            while positions[key] < len(rows_by_type[key]) and scanned[key] < MAX_SCAN_PER_REQUEST:
                share_id, share, pair = rows_by_type[key][positions[key]]
                positions[key] += 1
                scanned[key] += 1
                if key == "c":
                    row = self._game_content_row(teacher_id, share_id, share)
                    if share.get("status") == "published" and game_content_matches(row, share):
                        ready_rows[key].append((row, pair))
                        return row
                    safe_watermark[key] = pair
                    continue
                row = (self._problem_row(teacher_id, share_id, share) if key == "p"
                       else self._game_row(teacher_id, share_id, share) if key == "g"
                       else self._server_game_row(teacher_id, share_id, share))
                if key == "p":
                    row["question_type"] = (row.get("question_type")
                                            or self._problem_question_type(share))
                row.update(self._payment_info(actor, row.get("type"), share_id, share,
                                              row.get("owner_id")))
                current = (self.games._share_submission_is_current(share) if key == "g"
                           else share.get("_share_current", False) if key == "s" else True)
                matches = (current and (problem_matches(row, share) if key == "p"
                           else game_matches(row, share)))
                if matches:
                    ready_rows[key].append((row, pair))
                    return row
                safe_watermark[key] = pair
            return None

        # Merge newest-first across the active streams; ID is the stable tie breaker.
        while len(page_entries) < page_size + 1:
            candidates = []
            for key in list(streams):
                row = pull(key)
                if row is not None:
                    candidates.append((row["published_at"], row["id"], key, row))
            if not candidates:
                break
            candidates.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
            winner_key = candidates[0][2]
            row, pair = ready_rows[winner_key].popleft()
            page_entries.append((winner_key, row, pair))

        has_more = len(page_entries) > page_size
        returned = page_entries[:page_size]
        page = [row for _, row, _ in returned]
        if kind == "all" and self.class_materials is not None and not cursor.get("p") and not cursor.get("g"):
            mat_res = self.class_materials.search(actor, query)
            page.extend(mat_res.get("items", []))
            page.sort(key=lambda r: r.get("published_at") or r.get("created_at") or "", reverse=True)
            page = page[:page_size]
        if (want_games and not q("cursor") and not qtype and not bundle
                and not any(fit_filters.values())):
            # Built-in games are a fixed set, listed once at the top of the first page.
            # They carry no problem or classroom-fit metadata, so those filters skip them.
            from .game_service import BUILTIN_GAMES
            library = set(self.games.builtin_library_ids(actor))
            builtin_rows = []
            for game_id in BUILTIN_GAMES:
                row = self._builtin_row(game_id, library)
                if game_matches(row, self._builtin_share(game_id)):
                    builtin_rows.append(row)
            page = builtin_rows + page
        next_cursor = None
        returned_by_type = {
            key: [(row, pair) for entry_key, row, pair in returned if entry_key == key]
            for key in streams
        }
        more_possible = has_more or any(ready_rows[key] for key in streams)
        payload, done = {}, set(cursor["done"])
        for key in ("p", "g", "s", "c"):
            if key not in streams:
                if key in cursor["done"]:
                    done.add(key)
                continue
            won = returned_by_type[key]
            if (positions[key] >= len(rows_by_type[key]) and batch_has_more[key]):
                more_possible = True
            if won:
                payload[key] = list(won[-1][1])
            elif ready_rows[key]:
                payload[key] = list(safe_watermark[key]) if safe_watermark[key] else None
            else:
                payload[key] = list(safe_watermark[key]) if safe_watermark[key] else None
                exhausted = (positions[key] >= len(rows_by_type[key])
                             and not batch_has_more[key])
                if exhausted:
                    done.add(key)
                elif batch_has_more[key]:
                    more_possible = True
        if more_possible:
            if done:
                payload["done"] = sorted(done)
            next_cursor = json.dumps(payload, ensure_ascii=False)
        return page, next_cursor
