const API = 'https://open.tiktokapis.com/v2';
export const CHUNK_SIZE = 32 * 1024 * 1024;
export const PRIVACY = ['SELF_ONLY', 'MUTUAL_FOLLOW_FRIENDS', 'FOLLOWER_OF_CREATOR', 'PUBLIC_TO_EVERYONE'];
const headers = {'Cache-Control': 'no-store', 'Content-Type': 'application/json; charset=utf-8'};
function reply(body: unknown, status = 200) { return new Response(JSON.stringify(body), {status, headers}); }
export function validUploadURL(raw: string) {
  try { const u = new URL(raw); return u.protocol === 'https:' && !u.username && !u.password && (!u.port || u.port === '443') && (u.hostname === 'tiktokapis.com' || u.hostname.endsWith('.tiktokapis.com')) && u.pathname.startsWith('/video/'); } catch { return false; }
}
export function chunkPlan(size: number) {
  if (!Number.isSafeInteger(size) || size <= 0 || size > 4_000_000_000) throw new Error('Выберите непустое видео размером до 4 ГБ.');
  const chunkSize = Math.min(CHUNK_SIZE, size);
  return {chunkSize, count: Math.floor(size / chunkSize)};
}
async function post(token: string, endpoint: string, body: unknown) {
  const r = await fetch(API + endpoint, {method: 'POST', headers: {'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json; charset=UTF-8'}, body: JSON.stringify(body), redirect: 'error', signal: AbortSignal.timeout(90000)});
  const payload = await r.json() as {data?: any; error?: {code?: string; message?: string}};
  if (!r.ok || payload.error?.code !== 'ok') throw new Error(`TikTok: ${payload.error?.code || r.status}${payload.error?.message ? ` — ${payload.error.message}` : ''}`);
  return payload.data || {};
}
export async function handleTikTok(request: Request) {
  try {
    const origin = request.headers.get('origin');
    if (origin && origin !== new URL(request.url).origin) return reply({error:'Запрос должен исходить с этого сайта.'}, 403);
    const action = new URL(request.url).searchParams.get('action');
    if (action === 'chunk') {
      const url = request.headers.get('x-upload-url') || '';
      if (!validUploadURL(url)) return reply({error:'Недопустимый адрес загрузки TikTok.'}, 400);
      const range = request.headers.get('content-range') || '';
      const match = /^bytes (\d+)-(\d+)\/(\d+)$/.exec(range);
      if (!match) return reply({error:'Некорректный диапазон файла.'}, 400);
      const [start, end, size] = match.slice(1).map(Number);
      const length = end - start + 1;
      if (start < 0 || end < start || end >= size || size > 4_000_000_000 || length > 64 * 1024 * 1024 || Number(request.headers.get('content-length')) !== length) return reply({error:'Некорректный размер части видео.'}, 400);
      const contentType = request.headers.get('content-type') || '';
      if (!['video/mp4','video/quicktime','video/webm'].includes(contentType)) return reply({error:'Неподдерживаемый тип видео.'}, 400);
      const result = await fetch(url, {method:'PUT', headers:{'Content-Type':contentType,'Content-Range':range,'Content-Length':String(length)}, body:request.body, redirect:'error', signal:AbortSignal.timeout(90000), ...({duplex:'half'} as any)});
      if (![201,206].includes(result.status)) throw new Error(`TikTok не принял часть файла (HTTP ${result.status}). Проверьте статус публикации перед повтором.`);
      return reply({ok:true, complete:result.status === 201});
    }
    const token = (request.headers.get('authorization') || '').replace(/^Bearer\s+/i, '').trim();
    if (!token || token.length > 4096) return reply({error:'Введите TikTok access token со scope video.publish.'}, 401);
    if (Number(request.headers.get('content-length')) > 20_000) return reply({error:'Запрос слишком большой.'}, 413);
    if (action === 'creator') return reply(await post(token, '/post/publish/creator_info/query/', {}));
    const body = await request.json() as any;
    if (action === 'init') {
      const {chunkSize, count} = chunkPlan(body.size);
      if (typeof body.title !== 'string' || body.title.length > 2200) return reply({error:'Описание должно быть не длиннее 2200 символов UTF-16.'}, 400);
      if (!PRIVACY.includes(body.privacy)) return reply({error:'Выберите видимость публикации.'}, 400);
      if (body.consent !== true) return reply({error:'Подтвердите публикацию выбранного видео.'}, 400);
      const creator = await post(token, '/post/publish/creator_info/query/', {});
      if (!(creator.privacy_level_options || []).includes(body.privacy)) return reply({error:'Эта видимость недоступна для аккаунта.'}, 400);
      if (Number.isFinite(body.duration) && body.duration > creator.max_video_post_duration_sec) return reply({error:`Видео длиннее разрешённого лимита: ${creator.max_video_post_duration_sec} сек.`}, 400);
      const data = await post(token, '/post/publish/video/init/', {
        post_info:{title:body.title,privacy_level:body.privacy,disable_comment:!!creator.comment_disabled || !!body.disableComment,disable_duet:!!creator.duet_disabled || !!body.disableDuet,disable_stitch:!!creator.stitch_disabled || !!body.disableStitch},
        source_info:{source:'FILE_UPLOAD',video_size:body.size,chunk_size:chunkSize,total_chunk_count:count}
      });
      if (!data.publish_id || !validUploadURL(data.upload_url || '')) throw new Error('TikTok вернул некорректные данные загрузки.');
      return reply({...data,chunkSize,count});
    }
    if (action === 'status') {
      if (typeof body.publishId !== 'string' || body.publishId.length > 300 || !body.publishId) return reply({error:'Укажите ID публикации.'}, 400);
      return reply(await post(token, '/post/publish/status/fetch/', {publish_id:body.publishId}));
    }
    return reply({error:'Неизвестная операция.'}, 400);
  } catch (e) {
    const message = e instanceof Error ? e.message : 'Не удалось выполнить запрос.';
    // Never include request headers, tokens or signed upload URLs in errors.
    return reply({error:message.replace(/https?:\/\/\S+/g, '[URL]').slice(0,500)}, 400);
  }
}
