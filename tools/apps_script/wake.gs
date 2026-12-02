/**
 * seed 깨우기 — GitHub 예약이 늦거나 빠질 때, 구글이 정시에 guard 를 손 실행(workflow_dispatch)으로 깨운다.
 * guard 가 '빠진 일'을 판단해서 다시 걸기 때문에 여기서는 guard.yml 만 부른다. 주문·돈과 무관.
 *
 * 토큰은 이 코드에 쓰지 않는다. Apps Script ▸ 프로젝트 설정 ▸ 스크립트 속성에 GITHUB_TOKEN 으로만 둔다.
 */
var OWNER = 'seedling-lab';
var REPO = 'seed';
var WORKFLOW = 'guard.yml';
var REF = 'main';
// 한국 시각. guard 의 판단 창(국내 수집 21:25~, 준비 23:30~, 미국 06:30~, 합본 평일 07:48~·토 08:14~, 발송 08:39~)에 맞춤
var SLOTS = ['21:30', '21:55', '22:45', '23:35', '23:50', '00:50', '06:30', '06:50', '07:50', '08:15', '08:45', '09:30'];
var WINDOW_MIN = 15; // 시각이 지난 뒤 이 분 안에 깨운다(트리거가 몇 분 늦어도 한 번은 잡힘)

function kstNow_() {
  var t = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyy-MM-dd HH:mm').split(' ');
  var hm = t[1].split(':');
  return { day: t[0], min: parseInt(hm[0], 10) * 60 + parseInt(hm[1], 10), text: t[1] };
}

function dispatch_(dry) {
  var token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) { throw new Error('스크립트 속성에 GITHUB_TOKEN 이 없습니다'); }
  var url = 'https://api.github.com/repos/' + OWNER + '/' + REPO + '/actions/workflows/' + WORKFLOW + '/dispatches';
  var res = UrlFetchApp.fetch(url, {
    method: 'post',
    contentType: 'application/json',
    headers: {
      Authorization: 'Bearer ' + token,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'seed-wake'
    },
    payload: JSON.stringify({ ref: REF, inputs: { dry: dry ? 'true' : 'false' } }),
    muteHttpExceptions: true
  });
  return res.getResponseCode(); // 성공 = 204
}

/** 10분마다 도는 함수: 깨울 시각이면 guard 를 부른다 */
function tick() {
  var now = kstNow_();
  var props = PropertiesService.getScriptProperties();
  for (var i = 0; i < SLOTS.length; i++) {
    var s = SLOTS[i].split(':');
    var at = parseInt(s[0], 10) * 60 + parseInt(s[1], 10);
    var diff = now.min - at;
    if (diff < 0 || diff >= WINDOW_MIN) { continue; }
    var key = 'done_' + now.day + '_' + SLOTS[i];
    if (props.getProperty(key)) { continue; }
    var code = dispatch_(false);
    props.setProperty(key, String(code));
    Logger.log(now.day + ' ' + SLOTS[i] + ' guard 깨움 → ' + code);
    if (code !== 204) { alert_('guard 깨우기 실패(' + code + ') ' + now.day + ' ' + SLOTS[i]); }
  }
  cleanup_(props, now.day);
}

/** 옛 기록 지우기(오늘 것만 남김) */
function cleanup_(props, day) {
  var all = props.getProperties();
  for (var k in all) {
    if (k.indexOf('done_') === 0 && k.indexOf('done_' + day) !== 0) { props.deleteProperty(k); }
  }
}

function alert_(msg) {
  try { MailApp.sendEmail(Session.getActiveUser().getEmail(), '[seed] ' + msg, msg); } catch (e) { Logger.log(msg); }
}

/** 처음 한 번 실행: 10분마다 tick 이 돌게 예약 */
function setup() {
  var ts = ScriptApp.getProjectTriggers();
  for (var i = 0; i < ts.length; i++) { ScriptApp.deleteTrigger(ts[i]); }
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(10).create();
  Logger.log('예약 완료: 10분마다 tick');
}

/** 연결 시험: guard 를 '판단만(dry)'으로 한 번 부른다. 204 면 성공 */
function test() {
  Logger.log('결과 코드: ' + dispatch_(true));
}
