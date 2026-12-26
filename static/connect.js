// A launcher ticket is one-use and time-limited. Keep it out of URLs sent to
// the HTTP server, the document's history entry and logs.
const message = document.getElementById('connect-message');
const ticket = location.hash.slice(1);
history.replaceState(null, '', '/connect/');
if (/^[0-9]{1,12}\.[0-9a-f]{32}\.[0-9a-f]{64}$/.test(ticket)) {
  fetch('/connect/', {method:'POST',headers:{'Content-Type':'text/plain'},body:ticket,credentials:'same-origin',cache:'no-store'})
    .then(async response => {
      if (!response.ok) throw Error();
      const data=await response.json();
      if (!/^[A-Za-z0-9_-]{43}$/.test(data.requestKey)) throw Error();
      sessionStorage.setItem('tensora.local-session.v1',data.requestKey);
      location.replace('/welcome/');
    }).catch(() => {
      message.textContent = '로컬 연결을 승인할 수 없습니다. 시작 파일로 다시 열어 주세요. / Reopen Studio using its launcher.';
    });
}
