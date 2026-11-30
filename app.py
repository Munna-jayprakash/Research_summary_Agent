import os
import uuid
from history_utils import load_all_sessions, save_session, delete_session
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from ddgs import DDGS
import wikipedia
from pdf_utils import create_research_pdf

# Load environment variables
load_dotenv()

st.set_page_config(page_title="AI Web Research Agent", page_icon="🔍", layout="wide")
st.title("🔍 Intelligent Web Research & Summarization Agent")
st.markdown("Enter any topic to conduct live web research, inspect verified source citations, export a PDF report, and ask follow-up questions.")

# Initialize Gemini Client
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    st.error("GEMINI_API_KEY is missing! Please check your .env file.")
    st.stop()

@st.cache_resource
def get_gemini_client(key: str):
    return genai.Client(api_key=key)

client = get_gemini_client(api_key)

# --- 1. Initialize Session State ---
if "chat_session" not in st.session_state:
    st.session_state.chat_session = None
if "messages" not in st.session_state:
    st.session_state.messages = []
if "current_topic" not in st.session_state:
    st.session_state.current_topic = ""
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())

# Multi-Source Web Search (DuckDuckGo + Live News RSS + Wikipedia)
def search_web(query: str, max_results: int = 6) -> list:
    sources = []

    # 1. DuckDuckGo General Web Search
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=3):
                if r.get("href"):
                    sources.append({
                        "title": r.get("title", "Web Article"),
                        "uri": r.get("href", ""),
                        "snippet": r.get("body", "")
                    })
    except Exception:
        pass

    # 2. Live News Articles (via Google News RSS - Free, No API Key)
    try:
        encoded_q = urllib.parse.quote(query)
        rss_url = f"https://news.google.com/rss/search?q={encoded_q}&hl=en-IN&gl=IN&ceid=IN:en"
        req = urllib.request.urlopen(rss_url, timeout=5)
        root = ET.fromstring(req.read())
        for item in root.findall("./channel/item")[:3]:
            title = item.find("title").text if item.find("title") is not None else "News Report"
            link = item.find("link").text if item.find("link") is not None else ""
            if link:
                sources.append({
                    "title": f"News: {title}",
                    "uri": link,
                    "snippet": title
                })
    except Exception:
        pass

    # 3. Wikipedia Reference Articles
    try:
        for title in wikipedia.search(query, results=2):
            try:
                page = wikipedia.page(title, auto_suggest=False)
                sources.append({
                    "title": f"Wikipedia: {page.title}",
                    "uri": page.url,
                    "snippet": page.summary[:500]
                })
            except Exception:
                continue
    except Exception:
        pass

    return sources[:max_results]

    # 2. Fallback / Supplement with Wikipedia API if DDGS returns empty
    if len(sources) < 2:
        try:
            wiki_titles = wikipedia.search(query, results=3)
            for title in wiki_titles:
                try:
                    page = wikipedia.page(title, auto_suggest=False)
                    sources.append({
                        "title": f"Wikipedia: {page.title}",
                        "uri": page.url,
                        "snippet": page.summary[:600]
                    })
                except Exception:
                    continue
        except Exception:
            pass

    return sources
# Predefined Identity Response
CUSTOM_IDENTITY_ANSWER = (
    "I am an **Intelligent Web Research & Summarization Agent**, designed and built by **Munna Thakur**.\n\n"
    "I gather real-time information from multiple web sources, news feeds, and reference databases to deliver "
    "structured summaries with verified citations and downloadable PDF reports."
)

def check_identity_query(text: str) -> bool:
    q = text.lower().strip()
    triggers = [
        "who are you", "who made you", "who created you",
        "who built you", "who is your creator", "who developed you",
        "tum kaun ho", "kisne banaya"
    ]
    return any(t in q for t in triggers)

# Create Gemini Chat session with gemini-3.5-flash-lite
def init_new_chat(model_name="gemini-3.5-flash-lite", past_messages=None):
    gemini_history = []
    if past_messages:
        for m in past_messages:
            role = "user" if m["role"] == "user" else "model"
            gemini_history.append(
                types.Content(role=role, parts=[types.Part.from_text(text=m["content"])])
            )
    return client.chats.create(
        model=model_name,
        history=gemini_history,
        config=types.GenerateContentConfig(
            temperature=0.2,
            system_instruction=(
                "You are CipherLens, an Intelligent Multi-Domain Web Research & Summarization Agent "
                "created by Munna Thakur(MT). Maintain full continuity with past conversation history."
            )
        )
    )

def send_with_fallback(prompt: str):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    last_error = None

    for model_name in models_to_try:
        for attempt in range(2):
            try:
                # Re-initialize chat session with existing history so client is always active
                past_msgs = st.session_state.messages[:-1] if len(st.session_state.messages) > 1 else None
                chat = init_new_chat(model_name=model_name, past_messages=past_msgs)
                st.session_state.chat_session = chat
                return chat.send_message(prompt)
            except Exception as e:
                last_error = e
                err_str = str(e)
                if "503" in err_str or "429" in err_str or "closed" in err_str.lower():
                    time.sleep(2)
                    continue
                raise e
    raise last_error
# --- 2. Sidebar Controls ---
with st.sidebar:
    st.header("⚙️ Research Controls")
    detail_level = st.selectbox(
        "Initial Summary Depth",
        ["Concise Bullet Points", "Detailed Analytical Report", "Executive Brief"]
    )
    
    if st.button("🔄 Start New Research Topic", use_container_width=True):
        st.session_state.chat_session = None
        st.session_state.messages = []
        st.session_state.current_topic = ""
        st.rerun()

    st.divider()
    
    if st.session_state.messages:
        full_summary = ""
        all_sources = []
        seen_pdf_uris = set()

        for msg in st.session_state.messages:
            if msg["role"] == "user":
                full_summary += f"\n\n--- QUERY: {msg['content']} ---\n"
            else:
                full_summary += f"\n{msg['content']}\n"
                for src in msg.get("sources", []):
                    if src["uri"] not in seen_pdf_uris:
                        seen_pdf_uris.add(src["uri"])
                        all_sources.append(src)

        pdf_bytes = create_research_pdf(
            st.session_state.current_topic,
            full_summary.strip(),
            all_sources
        )
        st.download_button(
            label="📥 Download Full Report (PDF)",
            data=pdf_bytes,
            file_name=f"research_{st.session_state.current_topic[:20].replace(' ', '_')}.pdf",
            mime="application/pdf",
            use_container_width=True
        )
        st.divider()
st.subheader("📜 Saved Research History")
saved_sessions = load_all_sessions()

# Show newest sessions first
for sid, data in reversed(list(saved_sessions.items())):
    col1, col2 = st.columns([4, 1])
    with col1:
        if st.button(f"📄 {data['topic'][:28]}...", key=f"load_{sid}", use_container_width=True):
            st.session_state.session_id = sid
            st.session_state.current_topic = data["topic"]
            st.session_state.messages = data["messages"]
            st.session_state.chat_session = init_new_chat(past_messages=data["messages"])
            st.rerun()
    with col2:
        if st.button("🗑️", key=f"del_{sid}"):
            delete_session(sid)
            if st.session_state.session_id == sid:
                st.session_state.session_id = str(uuid.uuid4())
                st.session_state.messages = []
                st.session_state.current_topic = ""
                st.session_state.chat_session = None
            st.rerun()

# --- 3. Initial Research Input ---
if not st.session_state.messages:
    topic_input = st.text_input(
        "What topic would you like to research?",
        placeholder="e.g., Case study on cybercrime trends and prevention in Jamtara"
    )
    if st.button("Start Research", type="primary") and topic_input:
        st.session_state.current_topic = topic_input
        st.session_state.chat_session = init_new_chat()
        st.session_state.messages.append({"role": "user", "content": topic_input})

        with st.spinner("Searching the web and synthesizing report..."):
            try:
                sources = search_web(topic_input, max_results=5)
                if sources:
                    context_block = "\n".join(
                        [f"[{i}] {s['title']} ({s['uri']}): {s['snippet']}" for i, s in enumerate(sources, 1)]
                    )
                    citation_instruction = "Cite the numbered sources above using inline tags like [1], [2]."
                else:
                    context_block = "No external live snippets retrieved; use verified factual knowledge."
                    citation_instruction = ""
                
                initial_prompt = (
                    f"Topic: {topic_input}\n"
                    f"Format: {detail_level}\n\n"
                    f"Web Search Context:\n{context_block}\n\n"
                    f"Write a comprehensive, objective research summary with clear headings and key takeaways. {citation_instruction}"
                )

                response = st.session_state.chat_session.send_message(initial_prompt)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": response.text,
                    "sources": sources
                })
                st.rerun()
            except Exception as e:
                st.error(f"Error: {str(e)}")

# --- 4. Render Chat History & Follow-Up Input ---
else:
    st.caption(f"**Active Research Topic:** {st.session_state.current_topic}")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("sources"):
                with st.expander("🔗 Verified Source Citations", expanded=False):
                    for idx, src in enumerate(msg["sources"], 1):
                        st.markdown(f"**[{idx}]** [{src['title']}]({src['uri']})")

    if follow_up := st.chat_input("Ask a follow-up question on this topic..."):
        st.session_state.messages.append({"role": "user", "content": follow_up})
        with st.chat_message("user"):
            st.markdown(follow_up)

        with st.chat_message("assistant"):
            with st.spinner("Searching web and analyzing context..."):
                try:
                    sources = search_web(f"{st.session_state.current_topic} {follow_up}", max_results=4)
                    context_block = "\n".join(
                        [f"[{i}] {s['title']} ({s['uri']}): {s['snippet']}" for i, s in enumerate(sources, 1)]
                    ) if sources else "Use conversation context and verified knowledge."
                    
                    follow_up_prompt = (
                        f"Follow-up Question: {follow_up}\n\n"
                        f"Additional Web Search Context:\n{context_block}\n\n"
                        "Answer clearly and cite numbered sources if available."
                    )
                    
                    response = st.session_state.chat_session.send_message(follow_up_prompt)
                    st.markdown(response.text)
                    if sources:
                        with st.expander("🔗 Verified Source Citations", expanded=False):
                            for idx, src in enumerate(sources, 1):
                                st.markdown(f"**[{idx}]** [{src['title']}]({src['uri']})")

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": response.text,
                        "sources": sources
                    })
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {str(e)}")