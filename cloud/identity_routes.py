def dispatch_identity_route(self, path, *, settings, identity_provider):
    identity = identity_provider
    if path == "/api/essay/picture-catalog" and self.command in {"GET", "HEAD"}:
        from .picture_password import catalog
        self.send_json(200, catalog())
        return True
    if path == "/api/essay/session" and self.command in {"GET", "HEAD"}:
        try:
            self.send_json(200, identity().session(self.cookie_value()))
        except Exception as error:
            self.identity_error(error)
        return True
    identity_posts = {"/api/essay/register", "/api/essay/login", "/api/essay/recover",
                      "/api/essay/lesson-login", "/api/essay/picture-login", "/api/essay/picture-password",
                      "/api/essay/class-roster", "/api/essay/class-login",
                      "/api/essay/logout", "/api/essay/account",
                      "/api/essay/signup-school-preview", "/api/essay/join-requests",
                      "/api/essay/join-requests/status", "/api/essay/join-requests/withdraw",
                      "/api/essay/school-applications"}
    if self.command != "POST" or path not in identity_posts:
        return False
    if self.headers.get("Origin", "") != settings.public_origin:
        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True
    payload = self.read_json()
    if payload is None:
        return True
    if path == "/api/essay/logout":
        cookie = identity().cookie_header("", settings.mode == "cloud")
        self.send_json(200, {}, (("Set-Cookie", cookie),))
        return True
    try:
        remote_addr = self.client_address[0]
        service = identity()
        if path == "/api/essay/register":
            self.send_json(201, service.register_teacher(payload, remote_addr))
        elif path == "/api/essay/signup-school-preview":
            self.send_json(200, service.signup_school_preview(payload, remote_addr))
        elif path == "/api/essay/join-requests":
            self.send_json(202, service.submit_join_request(payload, remote_addr))
        elif path == "/api/essay/school-applications":
            self.send_json(202, service.submit_school_application(payload, remote_addr))
        elif path == "/api/essay/join-requests/status":
            self.send_json(200, service.public_join_request_status(payload, remote_addr))
        elif path == "/api/essay/join-requests/withdraw":
            self.send_json(200, service.withdraw_join_request(payload, remote_addr))
        elif path == "/api/essay/login":
            user, session = service.login(payload, self.client_address[0])
            cookie = service.cookie_header(session, settings.mode == "cloud")
            self.send_json(200, user, (("Set-Cookie", cookie),))
        elif path == "/api/essay/recover":
            self.send_json(200, service.recover_teacher(payload))
        elif path == "/api/essay/account":
            actor = service.session(self.cookie_value())
            result = service.update_account(actor, payload)
            cookie = (("Set-Cookie", service.cookie_header("", settings.mode == "cloud")),) if result.get("logged_out") else ()
            self.send_json(200, result, cookie)
        elif path == "/api/essay/lesson-login":
            user, session = service.lesson_login(payload, self.client_address[0])
            cookie = service.cookie_header(session, settings.mode == "cloud")
            self.send_json(200, user, (("Set-Cookie", cookie),))
        elif path == "/api/essay/picture-login":
            user, session = service.picture_login(payload, self.client_address[0])
            cookie = service.cookie_header(session, settings.mode == "cloud")
            self.send_json(200, user, (("Set-Cookie", cookie),))
        elif path == "/api/essay/class-roster":
            self.send_json(200, service.class_roster(payload, self.client_address[0]))
        elif path == "/api/essay/class-login":
            user, session = service.class_login(payload, self.client_address[0])
            cookie = service.cookie_header(session, settings.mode == "cloud")
            self.send_json(200, user, (("Set-Cookie", cookie),))
        elif path == "/api/essay/picture-password":
            actor = service.session(self.cookie_value())
            self.send_json(200, service.update_student_picture(actor, payload))
        return True
    except Exception as error:
        self.identity_error(error)
        return True

