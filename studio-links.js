'use strict';

// Used by the local workspace and the optional Chrome toolbar button.
var CounterframeStudio = {
  overviewURL: 'https://studio.youtube.com/?csr=analytics',
  channelId(input) {
    const value = typeof input === 'string' ? input.trim() : '';
    if (/^UC[A-Za-z0-9_-]{22}$/.test(value)) return value;
    if (!value) return '';
    try {
      const address = value.startsWith('/channel/') ? 'https://www.youtube.com' + value :
        value.includes('://') ? value : 'https://' + value;
      const url = new URL(address);
      if (url.protocol !== 'https:' || url.username || url.password || url.port || !['youtube.com','www.youtube.com','studio.youtube.com','m.youtube.com'].includes(url.hostname)) return '';
      return url.pathname.match(/^\/channel\/(UC[A-Za-z0-9_-]{22})(?:\/|$)/)?.[1] || '';
    } catch { return ''; }
  },
  isCounterURL(raw, channel) {
    if (!/^UC[A-Za-z0-9_-]{22}$/.test(channel)) return false;
    try {
      const url = new URL(raw);
      return url.origin === 'https://studio.youtube.com' &&
        [`/channel/${channel}/analytics/tab-overview/period-default/explore`,
         `/channel/${channel}/analytics/hub_overview/explore`].includes(url.pathname) &&
        url.searchParams.get('entity_type') === 'CHANNEL' &&
        url.searchParams.get('entity_id') === channel && url.searchParams.get('explore_type') === 'SUBSCRIBERS';
    } catch { return false; }
  },
  counterURL(channel) {
    if (!/^UC[A-Za-z0-9_-]{22}$/.test(channel)) return CounterframeStudio.overviewURL;
    const url = new URL('/channel/' + channel + '/analytics/tab-overview/period-default/explore', CounterframeStudio.overviewURL);
    url.search = new URLSearchParams({entity_type:'CHANNEL',entity_id:channel,time_period:'4_weeks',explore_type:'SUBSCRIBERS'});
    return url.href;
  }
};
