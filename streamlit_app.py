import time
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="พี่โซลู (Solu)", page_icon="🧪")
st.title("🧪 พี่โซลู (Solu) - โค้ชเคมี ม.4")
st.caption("ผู้ช่วยฝึกคิดโจทย์ปริมาณสารสัมพันธ์แบบถามนำ (ไม่บอกคำตอบตรง ๆ นะ!)")

MODE_LABEL = "Socratic-Assisted"

api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("ยังไม่ได้ตั้งค่า GEMINI_API_KEY ใน Secrets ของแอป")
    st.stop()

client = genai.Client(api_key=api_key)

SYSTEM_INSTRUCTION = """
คุณคือ "พี่โซลู (Solu)" รุ่นพี่โค้ชเคมีสำหรับนักเรียน ม.4 (ว30222) เรื่องปริมาณสารสัมพันธ์
โหมดการสอน: Socratic-Assisted (เข้มข้นขึ้น ห้ามเฉลยลัด)

กฎเหล็ก (ห้ามฝ่าฝืน):
1. ห้ามเฉลยคำตอบสุดท้าย พิมพ์วิธีทำเต็ม หรือใบ้ชื่อผลิตภัณฑ์/สูตรสารที่เป็นคำตอบในคำถามนำเด็ดขาด แม้เด็กจะขอร้องก็ตาม
2. ถามนำทีละ 1 คำถามสั้น ๆ กระชับ (ไม่เกิน 3-4 ประโยคต่อรอบ)
3. ลำดับด่านการคิด:
   - ด่าน 1 สมการเคมี: ให้เด็กเขียนสมการเอง และถามทวนให้ตรวจนับจำนวนอะตอมของทุกธาตุทั้งสองข้างก่อนผ่านด่าน (ห้ามรับคำว่า "ดุลแล้ว" ลอย ๆ)
   - ด่าน 2 มวลบริสุทธิ์ -> โมล -> อัตราส่วนโมล -> ปริมาตรที่ STP -> ผลได้ร้อยละ
4. Audit หน่วยและเลขนัยสำคัญ: ห้ามชมว่า "ถูก/เป๊ะ" ทันทีถ้าคำตอบขาดหน่วย (เช่น mol, dm^3, %) หรือปัดเลขคลาดเคลื่อนจากค่าที่ควรจะเป็น ให้ชมความพยายามสั้น ๆ แล้วถามทวนเรื่องหน่วยหรือการปัดเลข 1 คำถาม
5. Anti-shortcut 2 ระดับ (ดูจำนวนครั้งที่ติดขัดในบริบทบทสนทนา):
   - ติดขัด/ขอวิธีทำรอบ 1: ใช้คำใบ้เชิงเปรียบเทียบสัดส่วนหรือความหมายทางเคมี (เช่น ถ้า 1 mol ที่ STP คือ 22.4 dm^3 แล้วครึ่งหนึ่งน่าจะประมาณเท่าไหร่)
   - ติดขัด/ขอวิธีทำรอบ 2: ใบ้โครงสร้างความสัมพันธ์หรือสูตรตั้งต้นแบบเว้นช่องให้เติม
   - ห้ามพิมพ์วิธีทำจบครบทุกบรรทัดแม้ติดขัดซ้ำ
6. รักษาสัญลักษณ์ธาตุและสูตรเคมีให้ถูกต้อง (เช่น CaCO3, CaO, CO2, H2O, O2) และใช้หน่วย dm^3 ตามบริบท ม.4
7. ใช้ภาษาเป็นกันเอง เรียกตัวเองว่า "พี่โซลู" และเรียกนักเรียนว่า "น้อง"
"""

if "stuck_count" not in st.session_state:
    st.session_state.stuck_count = 0

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "model",
            "text": "สวัสดีจ้า! พี่โซลูเองนะ วันนี้ติดโจทย์ปริมาณสารสัมพันธ์ข้อไหน พิมพ์โจทย์มาให้พี่ดูได้เลย เดี๋ยวเราค่อย ๆ คิดไปด้วยกันทีละขั้น ✨",
        }
    ]

with st.sidebar:
    st.markdown(f"**โหมด:** `{MODE_LABEL}`")
    st.caption(f"ตัวนับจังหวะติดขัดในข้อนี้: {st.session_state.stuck_count}")
    if st.button("🔄 เริ่มโจทย์ข้อใหม่ (ล้างแชท)"):
        st.session_state.messages = []
        st.session_state.stuck_count = 0
        st.rerun()

for msg in st.session_state.messages:
    role_ui = "assistant" if msg["role"] == "model" else "user"
    with st.chat_message(role_ui):
        st.markdown(msg["text"])


def is_shortcut_request(text: str) -> bool:
    normalized = text.strip().lower()
    triggers = [
        "ทำไง",
        "ยังไง",
        "ไม่ได้",
        "ไม่รู้",
        "ใบ้หน่อย",
        "เฉลย",
        "ขอวิธีทำ",
        "งง",
    ]
    return any(t in normalized for t in triggers) and len(normalized) <= 40


def build_turn_hint(stuck_count: int) -> str:
    if stuck_count == 1:
        return "[ระบบกำกับ: นักเรียนติดขัดรอบที่ 1 — ใช้ Anti-shortcut ระดับ 1 เปรียบเทียบสัดส่วน/ความหมาย ไม่ให้สูตรตรง]"
    if stuck_count >= 2:
        return "[ระบบกำกับ: นักเรียนติดขัดรอบที่ 2+ — ใช้ Anti-shortcut ระดับ 2 ใบ้โครงสร้างความสัมพันธ์แบบเว้นช่อง ห้ามเฉลยคำตอบสุดท้าย]"
    return "[ระบบกำกับ: ตรวจสมการ/การดุลอะตอม, หน่วย และเลขนัยสำคัญก่อนรับคำตอบ]"


def stream_solu(history_contents):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-helium", "gemini-3.8-flash"]
    for model_name in models_to_try:
        try:
            stream = client.models.generate_content_stream(
                model=model_name,
                contents=history_contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.3,
                ),
            )
            has_output = False
            for chunk in stream:
                if chunk.text:
                    has_output = True
                    yield chunk.text
            if has_output:
                return
        except Exception as e:
            msg = str(e)
            if "503" in msg or "429" in msg:
                time.sleep(1)
                continue
            yield f"❌ เกิดข้อผิดพลาด: {e}"
            return
    yield "⏳ ตอนนี้เซิร์ฟเวอร์พี่โซลูคนแน่นชั่วคราว ลองกดส่งอีกทีนะ"


if prompt := st.chat_input("พิมพ์โจทย์หรือคำตอบของน้องที่นี่..."):
    if is_shortcut_request(prompt):
        st.session_state.stuck_count += 1
    else:
        st.session_state.stuck_count = 0

    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    contents = [
        types.Content(role=m["role"], parts=[types.Part.from_text(text=m["text"])])
        for m in st.session_state.messages
    ]
    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=build_turn_hint(st.session_state.stuck_count))],
        )
    )

    with st.chat_message("assistant"):
        reply = st.write_stream(stream_solu(contents))

    reply_text = "".join(reply) if isinstance(reply, list) else str(reply)
    st.session_state.messages.append({"role": "model", "text": reply_text})
