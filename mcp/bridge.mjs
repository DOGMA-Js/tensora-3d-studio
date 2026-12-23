import { randomBytes } from 'node:crypto';
import { request } from 'node:http';

// 프로세스마다 값이 달라집니다. 파일과 MCP 응답에는 식별값을 넣지 않습니다.
const actions = new Set(['request', 'status', 'view', 'submit', 'disconnect', 'edit']);
const invalidReply = 'Invalid response from TENSORA 3D Studio.';
const unavailable = 'Start TENSORA 3D Studio on this computer and retry.';

export function openBridge(send = request) {
  const key = randomBytes(32).toString('hex');
  const port = Number(process.env.GNM_STUDIO_PORT || '18462');
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid Studio port');
  return async function post(action, args, signal) {
    if (!actions.has(action)) throw new Error('Unknown review action.');
    const data = Buffer.from(JSON.stringify(args), 'utf8');
    const maxBytes = action === 'view' ? 8 * 1024 * 1024 : 65536;
    const timeout = AbortSignal.timeout(action === 'disconnect' ? 1200 : action === 'edit' ? 60000 : 10000);
    const reply = await new Promise((resolve, reject) => {
      // Node의 기본 프록시와 쿠키를 사용하지 않으며 리디렉션도 따라가지 않습니다.
      const req = send({
        hostname: '127.0.0.1', port, method: 'POST', agent: false,
        path: '/bridge/' + action,
        signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
        headers: {
          'X-GNM-Client': key,
          'Content-Type': 'application/json',
          'Content-Length': data.length,
        },
      }, async res => {
        try {
          const chunks = [];
          let size = 0;
          for await (const chunk of res) {
            size += chunk.length;
            if (size > maxBytes) throw new Error();
            chunks.push(chunk);
          }
          const json = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if (JSON.stringify(json).toLowerCase().includes(key)) throw new Error();
          resolve({ status: res.statusCode, json });
        } catch {
          reject(new Error(invalidReply));
        }
      });
      req.on('error', () => reject(new Error(unavailable)));
      req.end(data);
    }).catch(error => {
      // 원래 네트워크 예외에는 요청 헤더나 호스트 환경 정보가 포함될 수 있습니다.
      throw new Error(error.message === invalidReply ? invalidReply : unavailable);
    });
    if (reply.status >= 200 && reply.status < 300) return reply.json;
    const message = reply.json?.error;
    throw new Error(typeof message === 'string' && message.length <= 500 ? message : invalidReply);
  };
}
