/**
 * 작업기록 '작업목록' 시트 자동 갱신 (사용자 구글 계정의 Apps Script 에서 실행)
 *
 * 내 드라이브 > 작업기록 > 연도 > "날짜 (작업 제목)" 폴더 이름과 그 안의 단계 폴더
 * (1_요청·2_결과·3_검증·4_결정)에 들어 있는 01_ 파일을 읽어 00_안내/작업목록 시트를 다시 만든다.
 * 시트는 손으로 고치지 않는다(비고 칸만 예외: 폴더 링크가 같으면 이어 둔다).
 * 처음 한 번 setup() 을 실행하면 1시간마다 updateList() 가 돈다.
 */
const ROOT_NAME = '작업기록';
const GUIDE_NAME = '00_안내';
const SHEET_NAME = '작업목록';
const HEAD = ['날짜', '작업 제목', '상태', '폴더 링크', '비고'];
// 단계 폴더 이름의 앞부분 → 그 단계의 01_ 파일이 있으면 도달한 상태
const STAGES = [
  ['1_요청', '요청'],
  ['2_결과', '결과 도착'],
  ['3_검증', '검증됨'],
  ['4_결정', '완료'],
];

function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'updateList') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('updateList').timeBased().everyHours(1).create();
  updateList();
}

function updateList() {
  const root = one_(DriveApp.getRootFolder().getFoldersByName(ROOT_NAME), ROOT_NAME);
  const guide = one_(root.getFoldersByName(GUIDE_NAME), GUIDE_NAME);
  const file = one_(guide.getFilesByName(SHEET_NAME), SHEET_NAME);
  const sheet = SpreadsheetApp.openById(file.getId()).getSheets()[0];

  const notes = {};
  const last = sheet.getLastRow();
  if (last > 1) {
    sheet.getRange(2, 1, last - 1, HEAD.length).getValues().forEach(function (r) {
      if (r[3]) notes[r[3]] = r[4];
    });
  }

  const rows = [];
  const years = root.getFolders();
  while (years.hasNext()) {
    const y = years.next();
    if (!/^\d{4}$/.test(y.getName())) continue;
    const jobs = y.getFolders();
    while (jobs.hasNext()) rows.push(row_(jobs.next(), notes));
  }
  rows.sort(function (a, b) { return a[0] < b[0] ? 1 : a[0] > b[0] ? -1 : 0; });

  sheet.getRange(1, 1, 1, HEAD.length).setValues([HEAD]);
  if (last > 1) sheet.getRange(2, 1, last - 1, HEAD.length).clearContent();
  if (rows.length) sheet.getRange(2, 1, rows.length, HEAD.length).setValues(rows);
}

function row_(job, notes) {
  const name = job.getName();
  const url = job.getUrl();
  const note = notes[url] || '';
  const m = name.match(/^(\d{4}-\d{2}-\d{2}) \((.+)\)$/);
  if (!m) return ['', name, '이름 확인', url, note];

  let level = 0;
  const subs = job.getFolders();
  while (subs.hasNext()) {
    const sub = subs.next();
    for (let i = 0; i < STAGES.length; i++) {
      if (sub.getName().indexOf(STAGES[i][0]) === 0 && has01_(sub)) {
        level = Math.max(level, i + 1);
      }
    }
  }
  const status = level ? STAGES[level - 1][1] : '폴더만 있음';
  return [m[1], m[2], status, url, note];
}

function has01_(folder) {
  const files = folder.getFiles();
  while (files.hasNext()) {
    if (files.next().getName().indexOf('01_') === 0) return true;
  }
  return false;
}

function one_(it, name) {
  if (!it.hasNext()) throw new Error('찾을 수 없음: ' + name);
  return it.next();
}
