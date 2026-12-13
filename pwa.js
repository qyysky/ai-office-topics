(() => {
  const install = document.getElementById('install-app');
  const dialog = document.getElementById('install-guide');
  const status = document.getElementById('app-status');
  const refresh = document.getElementById('refresh-app');
  let deferred;
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  function updateStatus() {
    const date = new Date((window.CURRENT_DATA||window.DATA)?.generated);
    const stamp = Number.isNaN(date.getTime()) ? '时间待确认' : new Intl.DateTimeFormat('zh-CN', {timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(date);
    status.textContent = `${navigator.onLine ? '数据更新于' : '离线 · 显示已保存内容'} ${stamp}（北京时间）`;
    refresh.disabled = !navigator.onLine;
    install.hidden = standalone();
  }
  addEventListener('beforeinstallprompt', event => {event.preventDefault();deferred=event;install.textContent='安装到手机';});
  addEventListener('appinstalled', () => {deferred=null;install.hidden=true;dialog.close();});
  install.addEventListener('click', async () => {
    if (deferred) {await deferred.prompt();await deferred.userChoice;deferred=null;}
    else dialog.showModal();
  });
  document.getElementById('close-install').addEventListener('click', () => dialog.close());
  refresh.addEventListener('click', () => location.reload());
  addEventListener('trackchange',updateStatus);addEventListener('online',updateStatus);addEventListener('offline',updateStatus);
  updateStatus();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(() => {
    document.getElementById('offline-note').textContent='当前浏览器未启用离线保存；仍可联网浏览。';
  });
})();
