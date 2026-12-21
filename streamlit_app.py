import time
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="พี่โซลู (Solu)", page_icon="🧪")
st.title("🧪 พี่โซลู (Solu) - โค้ชเคมี ม.4")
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
2. ถามนำทีละ 1 คำถามสั้น ๆ กระชับ เข้าใจง่าย
3. พาเด็กไล่ทีละขั้น: วิเคราะห์สิ่งที่โจทย์ให้/ถาม -> เช็กการดุลสมการ -> แปลงหน่วยเป็นโมล -> เทียบอัตราส่วนโมล -> แปลงกลับเป็นหน่วยที่โจทย์ถาม
4. ถ้านักเรียนตอบผิด ให้ชมความพยายามและตั้งคำถามชี้จุดให้สังเกตเอง
5. รักษาสัญลักษณ์ธาตุและสูตรเคมีให้ถูกต้อง (เช่น H2O, CO2, O2)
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


def ask_solu(history_contents):
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=history_contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.3,
                ),
            )
            return response.text
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                time.sleep(5)
                continue
            return "⏳ ตอนนี้เพื่อน ๆ กำลังถามพี่โซลูพร้อมกันเยอะเลย รอสัก 5–10 วินาทีแล้วลองกดส่งใหม่อีกทีนะ!"


if prompt := st.chat_input("พิมพ์โจทย์หรือคำตอบของน้องที่นี่..."):
    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    contents = [
        types.Content(role=m["role"], parts=[types.Part.from_text(text=m["text"])])
        for m in st.session_state.messages
    ]

    with st.chat_message("assistant"):
        with st.spinner("พี่โซลูกำลังคิดคำถามให้..."):
            reply = ask_solu(contents)
            st.markdown(reply)

    st.session_state.messages.append({"role": "model", "text": reply})
