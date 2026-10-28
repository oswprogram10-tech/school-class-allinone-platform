import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { createStateStore } from './state-store.js';

/**
 * 개발 모드 전용 JSON 파일 저장소. 운영 데이터베이스가 아니며, 여러 서버
 * 프로세스가 동시에 쓰는 환경을 지원하지 않는다. 파일 경로는 .gitignore에
 * 포함된 var/ 아래가 기본이다.
 */
export async function createDevFileStore(file) {
  await mkdir(path.dirname(file), { recursive: true });

  let initial = null;
  try {
    initial = JSON.parse(await readFile(file, 'utf8'));
  } catch (error) {
    if (error.code !== 'ENOENT') {
      throw new Error(`개발용 데이터 파일을 읽지 못했습니다: ${file}`);
    }
  }

  const persist = async draft => {
    const temporary = `${file}.tmp`;
    await writeFile(temporary, JSON.stringify(draft, null, 2), 'utf8');
    await rename(temporary, file);
  };

  return createStateStore({ initial, persist, mode: 'development-file' });
}
