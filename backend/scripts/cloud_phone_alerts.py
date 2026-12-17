"""Cloud watcher. State branch contains only dates and opaque event fingerprints."""
import base64
import hmac
import html
import json
import os
import time
from datetime import date, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from telegram_call_ranking_report import _request_json, api_base, login, now_vn, fmt_num

WATCH = (46, 361, 71, 120, 426, 486, 98)
START = datetime(2026, 12, 17, 18, 3)
BRANCH = 'landsoft-alert-state'


def state_api(data=None):
    url = 'https://api.github.com/repos/' + os.environ['GITHUB_REPOSITORY'] + '/contents/checkpoint.json'
    if data is None:
        url += '?ref=' + BRANCH
    req = Request(url, data=json.dumps(data).encode() if data else None,
                  headers={'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
                           'Content-Type': 'application/json'}, method='PUT' if data else 'GET')
    with urlopen(req, timeout=30) as resp:
        return json.load(resp)


def save(state, sha):
    result = state_api(dict(branch=BRANCH, sha=sha, message='Update alert checkpoint',
                            content=base64.b64encode(json.dumps(state).encode()).decode()))
    return result['content']['sha']


def fetch(token, day):
    params = urlencode(dict(employee_ids=','.join(map(str, WATCH)), from_date=day,
                            to_date=day, limit=500))
    raw = _request_json(api_base() + '/call-logs?' + params, {'Authorization': 'Bearer ' + token})
    if raw['total'] > 500:
        raise RuntimeError('Daily log limit exceeded')
    rows = raw['items']
    if any(r['employee_id'] not in WATCH or datetime.fromisoformat(r['called_at']).date() != day for r in rows):
        raise RuntimeError('Unexpected log scope')
    return sorted(rows, key=lambda r: (r['called_at'], r['log_id']))


def message(r):
    def field(key):
        return html.escape(fmt_num(r.get(key)) or '—')
    when = datetime.fromisoformat(r['called_at'])
    return (f"📞 <b>Landsoft · Mở số điện thoại chủ nhà</b>\n"
            f"🕒 {when:%H:%M:%S · %d/%m/%Y}\n"
            f"👤 {field('employee_code')} · {field('employee_name')}\n"
            f"🏠 {field('address')} · {field('district_name')}\n"
            f"📐 {field('width')} x {field('length')} m\n"
            f"💰 {field('price')} tỷ\n☎️ {field('owner_phone')}")


def telegram(method, **params):
    url = 'https://api.telegram.org/bot' + os.environ['TELEGRAM_BOT_TOKEN'] + '/' + method
    result = _request_json(url, body=params, timeout=25)
    if not result.get('ok'):
        raise RuntimeError('Telegram rejected request')
    return result['result']


def scan():
    for name in ('REPORT_LOGIN_USER','REPORT_LOGIN_PASSWORD','TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','GH_TOKEN'):
        if not os.environ.get(name, '').strip():
            raise RuntimeError('Missing ' + name)
    item = state_api()
    sha = item['sha']
    state = json.loads(base64.b64decode(item['content']))
    today = now_vn().date()
    day = max(START.date(), date.fromisoformat(state['checked']) - timedelta(days=1))
    chat = os.environ['TELEGRAM_CHAT_ID'].strip()
    if not state.get('ready'):
        telegram('getChat', chat_id=chat)
        state['ready'] = True
        sha = save(state, sha)
        print('Telegram destination and checkpoint verified')
    token = login()
    while day <= today:
        key = str(day)
        for r in fetch(token, day):
            if datetime.fromisoformat(r['called_at']) < START:
                continue
            mark = hmac.digest(os.environ['TELEGRAM_BOT_TOKEN'].encode(), str(r['log_id']).encode(), 'sha256')[:16].hex()
            if mark in state['seen'].get(key, []):
                continue
            sent = telegram('sendMessage', chat_id=chat, text=message(r), parse_mode='HTML',
                            disable_web_page_preview=True)
            if not sent.get('message_id'):
                raise RuntimeError('Missing Telegram confirmation')
            state['seen'].setdefault(key, []).append(mark)
            sha = save(state, sha)
            time.sleep(1)
        if key > state['checked']:
            state['checked'] = key
            state['seen'] = {k:v for k,v in state['seen'].items() if date.fromisoformat(k) >= day - timedelta(days=1)}
            sha = save(state, sha)
        day += timedelta(days=1)
    print('Landsoft scan complete')


if __name__ == '__main__':
    for attempt in range(3):
        try:
            scan()
            break
        except Exception as exc:
            print('Scan failed:', type(exc).__name__, exc.code if isinstance(exc, HTTPError) else '', flush=True)
            if attempt == 2:
                raise SystemExit(1)
            time.sleep(15 * (attempt + 1))
