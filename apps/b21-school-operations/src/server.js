import { createServer } from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from './config.js';
import { createRuntime } from './runtime.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const appRoot = path.resolve(here, '..');

async function main() {
  const config = loadConfig();
  const runtime = await createRuntime({ config, appRoot });
  const { auth, store, app } = runtime;

  const server = createServer(app);
  server.listen(config.port, config.host, () => {
    console.log(`[b21] 환경=${config.environment} 인증=${auth.mode} 저장소=${store.mode} 주소=http://${config.host}:${config.port}`);

    if (auth.mode === 'development') {
      console.log('[b21] 개발용 합성 계정: ' + auth.accounts.map(account => account.id).join(', '));
    }
    if (runtime.seededDelegatedStaff.length) {
      console.log('[b21] 개발용 합성 열람 위임: ' + runtime.seededDelegatedStaff.join(', '));
    }

    if (auth.mode !== 'development' || store.mode !== 'development-file') {
      console.warn(`[b21] 보호 기능 비활성(503): 인증=${auth.mode}, 저장소=${store.mode}. /api/session 과 일정·급식 API는 데이터 조회·변경을 허용하지 않습니다.`);
      if (config.production) {
        console.warn('[b21] 운영 인증·저장소가 아직 연결되지 않았습니다. 개발용 플래그는 운영에서 무시됩니다.');
      } else {
        console.warn('[b21] 로컬 개발이 필요하면 B21_ENV=development, B21_DEV_AUTH=1, B21_DEV_STORAGE=file 을 명시하세요.');
      }
    }
  });

  const shutdown = () => {
    server.close(() => process.exit(0));
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

main().catch(error => {
  console.error(`[b21] 서버를 시작하지 못했습니다: ${error.message}`);
  process.exit(1);
});
