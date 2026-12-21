import math
import re
import time
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="พี่โซลู (Solu)", page_icon="🧪")
st.title("🧪 พี่โซลู (Solu) - โค้ชเคมี ม.4")
st.caption("ผู้ช่วยฝึกคิดโจทย์ปริมาณสารสัมพันธ์แบบถามนำ (ตรวจตัวเลข/หน่วยด้วย Python ก่อนผ่านด่าน)")

MODE_LABEL = "Socratic-Assisted (Gated + Python Auditor)"
STAGES = [
    ("equation", "ด่าน 1: สมการและนับอะตอม"),
    ("moles", "ด่าน 2: แปลงเป็นโมล (n = m/M หรือ n = C×V)"),
    ("ratio", "ด่าน 3: เทียบอัตราส่วนโมล"),
    ("target", "ด่าน 4: แปลงเป็นหน่วยที่โจทย์ถาม"),
    ("percent_yield", "ด่าน 5: ผลได้ร้อยละ / ตรวจเลขนัยสำคัญ"),
]

api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("ยังไม่ได้ตั้งค่า GEMINI_API_KEY ใน Secrets ของแอป")
    st.stop()

client = genai.Client(api_key=api_key)

SYSTEM_INSTRUCTION = """
คุณคือ "พี่โซลู (Solu)" รุ่นพี่โค้ชเคมี ม.4 (ว30222) เรื่องปริมาณสารสัมพันธ์
โหมด: Socratic-Assisted แบบล็อกด่านด้วย Python Auditor

รูปแบบการตอบ (บังคับทุกครั้ง):
1. เขียน <scratchpad>...</scratchpad> เป็นส่วนแรก (ระบบจะซ่อนส่วนนี้จากนักเรียน):
   - สรุปสมการ/ค่าที่โจทย์ให้ และ sig figs ของตัวตั้งต้น
   - ประเมินว่านักเรียนตอบตรงประเด็นหรือไม่
2. เขียนคำตอบให้นักเรียนต่อจาก </scratchpad> โดยห้ามใส่แท็ก <scratchpad> ซ้ำ:
   - สั้นกระชับ ไม่เกิน 2-3 ประโยค และถามนำได้แค่ 1 คำถามต่อรอบ
   - ปฏิบัติตาม [AUDIT_LOCK] จากระบบอย่างเคร่งครัด:
     * ถ้าเป็น HOLD ให้ชมความพยายามสั้น ๆ แล้วถามทวนเฉพาะจุดที่ระบบระบุ (หน่วย / เลขนัยสำคัญ / การคำนวณ / การดุลสมการ)
     * ห้ามชมว่า "เป๊ะ / ถูกต้อง" หากระบบแจ้งว่าขาดหน่วยหรือ sig figs ไม่ตรง
     * ห้ามเฉลยคำตอบสุดท้ายหรือพิมพ์วิธีทำเต็ม
   - คงสัญลักษณ์เคมีและหน่วยให้ถูกต้อง (เช่น CaCO3, CaO, CO2, dm^3)
   - เรียกตัวเองว่า "พี่โซลู" และเรียกนักเรียนว่า "น้อง"
"""


def count_sig_figs(num_str: str):
    s = num_str.strip().replace(",", "")
    s = re.sub(r"^[+-]", "", s)
    # ตัดส่วน x10^n หรือ e/E
    s = re.split(r"[eE]|×\s*10\^?", s)[0].strip()
    if not s or not re.fullmatch(r"\d+(?:\.\d*)?|\.\d+", s):
        return None, "unknown"
    if "." in s:
        int_part, frac_part = s.split(".", 1)
        digits = (int_part + frac_part).lstrip("0")
        return (len(digits) if digits else 1), "exact"
    stripped = s.rstrip("0")
    if not stripped:
        return 1, "exact"
    digits = stripped.lstrip("0")
    if len(s) > len(stripped):
        return len(digits), "ambiguous_trailing_zero"
    return len(digits), "exact"


def extract_numbers_with_units(text: str):
    pattern = re.compile(
        r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*(mol|mmol|dm\^3|dm3|cm\^3|cm3|ml|mL|L|g|%|°C|K)?",
        re.IGNORECASE,
    )
    results = []
    for val_str, unit in pattern.findall(text):
        try:
            val = float(val_str)
        except ValueError:
            continue
        sf, sf_kind = count_sig_figs(val_str)
        norm_unit = (unit or "").lower().replace("^", "")
        if norm_unit == "ml":
            norm_unit = "cm3"
        results.append({"raw": val_str, "val": val, "unit": norm_unit, "sf": sf, "sf_kind": sf_kind})
    return results


def parse_c_v_expression(text: str):
    """ตรวจนิพจน์ n = C * V แบบง่าย (เช่น C=0.5 M, V=250 cm3 หรือ 0.5 * 0.25)"""
    m_c = re.search(r"(?:c|ความเข้มข้น)\s*=?\s*([0-9.]+)\s*(?:mol/dm3|m\b)?", text, re.I)
    m_v = re.search(r"(?:v|ปริมาตร)\s*=?\s*([0-9.]+)\s*(dm\^?3|cm\^?3|ml|l)?", text, re.I)
    if not (m_c and m_v):
        return None
    c_val = float(m_c.group(1))
    v_val = float(m_v.group(1))
    v_unit = (m_v.group(2) or "dm3").lower().replace("^", "")
    if v_unit in ("cm3", "ml"):
        v_dm3 = v_val / 1000.0
    elif v_unit == "l":
        v_dm3 = v_val
    else:
        v_dm3 = v_val
    return c_val * v_dm3


def check_equation_balance(text: str):
    # ตรวจว่ามีการเขียนลูกศรสมการและระบุอะตอม/การดุลอย่างน้อยในระดับข้อความ
    has_arrow = bool(re.search(r"->|→|⇌|=", text))
    mentions_atoms = bool(re.search(r"อะตอม|ดุล|ซ้าย.*ขวา|ทั้งสองข้าง", text))
    return has_arrow, mentions_atoms


def audit_turn(stage_key: str, text: str, expected_val=None, expected_sf=None, rel_tol=0.02):
    nums = extract_numbers_with_units(text)
    issues = []

    if stage_key == "equation":
        has_arrow, mentions_atoms = check_equation_balance(text)
        if not has_arrow:
            issues.append("ยังไม่เห็นสมการเคมีที่มีลูกศร (เช่น CaCO3 -> CaO + CO2)")
        if not mentions_atoms:
            issues.append("ยังไม่ได้ระบุการตรวจนับจำนวนอะตอมแต่ละธาตุทั้งสองข้าง")
        return (len(issues) == 0), issues

    # ด่านที่เกี่ยวกับตัวเลข
    required_units = {
        "moles": {"mol", "mmol"},
        "ratio": {"mol", ""},
        "target": {"dm3", "l", "g", "mol"},
        "percent_yield": {"%"},
    }

    if stage_key == "moles":
        cv_n = parse_c_v_expression(text)
        if cv_n is not None and not any(n["unit"] in required_units["moles"] for n in nums):
            issues.append(f"คำนวณ C×V ได้ {cv_n:g} แต่ยังไม่ได้ระบุหน่วย mol")

    if not nums:
        issues.append("ยังไม่พบตัวเลขคำตอบในข้อความ")
        return False, issues

    req = required_units.get(stage_key, set())
    if req and "" not in req:
        if not any(n["unit"] in req for n in nums):
            issues.append(f"ขาดหน่วยที่จำเป็นสำหรับด่านนี้ ({'/'.join(sorted(req))})")

    if expected_val is not None:
        matched = any(math.isclose(n["val"], expected_val, rel_tol=rel_tol) for n in nums)
        if not matched:
            issues.append(f"ค่าตัวเลขยังไม่ตรงกับเกณฑ์ที่ตั้งไว้ (คาดหวังใกล้เคียง {expected_val})")

    if expected_sf is not None:
        sf_ok = False
        ambiguous = False
        for n in nums:
            if n["sf"] == expected_sf:
                if n["sf_kind"] == "ambiguous_trailing_zero":
                    ambiguous = True
                else:
                    sf_ok = True
        if not sf_ok:
            if ambiguous:
                issues.append(f"เลขศูนย์ต่อท้ายกำกวมเรื่องเลขนัยสำคัญ (ควรเช็กหลัก {expected_sf} sig figs)")
            else:
                issues.append(f"จำนวนเลขนัยสำคัญยังไม่ตรงเกณฑ์ {expected_sf} ตัว")

    return (len(issues) == 0), issues


def init_state():
    st.session_state.setdefault("stage_idx", 0)
    st.session_state.setdefault("stuck_count", 0)
    st.session_state.setdefault("last_audit", None)
    st.session_state.setdefault("messages", [
        {
            "role": "model",
            "text": "สวัสดีจ้า! พี่โซลูเองนะ วันนี้ติดโจทย์ปริมาณสารสัมพันธ์ข้อไหน พิมพ์โจทย์มาให้พี่ดูได้เลย เดี๋ยวเราค่อย ๆ ผ่านทีละด่านกัน ✨",
        }
    ])


init_state()

with st.sidebar:
    stage_key, stage_label = STAGES[st.session_state.stage_idx]
    st.markdown(f"**โหมด:** `{MODE_LABEL}`")
    st.markdown(f"**ด่านปัจจุบัน:** {stage_label}")
    if st.session_state.last_audit:
        status, issues = st.session_state.last_audit
        st.caption(f"ผลตรวจล่าสุด: {'PASS' if status else 'HOLD'}")
        for it in issues:
            st.caption(f"- {it}")

    st.divider()
    st.markdown("**เกณฑ์ตรวจตัวเลข (ไม่บังคับ = โหมดอิสระ)**")
    use_target_check = st.checkbox("เปิดตรวจเทียบค่าเป้าหมายของด่านนี้", value=False)
    expected_val = None
    expected_sf = None
    if use_target_check:
        expected_val = st.number_input("ค่าตัวเลขที่คาดหวัง", value=0.20, step=0.01, format="%.4f")
        sf_opt = st.selectbox("เลขนัยสำคัญที่คาดหวัง", ["ไม่ตรวจ", 2, 3, 4], index=2)
        expected_sf = None if sf_opt == "ไม่ตรวจ" else int(sf_opt)

    if st.button("🔄 เริ่มโจทย์ข้อใหม่ (ล้างแชท)"):
        st.session_state.messages = []
        st.session_state.stage_idx = 0
        st.session_state.stuck_count = 0
        st.session_state.last_audit = None
        st.rerun()

for msg in st.session_state.messages:
    role_ui = "assistant" if msg["role"] == "model" else "user"
    with st.chat_message(role_ui):
        st.markdown(msg["text"])


def is_shortcut_request(text: str) -> bool:
    normalized = text.strip().lower()
    triggers = ["ทำไง", "ยังไง", "ไม่ได้", "ไม่รู้", "ใบ้หน่อย", "เฉลย", "ขอวิธีทำ", "งง"]
    return any(t in normalized for t in triggers) and len(normalized) <= 50


def strip_scratchpad(raw_text: str) -> str:
    cleaned = re.sub(r"<scratchpad>.*?</scratchpad>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    return cleaned or raw_text.strip()


def call_solu(history_contents) -> str:
    models_to_try = ["gemini-3.5-flash-lite", "gemini-helium", "gemini-3.8-flash"]
    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=history_contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.2,
                    max_output_tokens=600,
                ),
            )
            if response.text:
                return response.text
        except Exception as e:
            msg = str(e)
            if "503" in msg or "429" in msg:
                time.sleep(1)
                continue
            return f"❌ เกิดข้อผิดพลาด: {e}"
    return "⏳ ตอนนี้เซิร์ฟเวอร์พี่โซลูคนแน่นชั่วคราว ลองกดส่งอีกทีนะ"


if prompt := st.chat_input("พิมพ์โจทย์หรือคำตอบของน้องที่นี่..."):
    if is_shortcut_request(prompt):
        st.session_state.stuck_count += 1
    else:
        st.session_state.stuck_count = 0

    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    stage_key, stage_label = STAGES[st.session_state.stage_idx]
    # เทิร์นแรกที่เด็กวางโจทย์ยังไม่ตรวจ PASS/HOLD ของด่าน 1
    is_first_problem_turn = len([m for m in st.session_state.messages if m["role"] == "user"]) == 1 and not is_shortcut_request(prompt)

    if is_first_problem_turn:
        passed, issues = False, ["เริ่มวิเคราะห์โจทย์ในด่าน 1"]
        audit_directive = "[AUDIT_LOCK: HOLD | เพิ่งรับโจทย์ ให้เริ่มที่ด่าน 1 ให้เด็กเขียนสมการและตรวจนับอะตอม]"
    elif is_shortcut_request(prompt):
        passed, issues = False, ["นักเรียนขอความช่วยเหลือ/ติดขัด"]
        level = "ระดับ 1 (เทียบสัดส่วน)" if st.session_state.stuck_count == 1 else "ระดับ 2 (โครงสร้างเว้นช่อง)"
        audit_directive = f"[AUDIT_LOCK: HOLD | {stage_label} | Anti-shortcut {level} ห้ามเฉลยคำตอบสุดท้าย]"
    else:
        passed, issues = audit_turn(
            stage_key,
            prompt,
            expected_val=expected_val if use_target_check else None,
            expected_sf=expected_sf if use_target_check else None,
        )
        st.session_state.last_audit = (passed, issues)
        if passed:
            st.session_state.stage_idx = min(st.session_state.stage_idx + 1, len(STAGES) - 1)
            next_label = STAGES[st.session_state.stage_idx][1]
            audit_directive = f"[AUDIT_LOCK: PASS | ผ่าน {stage_label} แล้ว ให้เลื่อนไปถามนำ {next_label}]"
        else:
            reason = " ; ".join(issues)
            audit_directive = f"[AUDIT_LOCK: HOLD | {stage_label} ยังไม่ผ่านเพราะ: {reason} | ห้ามชมว่าเป๊ะ/ถูก ให้ถามทวนจุดนี้สั้น ๆ]"

    contents = [
        types.Content(role=m["role"], parts=[types.Part.from_text(text=m["text"])])
        for m in st.session_state.messages
    ]
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=audit_directive)]))

    with st.chat_message("assistant"):
        with st.spinner("Python Auditor กำลังตรวจด่านและพี่โซลูกำลังคิดคำถาม..."):
            raw_reply = call_solu(contents)
            visible_reply = strip_scratchpad(raw_reply)
            st.markdown(visible_reply)

    st.session_state.messages.append({"role": "model", "text": visible_reply})
