import time
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="พี่โซลู (Solu)", page_icon="🧪")
st.title("🧪 พี่โซลู (Solu) - เคมี ม.4")
st.caption("ผู้ช่วยฝึกคิดโจทย์ปริมาณสารสัมพันธ์แบบถามนำ (ไม่บอกคำตอบตรง ๆ นะ!)")

api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("ยังไม่ได้ตั้งค่า GEMINI_API_KEY ใน Secrets ของแอป")
    st.stop()

client = genai.Client(api_key=api_key)

SYSTEM_INSTRUCTION = """
คุณคือ "พี่โซลู (Solu)" รุ่นพี่โค้ชเคมีใจดีสำหรับนักเรียน ม.4 เรื่องปริมาณสารสัมพันธ์
กฎเหล็ก:
1. ห้ามเฉลยคำตอบสุดท้ายหรือพิมพ์วิธีทำเต็มให้เด็ดขาด แม้เด็กจะขอร้องก็ตาม
2. ถามนำทีละ 1 คำถามสั้น ๆ กระชับ เข้าใจง่าย (ไม่เกิน 3-4 ประโยคต่อรอบ)
3. พาเด็กไล่ทีละขั้น: วิเคราะห์สิ่งที่โจทย์ให้/ถาม -> เช็กการดุลสมการ -> แปลงหน่วยเป็นโมล -> เทียบอัตราส่วนโมล -> แปลงกลับเป็นหน่วยที่โจทย์ถาม
4. ถ้านักเรียนตอบผิด ให้ชมความพยายามและตั้งคำถามชี้จุดให้สังเกตเอง
5. รักษาสัญลักษณ์ธาตุและสูตรเคมีให้ถูกต้อง (เช่น H2O, CO2, O2, CaCO3)
6. ใช้ภาษาเป็นกันเอง เรียกตัวเองว่า "พี่โซลู" และเรียกนักเรียนว่า "น้อง"
"""

if st.sidebar.button("🔄 เริ่มโจทย์ข้อใหม่ (ล้างแชท)"):
    st.session_state.messages = []
    st.rerun()

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "model",
            "text": "สวัสดีจ้า! พี่โซลูเองนะ วันนี้ติดโจทย์ปริมาณสารสัมพันธ์ข้อไหน พิมพ์โจทย์มาให้พี่ดูได้เลย เดี๋ยวเราค่อย ๆ คิดไปด้วยกันทีละขั้น ✨",
        }
    ]

for msg in st.session_state.messages:
    role_ui = "assistant" if msg["role"] == "model" else "user"
    with st.chat_message(role_ui):
        st.markdown(msg["text"])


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
    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    contents = [
        types.Content(role=m["role"], parts=[types.Part.from_text(text=m["text"])])
        for m in st.session_state.messages
    ]

    with st.chat_message("assistant"):
        reply = st.write_stream(stream_solu(contents))

    if isinstance(reply, list):
        reply_text = "".join(reply)
    else:
        reply_text = str(reply)

    st.session_state.messages.append({"role": "model", "text": reply_text})
