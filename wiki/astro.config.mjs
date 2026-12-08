import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

export default defineConfig({
  base: '/wiki',
  trailingSlash: 'always',
  integrations: [
    starlight({
      title: '생각쑥쑥 기능 안내',
      defaultLocale: 'root',
      locales: {
        root: { label: '한국어', lang: 'ko' },
      },
      customCss: ['./src/styles/custom.css'],
      sidebar: [
        { label: '처음 시작하기', items: [{ autogenerate: { directory: 'start' } }] },
        {
          label: '교사',
          items: [
            { label: '교사 화면 둘러보기', link: '/teacher/' },
            { label: '수업', items: [{ autogenerate: { directory: 'teacher/lessons' } }] },
            { label: '과제·평가', items: [{ autogenerate: { directory: 'teacher/assignments' } }] },
            { label: '수업 자료', items: [{ autogenerate: { directory: 'teacher/materials' } }] },
            { label: '우리 반', items: [{ autogenerate: { directory: 'teacher/my-class' } }] },
            { label: '기록·분석', items: [{ autogenerate: { directory: 'teacher/records' } }] },
            { label: '설정', items: [{ autogenerate: { directory: 'teacher/settings' } }] },
          ],
        },
        { label: '학생', items: [{ autogenerate: { directory: 'student' } }] },
        { label: '보호자', items: [{ autogenerate: { directory: 'guardian' } }] },
        { label: '학교 관리자', items: [{ autogenerate: { directory: 'school-admin' } }] },
        { label: '알아 두기', items: [{ autogenerate: { directory: 'about' } }] },
        { label: '자주 묻는 것', link: '/faq/' },
        { label: '낱말 풀이', link: '/glossary/' },
      ],
    }),
  ],
});
