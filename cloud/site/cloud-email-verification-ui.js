'use strict';
(() => {
  function link() {
    return el('a', '이메일 인증 메일 보내기 / 재전송', {
      href: '/email-verification.html', target: '_blank', rel: 'noopener noreferrer', className: 'button'
    });
  }
  function panel(parent) {
    const box = card(parent, '내 이메일 인증');
    box.append(el('p', '본인 이메일로 인증 메일을 보내거나 인증 완료 여부를 확인합니다. 새 창에서 계정을 확인하며 현재 로그인은 유지됩니다.'), link());
  }
  const auth = document.getElementById('auth');
  if (auth && !document.getElementById('email-verification-link')) {
    const entry = el('p'); entry.id = 'email-verification-link'; entry.append(link());
    const target = auth.querySelector?.('.login-panel-inner') || auth;
    target.append(entry);
  }
  const previousRecords = recordsView;
  recordsView = async function(parent) { panel(parent); return previousRecords(parent); };
  const previousOnboarding = onboardingView;
  onboardingView = async function(parent) { panel(parent); return previousOnboarding(parent); };
})();
