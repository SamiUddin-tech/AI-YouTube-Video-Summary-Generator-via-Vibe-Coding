import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.proxies import GenericProxyConfig
from urllib.parse import urlparse, parse_qs

# ---------- Page setup and API key box ----------
st.set_page_config(page_title="YouTube Summarizer", page_icon="🎬")
st.title("🎬 YouTube Video Summarizer")

st.sidebar.header("Configuration")
api_key = st.sidebar.text_input("Enter your Groq API key", type="password")
st.sidebar.caption("Get a free key at console.groq.com")
proxy_url = st.sidebar.text_input(
    "Proxy URL (optional)",
    placeholder="http://user:pass@host:port",
    help="Only needed if YouTube blocks your connection.",
)

# ---------- Memory for the app ----------
for key, default in {"transcript": "", "summary": "", "chat": []}.items():
    if key not in st.session_state:
        st.session_state[key] = default


# ---------- Getting the transcript from a link ----------
def get_video_id(url):
    parsed = urlparse(url)
    if parsed.hostname == "youtu.be":
        return parsed.path[1:]
    if parsed.path.startswith(("/shorts/", "/embed/")):
        return parsed.path.split("/")[2]
    return parse_qs(parsed.query).get("v", [None])[0]


def get_transcript(url):
    video_id = get_video_id(url)
    if not video_id:
        raise ValueError("Could not find a video ID in that link.")
    if proxy_url.strip():
        proxy = GenericProxyConfig(http_url=proxy_url.strip(), https_url=proxy_url.strip())
        api = YouTubeTranscriptApi(proxy_config=proxy)
    else:
        api = YouTubeTranscriptApi()
    fetched = api.fetch(video_id)
    return " ".join(snippet.text for snippet in fetched)


# ---------- Talking to Groq ----------
MODEL = "llama-3.3-70b-versatile"
MAX_CHARS = 15000


def ask_groq(messages):
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL, messages=messages, temperature=0.3
    )
    return response.choices[0].message.content


# ---------- Summary prompt ----------
def summarize(transcript):
    prompt = f"""Summarize this video transcript in exactly this format:

## Overview
(2-3 sentences)

## Key Points
(5-7 short bullet points)

## Conclusion
(2-3 sentences)

Transcript:
{transcript[:MAX_CHARS]}"""
    return ask_groq([{"role": "user", "content": prompt}])


# ---------- Input area ----------
mode = st.radio("Input type", ["YouTube link", "Pasted transcript"], horizontal=True)
if mode == "YouTube link":
    user_input = st.text_input("Paste the YouTube link")
else:
    user_input = st.text_area("Paste the transcript", height=200)

if st.button("Summarize"):
    if not api_key:
        st.error("Please enter your Groq API key in the sidebar.")
    elif not user_input.strip():
        st.error("Please provide a link or transcript.")
    else:
        try:
            with st.spinner("Working on it..."):
                text = (
                    get_transcript(user_input)
                    if mode == "YouTube link"
                    else user_input
                )
                st.session_state.transcript = text
                st.session_state.summary = summarize(text)
                st.session_state.chat = []
        except Exception as e:
            st.error(f"Something went wrong: {str(e)[:300]}")
            if mode == "YouTube link":
                st.info(
                    "If YouTube is blocking your connection, choose "
                    "'Pasted transcript' above and paste the video's transcript "
                    "(YouTube: ...more > Show transcript)."
                )

# ---------- Summary and follow-up chat ----------
if st.session_state.summary:
    st.markdown(st.session_state.summary)
    st.divider()
    st.subheader("💬 Ask about the video")

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    question = st.chat_input("Ask a follow-up question...")
    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        system = {
            "role": "system",
            "content": "Answer using only this video transcript. "
            "If the answer isn't in it, say so.\n\nTranscript:\n"
            + st.session_state.transcript[:MAX_CHARS],
        }
        with st.spinner("Thinking..."):
            answer = ask_groq([system] + st.session_state.chat)
        st.session_state.chat.append({"role": "assistant", "content": answer})
        st.rerun()
