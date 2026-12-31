// Public release metadata only. No activation, device or model credentials.
// site/build.mjs injects both verified release digests. Source previews stay disabled.
const downloads = [
  {
    "platform": "mac",
    "file": "Uni-Astra-0.9.6-Mac-arm64.dmg",
    "bytes": 137225728,
    "sha": "24ba9741fc7e0492a4d1ea4fd6c913e679cd7b30fbdae4423ef40d02c0198761"
  },
  {
    "platform": "win",
    "file": "Uni-Astra-0.9.6-Windows-x64.zip",
    "bytes": 162171575,
    "sha": "cecb6b770745cb9ca0dbb27c21c8dd022c58fa37c301bd8323b5b5a366383ff7"
  }
];
const available = [];
for (const item of downloads) {
  const version = /^Uni-Astra-(\d+\.\d+\.\d+)-/.exec(item.file)?.[1];
  const suffix = { mac: 'Mac-arm64.dmg', win: 'Windows-x64.zip' }[item.platform];
  if (!version || !suffix || item.file !== 'Uni-Astra-' + version + '-' + suffix ||
      !Number.isSafeInteger(item.bytes) || item.bytes < 1 || !/^[a-f0-9]{64}$/.test(item.sha)) continue;
  const button = document.querySelector('[data-download="' + item.platform + '"]');
  available.push(item);
  const label = button.querySelector('[data-label]');
  label.textContent = '下载';
  const details = button.querySelector('[data-detail]');
  details.textContent += ' · '+Math.round(item.bytes / 1000000)+' MB';
  button.disabled = false;
  button.addEventListener('click',()=>{
    const target = 'https://ensureok.ai/uni-downloads/' + version + '/' + item.file;
    window.location.assign(target);
    document.getElementById('download-status').textContent='正在请求 '+ item.file +'。若下载未开始，请稍后重试。';
  });
  const entry=document.createElement('p');
  const name = document.createElement('b');
  name.textContent=item.platform==='mac'?'macOS':'Windows';
  const hash=document.createElement('code');
  hash.textContent=item.sha;
  entry.append(name,hash);
  document.getElementById('checksums').append(entry);
}

// Group invitations are fragment-only. Keep them out of history, storage, analytics and form fields.
(() => {
  const box = document.getElementById('group-entry');
  const copy = document.getElementById('copy-join');
  const status = document.getElementById('join-status');
  const message = document.getElementById('download-status');
  const regular = message.textContent;
  let current = '';
  function receive() {
    if (!location.hash.startsWith('#join=')) return;
    const value = location.hash.slice(6);
    history.replaceState(null, '', location.pathname + '#download');
    current = /^UNI-G2\.[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.[\w-]{43}$/.test(value) ? value : '';
    box.hidden = false;
    copy.disabled = !current;
    status.textContent = current ? '这是旧版组织链接。首次登录请向负责人索取 20 位邀请码。' : '链接不完整，请让负责人重新发送组织链接。';
    // The site may still be serving an earlier channel. Do not offer incompatible installers to invitees.
    let supported = 0;
    for (const item of available) {
      const platform = document.querySelector('[data-download="' + item.platform + '"]');
      const match = /^Uni-Astra-(\d+)\.(\d+)\.(\d+)-/.exec(item.file);
      platform.disabled = !match || (+match[1] === 0 && +match[2] < 6);
      platform.querySelector('[data-label]').textContent = platform.disabled ? '不兼容' : '下载';
      if (!platform.disabled) supported++;
    }
    message.textContent = supported ? regular : '当前安装包不支持组织链接。请向负责人索取 20 位邀请码。';
    document.getElementById('download').scrollIntoView({behavior:'instant'});
  }
  copy.addEventListener('click', async () => {
    if (!current) return;
    const code = current;
    try {
      await navigator.clipboard.writeText(code);
      if (current === code) status.textContent = '已复制旧版入组码。仅限已激活设备在「团队」内使用。';
    } catch {
      if (current === code) status.textContent = '复制失败。已激活设备可在「团队」内粘贴完整链接。';
    }
  });
  window.addEventListener('hashchange', receive);
  receive();
})();
