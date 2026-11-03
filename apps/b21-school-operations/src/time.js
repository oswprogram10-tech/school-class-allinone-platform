// B21은 날짜를 '한국 시간의 달력 날짜'로 저장한다. 서버가 실행되는 UTC
// 시간대와 무관하게 오늘/이번 달을 계산하기 위해 Intl을 사용한다.
export const SEOUL_TIME_ZONE = 'Asia/Seoul';

const dateFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: SEOUL_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit'
});

const partsFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: SEOUL_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23'
});

export function kstToday(now = new Date()) {
  // en-CA는 YYYY-MM-DD 형식을 돌려준다.
  return dateFormatter.format(now);
}

export function kstMonth(now = new Date()) {
  return kstToday(now).slice(0, 7);
}

export function kstParts(now = new Date()) {
  const parts = Object.fromEntries(
    partsFormatter.formatToParts(now).map(part => [part.type, part.value])
  );
  return {
    date: `${parts.year}-${parts.month}-${parts.day}`,
    time: `${parts.hour}:${parts.minute}`
  };
}

export function pad2(value) {
  return String(value).padStart(2, '0');
}

export function shiftMonth(month, delta) {
  const [year, monthNumber] = month.split('-').map(Number);
  const shifted = new Date(Date.UTC(year, monthNumber - 1 + delta, 1));
  return `${shifted.getUTCFullYear()}-${pad2(shifted.getUTCMonth() + 1)}`;
}

export function daysInMonth(month) {
  const [year, monthNumber] = month.split('-').map(Number);
  return new Date(Date.UTC(year, monthNumber, 0)).getUTCDate();
}

export function firstWeekdayOfMonth(month) {
  const [year, monthNumber] = month.split('-').map(Number);
  return new Date(Date.UTC(year, monthNumber - 1, 1)).getUTCDay();
}
