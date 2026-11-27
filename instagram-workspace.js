'use strict';

const CounterframeInstagram = {
  mount({el, say, locale, api, fetchSource}) {
    const form = el('igForm'), provider = el('igProvider'), token = el('igToken');
    const accountId = el('igAccountId'), disconnect = el('igDisconnect');
    let revision = '', busy = false;
    const problems = {
      invalid_token:'權杖已失效，請重新連接。',
      permission:'請確認權杖權限及 Instagram 專業帳號 ID。',
      rate_limited:'Meta 已限制查詢頻率，稍後會自動重試。',
      upstream:'暫時無法連到 Meta，稍後會自動重試。',
      invalid_response:'Meta 尚未回傳完整的追蹤人數。'
    };
    provider.onchange = () => {
      const needed = provider.value === 'facebook';
      accountId.disabled = el('igIdRow').hidden = !needed;
      accountId.required = needed;
      say('igPermission', needed ? '使用具備 instagram_basic、pages_read_engagement 的 Facebook 權杖。' :
        '使用具備 instagram_business_basic 的 Instagram 權杖。');
    };
    async function connect(remove) {
      if (!revision || busy) return;
      busy = el('igFields').disabled = disconnect.disabled = true;
      say('igError','');
      try {
        const body = remove ? {} : {
          provider:provider.value, accountId:accountId.disabled ? '' : accountId.value.trim(), token:token.value.trim()
        };
        await api('instagram/' + (remove ? 'disconnect' : 'connect'), body, revision);
        token.value = '';
      } catch (error) { say('igError',error.message,'error'); }
      finally {
        busy = false;
        await fetchSource().catch(() => {});
      }
    }
    form.onsubmit = event => { event.preventDefault(); connect(false); };
    disconnect.onclick = () => connect(true);
    provider.onchange();
    return {
      get pending() { return busy; },
      render(ig, offline) {
        revision = ig?.revision || '';
        const status = ig?.status, live = status === 'live';
        const authError = ['invalid_token','permission'].includes(ig?.code);
        const connected = Boolean(status && status !== 'disconnected');
        form.hidden = connected && !authError;
        disconnect.hidden = !connected;
        el('igFields').disabled = disconnect.disabled = busy || !revision;
        const account = el('igAccount');
        account.hidden = !ig?.username;
        account.textContent = ig?.username ? '@' + ig.username : '';
        const issue = problems[ig?.code];
        const message = offline ? '本機服務未連線' : issue || ({
          disconnected:'尚未連接 Instagram', connecting:'正在向 Meta 讀取追蹤人數…',
          live:'已連接 Instagram', stale:'正在等候 Meta 更新讀數。'
        }[status] || '正在連接本機服務…');
        say('igStatus',message, issue || offline ? 'error' : '');
        say('previewEmpty',message);
        say('previewBadge',live ? 'Instagram 追蹤人數' : offline ? '離線' : '等候讀數',live ? 'live' : '');
        return ig?.updatedAt ? locale.text('上次成功查詢') + ' ' + new Date(ig.updatedAt * 1000).toLocaleTimeString(locale.locale) : '';
      }
    };
  }
};
