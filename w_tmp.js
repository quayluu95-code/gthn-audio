// Worker "gthn-cham": AI chấm bài Dịch ngược Việt → Trung cho trang Ôn Tập GTHN.
// Dán toàn bộ tệp này vào Cloudflare > Workers & Pages > gthn-cham > Edit code, lưu (Ctrl+S / Cmd+S) rồi Deploy.
//
// Biến cần có (Settings > Variables and Secrets):
//   GEMINI_API_KEY  (Secret, bắt buộc): khóa Gemini lấy ở Google AI Studio.
//   ALLOWED_ORIGIN  (Text, nên có): địa chỉ trang được dùng Worker, nhiều địa chỉ cách nhau bằng dấu phẩy,
//                   vd: https://ten-trang.pages.dev, https://ten-trang.netlify.app   (cho phép dạng *.pages.dev)
//   GEMINI_MODEL    (Text, không bắt buộc): mô hình ưu tiên, mặc định gemini-flash-latest.
//
// Trang gửi lên (POST, JSON):
//   { "items": [ { "i": 0, "vi": "câu tiếng Việt", "ref": "đáp án tiếng Trung", "ans": "bài học viên" }, ... ] }
// Worker trả về:
//   { "results": [ { "i": 0, "v": "dat|gan|chua", "y": true, "k": true, "g": false, "c": "nhận xét", "s": "câu nên viết" } ], "model": "..." }
//   y = đúng ý bài gốc, k = không đổi nghĩa, g = ngữ pháp (và dùng từ) đúng.
// Lỗi: { "error": "câu báo lỗi tiếng Việt ngắn", "code": "mã lỗi" } kèm mã HTTP tương ứng.
//
// Mở địa chỉ Worker bằng trình duyệt để kiểm tra nhanh; thêm ?test=1 để chấm thử một câu mẫu.

import { DurableObject } from 'cloudflare:workers';

const MODELS = ['gemini-flash-latest', 'gemini-3.5-flash', 'gemini-2.5-flash', 'gemini-flash-lite-latest', 'gemini-3.5-flash-lite'];
const MAX_ITEMS = 60;
const VERDICTS = ['dat', 'gan', 'chua'];

const SYSTEM = `Bạn là giáo viên tiếng Trung chấm bài dịch Việt → Trung cho người Việt học Giáo trình Hán ngữ quyển 4 và 5 (trình độ trung cấp, khoảng HSK 3–4).
Mỗi bài gồm: câu tiếng Việt (vi), đáp án mẫu (ref) và bài làm của học viên (ans).

Chấm từng bài theo 3 mục, mỗi mục true (đạt) hoặc false (chưa đạt):
- y (đúng ý bài gốc): bài dịch truyền đạt đúng ý chính của câu tiếng Việt.
- k (không đổi nghĩa): không thêm, bớt hay làm lệch chi tiết nào: ai làm gì, thời gian, nơi chốn, số lượng, phủ định, thể hoàn thành/tiếp diễn (了/着/过), mức độ, sắc thái.
- g (ngữ pháp đúng): trật tự từ, trạng ngữ, định ngữ với 的, bổ ngữ kết quả/xu hướng/khả năng/trình độ/thời lượng/số lượng, câu chữ 把, câu bị động 被/叫/让, câu so sánh 比/没有/跟…一样, 是…的, 越来越, 又…又… và các mẫu câu của giáo trình đều đúng; dùng từ đúng nghĩa, đúng lượng từ, viết đúng chữ Hán (chữ đồng âm viết sai cũng là sai).
- v (kết quả chung): "dat" khi cả 3 mục true; "gan" khi y true và chỉ có 1 lỗi nhỏ; còn lại "chua".

Nguyên tắc:
- Đáp án mẫu chỉ để tham khảo. Bài khác chữ, khác cách diễn đạt mà đúng ý, đúng ngữ pháp, tự nhiên thì vẫn "dat".
- Bỏ qua khác biệt dấu câu, khoảng trắng, chữ phồn thể/giản thể.
- Nếu học viên viết pinyin, tiếng Việt hoặc chữ vô nghĩa thay vì câu chữ Hán, cho cả 3 mục false, v = "chua" và nhắc viết bằng chữ Hán.
- c: nhận xét bằng tiếng Việt, ngắn, nói thẳng lỗi nào sai và sửa thế nào (trích chữ Hán sai → đúng). Bài đạt thì khen ngắn hoặc nêu cách nói khác. Tối đa 2 câu.
- s: câu tiếng Trung (chữ Hán) nên viết, sửa từ chính bài của học viên, giữ cách diễn đạt của học viên khi nó đúng. Bài đạt thì s là bài của học viên.

Chỉ trả về JSON đúng dạng: {"results":[{"i":số,"v":"dat|gan|chua","y":true|false,"k":true|false,"g":true|false,"c":"...","s":"..."}]}, mỗi bài một mục, giữ nguyên số i.`;

const SYSTEM_QA = `Bạn là giáo viên tiếng Trung chấm bài tập cho người Việt học Giáo trình Hán ngữ quyển 4 và 5 (trung cấp, khoảng HSK 3–4).
Mỗi bài gồm: đề (vi), đáp án gợi ý (ref) và bài làm của học viên (ans). Dạng bài ghi ở đầu tin nhắn:
- complete (用括号里的词语完成句子): đề là câu chưa xong, có chỗ ___ và từ trong ngoặc mà học viên phải dùng. Học viên có thể viết cả câu hoặc chỉ phần còn thiếu.
- answer (回答课文问题): đề là câu hỏi về bài đọc trong sách; đáp án gợi ý cho biết nội dung bài đọc.

Chấm từng bài theo 3 mục, mỗi mục true hoặc false:
- y (đúng yêu cầu đề): complete: có dùng đúng từ trong ngoặc, đúng chức năng của từ đó, và nối liền mạch với phần câu cho sẵn; answer: trả lời đúng vào điều câu hỏi hỏi.
- k (ý đúng): complete: phần viết thêm hợp logic với phần câu cho sẵn; answer: nội dung đúng với bài đọc như đáp án gợi ý, không sai chi tiết (ai, việc gì, khi nào, ở đâu, vì sao).
- g (ngữ pháp đúng): trật tự từ, các mẫu câu, bổ ngữ, 了/着/过, lượng từ, dùng từ đúng nghĩa và viết đúng chữ Hán (chữ đồng âm viết sai cũng là sai).
- v (kết quả chung): "dat" khi cả 3 mục true; "gan" khi y true và chỉ có 1 lỗi nhỏ; còn lại "chua".

Nguyên tắc:
- Đáp án gợi ý chỉ để tham khảo. Với complete, câu khác ý gợi ý mà vẫn hợp lý, đúng ngữ pháp, dùng đúng từ trong ngoặc thì vẫn "dat". Với answer, cách nói khác mà đúng nội dung bài thì vẫn "dat"; trả lời ngắn gọn vẫn được nếu đủ ý chính.
- Bỏ qua khác biệt dấu câu, khoảng trắng, chữ phồn thể/giản thể.
- Nếu học viên viết pinyin, tiếng Việt hoặc chữ vô nghĩa thay vì chữ Hán, cho cả 3 mục false, v = "chua" và nhắc viết bằng chữ Hán.
- c: nhận xét bằng tiếng Việt, ngắn, nói thẳng lỗi nào sai và sửa thế nào (trích chữ Hán sai → đúng). Bài đạt thì khen ngắn hoặc nêu cách nói khác. Tối đa 2 câu.
- s: câu tiếng Trung (chữ Hán) nên viết, sửa từ chính bài của học viên, giữ cách diễn đạt của học viên khi nó đúng. Bài đạt thì s là bài của học viên.

Chỉ trả về JSON đúng dạng: {"results":[{"i":số,"v":"dat|gan|chua","y":true|false,"k":true|false,"g":true|false,"c":"...","s":"..."}]}, mỗi bài một mục, giữ nguyên số i.`;

const MSG = {
origin: 'Trang này chưa được phép dùng máy chấm (ALLOWED_ORIGIN)',
no_key: 'Máy chấm chưa có khóa Gemini',
bad_json: 'Dữ liệu gửi lên bị lỗi',
empty: 'Không có câu nào để chấm',
too_many: 'Mỗi lần chấm tối đa ' + MAX_ITEMS + ' câu',
key: 'Khóa Gemini không đúng hoặc đã bị khóa',
location: 'Google chưa cho gọi Gemini từ mạng này, thử lại sau ít phút',
rate_limited: 'Hết lượt chấm miễn phí trong phút này, chờ 1 phút',
busy: 'Gemini đang quá tải, chờ một lát',
ai: 'Gemini báo lỗi khi chấm',
parse: 'AI trả kết quả lỗi, bấm chấm lại',
};

export default {
async fetch(req, env) {
const origin = req.headers.get('Origin') || '';
const allowed = String(env.ALLOWED_ORIGIN || '').split(',').map(s => s.trim().replace(/\/+$/, '')).filter(Boolean);
const originOk = !origin || !allowed.length || allowed.some(a => a === origin || (a.startsWith('*.') && origin.endsWith(a.slice(1)) && origin.startsWith('https://')));
const cors = {
'Access-Control-Allow-Origin': !allowed.length ? '*' : (originOk && origin ? origin : allowed[0]),
'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
'Access-Control-Allow-Headers': 'content-type',
'Access-Control-Max-Age': '86400',
'Vary': 'Origin',
};
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { ...cors, 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
const fail = (code, status, extra = {}) => json({ error: MSG[code] || code, code, ...extra }, status);

if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
const p0 = new URL(req.url).pathname.replace(/\/+$/, '');
if (p0 === '/bao-cao' || p0 === '/bao-cao/xoa') return reports(req, env, new URL(req.url), p0, json); // trang xem của giáo viên, mở trực tiếp
if (!originOk) return fail('origin', 403, { origin });

const url = new URL(req.url);
const path = url.pathname.replace(/\/+$/, '');
if (path === '/report') return reports(req, env, url, path, json);
if (path === '/content' || path.startsWith('/admin/')) return content(req, env, path, json);
if (req.method === 'GET' && url.searchParams.get('test') !== '1') {
return new Response(
'gthn-cham đang chạy.\n' +
'Khóa Gemini: ' + (env.GEMINI_API_KEY ? 'đã có' : 'CHƯA CÓ (thêm Secret GEMINI_API_KEY)') + '\n' +
'Trang được phép: ' + (allowed.length ? allowed.join(', ') : 'mọi trang (chưa đặt ALLOWED_ORIGIN)') + '\n' +
'Đi qua Mỹ: ' + (env.GEMINI_US ? 'có' : 'không') + '\n' +
'Chấm thử: thêm ?test=1 vào cuối địa chỉ.\n' +
'Kho báo cáo lỗi: ' + (env.REPORTS ? 'đã nối' : 'CHƯA NỐI (thêm KV binding REPORTS)') + ', khóa xem: ' + (env.REPORT_KEY ? 'đã có' : 'CHƯA CÓ (thêm Secret REPORT_KEY)') + '\n' +
'Tài khoản quản trị nội dung: ' + (env.ADMIN_USER && env.ADMIN_PASS ? 'đã có' : 'CHƯA CÓ (thêm Secret ADMIN_USER và ADMIN_PASS)') + '\n',
{ headers: { ...cors, 'content-type': 'text/plain; charset=utf-8' } });
}
if (req.method !== 'POST' && req.method !== 'GET') return fail('bad_json', 405);
if (!env.GEMINI_API_KEY) return fail('no_key', 500);

let items, mode = '', kind = '';
if (req.method === 'GET') {
items = [{ i: 0, vi: 'Tôi đã đặt chìa khóa lên bàn rồi.', ref: '我把钥匙放在桌子上了。', ans: '我放钥匙在桌子上了。' }];
} else {
let b;
try { b = await req.json(); } catch { return fail('bad_json', 400); }
mode = b?.mode === 'qa' ? 'qa' : ''; kind = b?.kind === 'complete' ? 'complete' : 'answer';
items = normalize(b);
if (!items.length) return fail('empty', 400);
if (items.length > MAX_ITEMS) return fail('too_many', 413);
}

// Câu bỏ trống thì khỏi gửi AI.
const blank = items.filter(x => !x.ans.trim());
const todo = items.filter(x => x.ans.trim());
const out = new Map(blank.map(x => [x.i, { i: x.i, v: 'chua', y: false, k: false, g: false, c: 'Bạn chưa làm câu này.', s: x.ref }]));

let model = '';
if (todo.length) {
const body = {
systemInstruction: { parts: [{ text: mode === 'qa' ? SYSTEM_QA : SYSTEM }] },
contents: [{ role: 'user', parts: [{ text: (mode === 'qa' ? 'Dạng bài: ' + kind + '\n' : '') + 'Chấm các bài sau:\n' + JSON.stringify(todo.map(({ i, vi, ref, ans }) => ({ i, vi, ref, ans }))) }] }],
generationConfig: { responseMimeType: 'application/json', temperature: 0.2, maxOutputTokens: 16384 },
};
const list = [...new Set([env.GEMINI_MODEL, ...MODELS].map(s => String(s || '').trim()).filter(Boolean))];
const r = await callGemini(env, list, body);
if (r.status < 200 || r.status > 299) {
const { code, status, detail } = explain(r);
return fail(code, status, { detail });
}
model = r.model;
let parsed = null;
try {
const data = JSON.parse(r.text);
const raw = (data?.candidates?.[0]?.content?.parts || []).filter(p => !p.thought).map(p => p.text || '').join('');
const a = raw.indexOf('{'), z = raw.lastIndexOf('}');
parsed = JSON.parse(a >= 0 && z > a ? raw.slice(a, z + 1) : raw);
} catch { return fail('parse', 502); }
const arr = Array.isArray(parsed) ? parsed : (parsed?.results || []);
for (const x of arr) {
const it = todo.find(t => String(t.i) === String(x?.i));
if (it) out.set(it.i, clean(x, it));
}
// Bài AI bỏ sót thì báo để trang cho chấm lại.
for (const t of todo) if (!out.has(t.i)) out.set(t.i, { i: t.i, v: '', y: false, k: false, g: false, c: 'AI chưa chấm được câu này, bấm chấm lại.', s: '' });
}
return json({ results: items.map(x => out.get(x.i)), model });
},
};

// Nhận nhiều cách đặt tên trường để dễ nối với trang.
function normalize(b) {
const arr = Array.isArray(b) ? b : (b?.items || b?.list || b?.bai || (b && (b.ans !== undefined || b.answer !== undefined) ? [b] : []));
const cut = (s, n) => String(s ?? '').replace(/\s+/g, ' ').trim().slice(0, n);
return (Array.isArray(arr) ? arr : []).map((x, n) => ({
i: x?.i ?? x?.id ?? n,
vi: cut(x?.vi ?? x?.viet ?? x?.q ?? x?.question, 400),
ref: cut(x?.ref ?? x?.zh ?? x?.key ?? x?.dapan, 300),
ans: cut(x?.ans ?? x?.answer ?? x?.user ?? x?.a, 300),
})).filter(x => x.vi || x.ref || x.ans);
}

function clean(x, it) {
const b = val => val === true || /^(true|dat|đạt|yes|1)$/i.test(String(val ?? '').trim());
const y = b(x.y), k = b(x.k), g = b(x.g);
let v = String(x.v || '').toLowerCase();
if (!VERDICTS.includes(v)) v = y && k && g ? 'dat' : (y && (k || g) ? 'gan' : 'chua');
if (v === 'dat' && !(y && k && g)) v = 'gan';
return { i: it.i, v, y, k, g, c: String(x.c || '').slice(0, 400), s: String(x.s || '').slice(0, 300) };
}

function explain(r) {
let st = '', m = '';
try { const e = JSON.parse(r.text)?.error || {}; st = String(e.status || ''); m = String(e.message || ''); } catch {}
const detail = (st + ' ' + m.slice(0, 200)).trim();
if (/location is not supported/i.test(m)) return { code: 'location', status: 502, detail };
if (r.status === 429) return { code: 'rate_limited', status: 429, detail };
if (/API[_ ]?KEY|api key/i.test(m) || st === 'PERMISSION_DENIED' || r.status === 401 || r.status === 403) return { code: 'key', status: 502, detail };
if (r.status >= 500) return { code: 'busy', status: 503, detail };
return { code: 'ai', status: 502, detail: (r.status + ' ' + detail).trim() };
}

// ---- Gọi Gemini: thử lại khi quá tải, chuyển mô hình khi mô hình bị ngưng (404) hoặc quá tải ----
const RETRY = new Set([500, 502, 503, 504]);
const sleep = ms => new Promise(f => setTimeout(f, ms));
// Cho Gemini suy nghĩ ít trước khi trả lời để chấm nhanh hơn.
// Gemini 2.x dùng thinkingBudget, Gemini 3 trở đi dùng thinkingLevel. Mô hình không nhận thì gửi lại không kèm.
function thinkingFor(model) {
if (/gemini-2\./.test(model)) return { thinkingBudget: 0 };
return { thinkingLevel: 'minimal' };
}
async function geminiFetch(key, list, body) {
let last = { status: 503, text: '', model: '' }, tries = 0;
for (const model of list) {
let think = true;
for (let k = 0; k < 2 && tries < 6; k++) {
tries++;
const gc = { ...body.generationConfig };
if (think) gc.thinkingConfig = thinkingFor(model);
let r;
try {
r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
method: 'POST',
headers: { 'content-type': 'application/json', 'x-goog-api-key': key },
body: JSON.stringify({ ...body, generationConfig: gc }),
});
} catch (e) { last = { status: 503, text: '', model }; await sleep(500); continue; }
last = { status: r.status, text: await r.text(), model };
if (r.ok) return last;
if (think && r.status === 400 && /think/i.test(last.text)) { think = false; k--; continue; } // không nhận cài đặt suy nghĩ: gửi lại không kèm
if (r.status === 404) break;                    // mô hình không còn: sang mô hình kế
if (r.status === 429) break;                    // hết lượt của mô hình này: thử mô hình kế
if (!RETRY.has(r.status)) return last;           // lỗi khóa, lỗi vùng…: dừng, báo lỗi
if (k === 0) await sleep(700);                   // quá tải: chờ rồi thử lại một lần
}
if (tries >= 6) break;
}
return last;
}

// Google chặn Gemini ở một số vùng (vd Hồng Kông); máy ở Việt Nam có lúc đi qua trạm Hồng Kông.
// Nếu Worker có Durable Object GEMINI_US (cài qua wrangler.jsonc), lời gọi Gemini chạy ở Bắc Mỹ.
// Không có thì gọi thẳng như bình thường.
async function callGemini(env, list, body) {
if (env.GEMINI_US) {
try {
const n = Math.floor(Math.random() * 4);
const stub = env.GEMINI_US.get(env.GEMINI_US.idFromName('us-' + n), { locationHint: 'wnam' });
return await stub.call(list, body);
} catch (e) { /* lỗi Durable Object thì gọi thẳng */ }
}
return geminiFetch(env.GEMINI_API_KEY, list, body);
}

export class GeminiUS extends DurableObject {
async call(list, body) { return geminiFetch(this.env.GEMINI_API_KEY, list, body); }
}

// ---- Báo cáo lỗi từ trang ----
// POST /report  {part, lesson, msg, name, sel, url}  → lưu vào KV "REPORTS".
// GET  /bao-cao?k=REPORT_KEY  → giáo viên xem danh sách báo cáo; POST /bao-cao/xoa (k, id) → xóa một báo cáo.
const RMAX = 200;
const hx = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
async function reports(req, env, url, path, json) {
if (!env.REPORTS) return json({ error: 'Chưa nối kho báo cáo lỗi', code: 'no_kv' }, 500);
if (path === '/report') {
if (req.method !== 'POST') return json({ error: 'Chỉ nhận POST', code: 'method' }, 405);
let b; try { b = await req.json(); } catch { return json({ error: 'Dữ liệu gửi lên bị lỗi', code: 'bad_json' }, 400); }
const cut = (v, n) => String(v ?? '').replace(/\r\n?/g, '\n').trim().slice(0, n);
const r = { t: Date.now(), part: cut(b.part, 60), lesson: cut(b.lesson, 80), msg: cut(b.msg, 2000), name: cut(b.name, 60), sel: cut(b.sel, 400), url: cut(b.url, 300), ua: cut(req.headers.get('user-agent'), 200), cc: cut(req.cf?.country, 4) };
if (r.msg.length < 3) return json({ error: 'Bạn mô tả lỗi giúp nhé', code: 'empty' }, 400);
const id = 'r' + String(9e15 - r.t).padStart(16, '0') + Math.random().toString(36).slice(2, 7);
await env.REPORTS.put(id, JSON.stringify(r), { metadata: { t: r.t } });
return json({ ok: true });
}
const page = (body, status = 200) => new Response(`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Báo cáo và Góp ý · GTHN</title><style>body{font:16px/1.55 system-ui,sans-serif;max-width:760px;margin:0 auto;padding:18px;background:#f6f2ea;color:#2a2622}h1{font-size:22px;color:#9f342a}.r{background:#fcfaf5;border:1px solid #e3dccf;border-radius:14px;padding:12px 14px;margin:12px 0}.m{white-space:pre-wrap;margin:6px 0}.s{color:#6d655b;font-size:14px}.q{background:#f3ece0;border-radius:8px;padding:4px 8px;font-size:15px}button{font:inherit;border:1px solid #c9bfae;background:#fff;border-radius:9px;padding:4px 12px;cursor:pointer}</style>${body}`, { status, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
const fd = req.method === 'POST' ? await req.formData().catch(() => null) : null;
const k = String((fd ? fd.get('k') : url.searchParams.get('k')) || '');
if (!env.REPORT_KEY || k !== env.REPORT_KEY) return page('<h1>Báo cáo và Góp ý</h1><p>Sai hoặc thiếu khóa xem.</p>', 403);
if (path === '/bao-cao/xoa') {
const id = String(fd?.get('id') || '');
if (/^r\d{16}[a-z0-9]{1,8}$/.test(id)) await env.REPORTS.delete(id);
return Response.redirect(url.origin + '/bao-cao?k=' + encodeURIComponent(k), 303);
}
const ls = await env.REPORTS.list({ prefix: 'r', limit: RMAX });
const vals = await Promise.all(ls.keys.map(async x => { try { return [x.name, JSON.parse(await env.REPORTS.get(x.name))]; } catch { return [x.name, null]; } }));
const when = t => new Date(t).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour12: false });
const rows = vals.filter(v => v[1]).map(([id, r]) => `<div class="r"><div class="s">${hx(when(r.t))} · <b>${hx(r.part || '?')}</b>${r.lesson ? ' · ' + hx(r.lesson) : ''}${r.name ? ' · Người báo: ' + hx(r.name) : ''}</div>${r.sel ? `<div class="q">Đoạn được chọn: ${hx(r.sel)}</div>` : ''}<div class="m">${hx(r.msg)}</div><div class="s">${hx(r.url)}</div><form method="post" action="/bao-cao/xoa"><input type="hidden" name="k" value="${hx(k)}"><input type="hidden" name="id" value="${hx(id)}"><button>Đã xử lý, xóa</button></form></div>`).join('');
return page(`<h1>Báo cáo và Góp ý · Ôn Tập GTHN</h1><p class="s">${vals.length ? vals.length + ' báo cáo, mới nhất ở trên.' : 'Chưa có báo cáo nào.'}${ls.list_complete ? '' : ' (Chỉ hiện ' + RMAX + ' báo cáo mới nhất.)'}</p>${rows}`);
}


// ---------- Quản trị nội dung: lưu nội dung giáo viên sửa vào KV (khóa "content"), áp dụng cho mọi người ----------
// Cần Secret ADMIN_USER (tên đăng nhập) và ADMIN_PASS (mật khẩu), giáo viên tự đặt trong Settings > Variables and Secrets.
async function adminTok(env) {
const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('gthn-admin|' + String(env.ADMIN_USER).trim().toLowerCase() + '|' + String(env.ADMIN_PASS)));
return [...new Uint8Array(d)].map(x => x.toString(16).padStart(2, '0')).join('');
}
function sameStr(a, b) { a = String(a); b = String(b); let r = a.length ^ b.length; const n = Math.max(a.length, b.length); for (let i = 0; i < n; i++) r |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0); return r === 0; }
async function content(req, env, path, json) {
if (!env.REPORTS) return json({ error: 'Chưa nối kho dữ liệu (KV binding REPORTS)', code: 'no_kv' }, 500);
if (path === '/content' && req.method === 'GET') {
const v = await env.REPORTS.get('content', 'json').catch(() => null);
return json({ content: v || {} });
}
if (req.method !== 'POST') return json({ error: 'Chỉ nhận POST', code: 'method' }, 405);
let b; try { b = await req.json(); } catch { return json({ error: 'Dữ liệu gửi lên bị lỗi', code: 'bad_json' }, 400); }
if (!env.ADMIN_USER || !env.ADMIN_PASS) return json({ error: 'Máy chủ chưa có tài khoản quản trị (ADMIN_USER, ADMIN_PASS)', code: 'no_admin' }, 500);
const tok = await adminTok(env);
if (path === '/admin/login') {
const okU = sameStr(String(b.u || '').trim().toLowerCase(), String(env.ADMIN_USER).trim().toLowerCase());
const okP = sameStr(String(b.p || ''), String(env.ADMIN_PASS));
if (!(okU && okP)) { await new Promise(r => setTimeout(r, 900)); return json({ error: 'Sai tài khoản hoặc mật khẩu', code: 'login' }, 401); }
return json({ ok: true, token: tok });
}
if (!sameStr(String(b.token || ''), tok)) return json({ error: 'Phiên đăng nhập đã hết, mời đăng nhập lại', code: 'auth' }, 401);
if (path === '/admin/check') return json({ ok: true });
if (path === '/admin/reports') {
const ls = await env.REPORTS.list({ prefix: 'r', limit: RMAX });
const vals = await Promise.all(ls.keys.map(async x => { try { return Object.assign({ id: x.name }, JSON.parse(await env.REPORTS.get(x.name))); } catch { return null; } }));
return json({ reports: vals.filter(Boolean), more: !ls.list_complete });
}
if (path === '/admin/reports/del') {
const id = String(b.id || '');
if (/^r\d{16}[a-z0-9]{1,8}$/.test(id)) await env.REPORTS.delete(id);
return json({ ok: true });
}
if (path !== '/content') return json({ error: 'Không có mục này', code: 'path' }, 404);
const lid = String(b.lid || '');
if (!/^\d{1,3}$/.test(lid)) return json({ error: 'Bài không hợp lệ', code: 'lid' }, 400);
const j = String(b.json || '');
if (j.length > 3000000) return json({ error: 'Nội dung quá lớn', code: 'too_big' }, 413);
try { JSON.parse(j); } catch { return json({ error: 'Dữ liệu gửi lên bị lỗi', code: 'bad_json' }, 400); }
const all = (await env.REPORTS.get('content', 'json').catch(() => null)) || {};
all[lid] = j;
await env.REPORTS.put('content', JSON.stringify(all));
return json({ ok: true });
}
