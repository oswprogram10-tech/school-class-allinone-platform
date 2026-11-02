# Windows 게임 릴리스 서명

2026-11-02 사용자가 새 Windows 보호 키 생성과 기존 공개키를 보존한 새 공개키 추가를 승인했다.

- 키 ID: `thinkgrow-game-release-2026-11-02`.
- 공개키: `3f2c61bed5d3b7f893c3f00408341a6180ad64169095c75520364deb40f18593`.
- 보호 컨테이너: `C:/Users/oswtv/AppData/Local/ThinkGrow/Signing/game-release-2026-11-02.dpapi.json`.
- 개인키는 Windows current-user DPAPI로 암호화하여 저장소 밖에 보관했다. 암호문과 공개 메타데이터만 디스크에 기록하며 서명할 때 해당 계정의 프로세스 메모리로 해독한다. 키 파일 또는 Windows 프로필을 잃으면 이 서명 수단을 그대로 복구할 수 있다고 보장하지 않는다. 다른 PC용 암호화 내보내기/복구 기능은 아직 없다.
- `서버/game_crypto.py`는 기존 프로젝트 공개키를 보존하고 새 게임 릴리스 공개키를 추가한다. 프로젝트 공개키 자체나 기존 서명을 폐기하지 않는다. 새 앱/호스트 배포물에 이 공개키가 포함되어야 새 서명을 검증할 수 있다.

`python scripts/sign_game_release_windows.py --key-file <보호 컨테이너 경로> --sign <G1 릴리스 폴더>`로 서명한다. 실행 전 스키마·아카이브·파일·content digest를 검사하고 manifest의 key ID와 등록된 공개키가 일치해야 서명한다. 기존 키 컨테이너와 `package.sig`는 덮어쓰지 않는다. 서명 후에도 기존 verifier로 서명을 확인한다.

현재 `artifacts/eduworld-resource-packs/v1.0.0`의 61팩 후보는 서명 검증을 통과했다. payload content digest는 `c2b3b93bdb066ed25f2687596f6c19c389c64e24ef0fdb5ee36bbf7c229c15cc`, package digest는 `e4292076236dc358c18c096a534b49a709fcadad2c3a477d498b095f89aa6c7c`다. 이 후보의 서명은 배포자의 내용 확인 수단이며 Cloud 실행 지원 검증을 뜻하지 않는다. 자원 전용 후보의 Cloud/classroom mode는 계속 unverified이고 활성화하지 않았다.

선행 비교: pywin32의 `win32crypt`는 Windows DPAPI 바인딩이며 별도 바이너리 의존성이 필요하다. 새 의존성 설치 없이 표준 라이브러리 ctypes로 공식 `CryptProtectData`/`CryptUnprotectData`를 호출한다. pywin32 코드는 복사하지 않았다. DPAPI API는 Windows 전용이며 `CRYPTPROTECT_LOCAL_MACHINE`은 사용하지 않는다. 결과 메모리는 공식 지침에 따라 `LocalFree`로 해제한다. Windows에서 암호화 왕복/손상 거절, 키 불변/공개키 대조, 신뢰키·기존 서명 보존 검사 3개가 통과했다.

공식 자료: https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata , https://learn.microsoft.com/en-us/windows/win32/seccrypto/example-c-program-using-cryptprotectdata . 비교한 프로젝트: https://github.com/mhammond/pywin32 (해당 기능의 API 문서 https://mhammond.github.io/pywin32/win32crypt.html ). pywin32는 유지보수 중인 오픈소스 프로젝트이며 README의 PSF-2.0 표기와 구성요소별 라이선스 혼재 안내를 확인했다(https://github.com/mhammond/pywin32/blob/main/README.md). 이번 구현은 공식 API 시그니처를 바탕으로 별도로 작성했으며 pywin32 의존성/코드는 포함하지 않았다.
