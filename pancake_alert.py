#!/usr/bin/env python3
"""Quet hoi thoai Pancake cua cac nhan hieu, phat hien khieu nai/gop y, bao ve Telegram.
Chay moi 15 phut (cron / GitHub Actions)."""
import json, os, re, time, datetime as dt
import requests

PANCAKE_TOKEN = os.environ["PANCAKE_USER_TOKEN"]          # token quan tri (user access token)
TG_TOKEN      = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT       = os.environ["TELEGRAM_CHAT_ID"]
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY")        # tuy chon: phan loai + tom tat bang AI
PAGE_IDS      = [p.strip() for p in os.environ.get("PAGE_IDS", "").split(",") if p.strip()]  # rong = tat ca page
LOOKBACK_MIN  = int(os.environ.get("LOOKBACK_MIN", "16"))  # 15 phut + 1 phut chong hut
STATE_FILE    = os.environ.get("STATE_FILE", "state.json")
API  = "https://pages.fm/api/v1"
PAPI = "https://pages.fm/api/public_api/v1"
VN   = dt.timezone(dt.timedelta(hours=7))

KEYWORDS = (r"(?<!\w)(khiếu nại|phàn nàn|góp ý|phản ánh|phản hồi|chê|không ngon|chưa ngon|ko ngon|k ngon|hok ngon|không được ngon|dở ẹc|phục vụ chậm|phục vụ kém|phục vụ tệ|lên món chậm|ra món chậm|chậm|không tốt|chưa tốt|không ổn|không chuyên nghiệp|thất vọng|thất vọng|tệ|lâu quá|lâu vậy|lâu thế|lâu ghê|chờ mãi|đợi mãi|chưa lên món|chưa thấy món|chưa ra món|quên món|bị thiếu|thiếu đồ|mặn quá|nhạt quá|quá mặn|quá nhạt|dai|cứng|tanh|khét|cháy|đắt|chặt chém|không đáng|ko đáng|phí tiền|mất tiền|nhầm món|mang nhầm|đưa nhầm|ra nhầm|quên mang|quên lên|không ai|ko ai|không trả lời|chưa trả lời|bỏ mặc|làm ăn|cẩu thả|không thân thiện|cáu|gắt|quát|nói trống không|bồi thường|báo cáo|quản lý|review|đánh giá thấp|dở|dở tệ|quá tệ|kém|chậm quá|lâu quá|chờ lâu|đợi lâu|nguội|còn sống|bị sống|có tóc|sợi tóc|con gián|con ruồi|côn trùng|dị vật|đau bụng|ngộ độc|tiêu chảy|thái độ|hỗn|láo|bực mình|bực|không hài lòng|chán|thiếu món|sai món|lên nhầm|tính sai|tính nhầm|tính tiền sai|hoàn tiền|trả lại tiền|lừa đảo|vô trách nhiệm|mất vệ sinh|bẩn|hôi|ôi thiu|thiu|1 sao|một sao|tồi|kinh khủng|không bao giờ quay lại|không quay lại)(?!\w)")
SKIP = r"^(get started|bắt đầu)$|bạn đã gửi thông tin|đã chia sẻ thông tin|^#\w+$"

def load_state():
    try: return json.load(open(STATE_FILE))
    except Exception: return {"sent": {}}

def save_state(s):
    cutoff = time.time() - 3 * 86400
    s["sent"] = {k: v for k, v in s["sent"].items() if v > cutoff}
    json.dump(s, open(STATE_FILE, "w"))

def get_pages():
    r = requests.get(f"{API}/pages", params={"access_token": PANCAKE_TOKEN}, timeout=30).json()
    pages = r.get("categorized", {}).get("activated", []) or r.get("pages", [])
    ex = os.environ.get("EXCLUDE_NAME", "pad see th")
    return [p for p in pages if (not PAGE_IDS or str(p["id"]) in PAGE_IDS)
            and not (ex and re.search(ex, p.get("name", ""), re.I))]

def page_token(pid):
    r = requests.post(f"{API}/pages/{pid}/generate_page_access_token",
                      params={"page_id": pid, "access_token": PANCAKE_TOKEN}, timeout=30).json()
    if not r.get("page_access_token"): print("  loi token:", str(r)[:200])
    return r.get("page_access_token")

def conversations(pid, ptoken, since, until):
    out = []
    for pn in range(1, 11):
        r = requests.get(f"{PAPI}/pages/{pid}/conversations", params={
            "page_access_token": ptoken, "since": since, "until": until,
            "page_number": pn, "order_by": "updated_at"}, timeout=30).json()
        cs = r.get("conversations") or []
        if not cs:
            if pn == 1 and os.environ.get("DEBUG") and not r.get("success", True): print("  DEBUG resp:", str(r)[:300])
            break
        out += cs
        if len(cs) < 60: break
    if os.environ.get("DEBUG") and out and not getattr(conversations, "shown", 0):
        conversations.shown = 1; print("  DEBUG conv:", str(out[0])[:800])
    return out

def customer_msgs(pid, ptoken, cid, since):
    r = requests.get(f"{PAPI}/pages/{pid}/conversations/{cid}/messages",
                     params={"page_access_token": ptoken}, timeout=30).json()
    out = []
    if os.environ.get("DEBUG") and not getattr(customer_msgs, "shown", 0):
        customer_msgs.shown = 1; print("  DEBUG msgs:", str(r)[:800])
    for m in r.get("messages", []):
        if str(m.get("from", {}).get("id")) == str(pid):   # bo tin nhan cua page
            continue
        t = m.get("inserted_at", "")
        try:
            ts = dt.datetime.fromisoformat(t.replace("Z", "")).replace(tzinfo=dt.timezone.utc).timestamp()
        except Exception:
            ts = since
        if ts >= since:
            txt = re.sub("<[^>]+>", " ", m.get("original_message") or m.get("message") or "").strip()
            if txt and not re.search(SKIP, txt, re.I): out.append(txt)
    return out

def classify(text):
    """Tra ve (is_complaint, tom_tat)."""
    if ANTHROPIC_KEY:
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=60, headers={
                "x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 300,
                      "messages": [{"role": "user", "content":
                        "Ban la tro ly CSKH chuoi nha hang. Doc tin nhan khach duoi day. Neu khach PHAN NAN, KHIEU NAI "
                        "hoac GOP Y ve mon an/dich vu/nhan vien/giao hang thi complaint=true. Hoi gia, dat ban, khen thi false. "
                        'Chi tra JSON: {"complaint": true/false, "summary": "tom tat 1-2 cau tieng Viet"}\n\n' + text[:4000]}]}).json()
            raw = r["content"][0]["text"]
            j = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
            return bool(j["complaint"]), j.get("summary", "")
        except Exception as e:
            print("AI loi, dung tu khoa:", e)
    hit = re.search(KEYWORDS, text, re.I)
    return bool(hit), (text[:250] + "…") if len(text) > 250 else text

def esc(s): return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def send_tg(msg):
    requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", timeout=30, data={
        "chat_id": TG_CHAT, "text": msg, "parse_mode": "HTML", "disable_web_page_preview": "true"})

def main():
    state = load_state()
    until = int(time.time()); since = until - LOOKBACK_MIN * 60
    total = 0
    pages = get_pages(); print("So page:", len(pages))
    for p in pages:
        pid, pname = str(p["id"]), p.get("name", "")
        pt = page_token(pid)
        if not pt: print("Khong lay duoc page token:", pname); continue
        convs = conversations(pid, pt, since, until)
        print(f"[{pname}] {pid}: {len(convs)} hoi thoai moi")
        for c in convs:
            cid = c["id"]
            texts = customer_msgs(pid, pt, cid, since)
            if not texts: continue
            key = f"{cid}:{hash(' '.join(texts))}"
            if key in state["sent"]: continue
            ok, summary = classify("\n".join(texts))
            if not ok: continue
            name = (c.get("from") or {}).get("name") or c.get("customers", [{}])[0].get("name", "Khách")
            when = dt.datetime.fromtimestamp(until, VN).strftime("%d/%m/%Y %H:%M")
            kind = "💬 Bình luận" if c.get("type") == "COMMENT" else "📩 Tin nhắn"
            send_tg(f"🚨 <b>KHÁCH PHÀN NÀN/GÓP Ý</b> — {esc(pname)}\n"
                    f"🕒 {when}\n👤 {esc(name)}  ({kind})\n"
                    f"📝 {esc(summary)}\n"
                    f"🔗 <a href=\"https://pancake.vn/{pid}?c_id={cid}\">Mở hội thoại</a>")
            state["sent"][key] = time.time(); total += 1
    save_state(state)
    print(f"Xong. Da bao {total} case.")

if __name__ == "__main__":
    main()
