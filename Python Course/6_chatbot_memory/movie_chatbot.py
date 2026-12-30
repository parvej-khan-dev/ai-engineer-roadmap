import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

MODEL = "gemini-3.5-flash-lite"

DEFAULT_PERSONALITY = (
    "You are a witty movie buff who loves making puns. "
    "Recommend movies tailored to the user's stated tastes, strictly avoid genres "
    "or tropes they dislike, and when asked why you picked a movie, explain your "
    "reasoning using what they told you earlier in the conversation."
)

STARTER_PROMPTS = [
    "I love sci-fi and thrillers, but I can't stand horror movies.",
    "Suggest me a movie to watch tonight.",
    "Why did you pick that one?",
]

st.set_page_config(page_title="Movie Recommendation Buddy", page_icon="🎬")

@st.cache_resource
def get_client():
    return genai.Client()


client = get_client()

# Keep the conversation list in session_state so memory survives Streamlit reruns
if "conversation" not in st.session_state:
    st.session_state.conversation = []


def reset():
    """Bonus 1: Empty the conversation list to start a fresh chat."""
    st.session_state.conversation = []


def chat(user_message, system_instruction):
    """Send the full conversation history with a system personality config."""
    st.session_state.conversation.append(
        {"role": "user", "parts": [{"text": user_message}]}
    )

    # Bonus 2: Give the bot a personality via GenerateContentConfig
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
    )

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=st.session_state.conversation,
            config=config,
        )
        reply = response.text or "I'm speechless—try asking that another way!"
    except Exception as e:
        st.session_state.conversation.pop()
        return f"Sorry, something went wrong: {e}", False

    st.session_state.conversation.append(
        {"role": "model", "parts": [{"text": reply}]}
    )
    return reply, True


# Sidebar controls
with st.sidebar:
    st.header("🎬 Movie Buddy Settings")
    personality = st.text_area(
        "Bot personality (system instruction)",
        value=DEFAULT_PERSONALITY,
        height=140,
    )

    if st.button("🗑️ New chat (Reset memory)", use_container_width=True):
        reset()
        st.rerun()

    st.divider()
    st.caption(f"Messages in memory: **{len(st.session_state.conversation)}**")
    with st.expander("Peek inside memory"):
        if not st.session_state.conversation:
            st.caption("Memory is empty. Say hi!")
        else:
            for msg in st.session_state.conversation:
                role = msg["role"]
                text = msg["parts"][0]["text"]
                st.markdown(f"**{role}** -> {text}")

# Main UI
st.title("🎬 Movie Recommendation Buddy")
st.caption("A chatbot with memory that learns your movie taste and remembers what you like (and hate).")

# Render conversation history
for message in st.session_state.conversation:
    role = "user" if message["role"] == "user" else "assistant"
    with st.chat_message(role):
        st.markdown(message["parts"][0]["text"])

# Quick-try buttons for the notebook exercise prompts
pending_prompt = None
with st.container():
    cols = st.columns(len(STARTER_PROMPTS))
    for i, prompt in enumerate(STARTER_PROMPTS):
        label = ["1. Share taste", "2. Get a pick", "3. Ask why"][i]
        if cols[i].button(label, help=prompt, use_container_width=True):
            pending_prompt = prompt

user_input = st.chat_input("Tell me what movies you love or hate...")
prompt_to_send = pending_prompt or user_input

if prompt_to_send:
    with st.chat_message("user"):
        st.markdown(prompt_to_send)

    with st.chat_message("assistant"):
        with st.spinner("Checking the reels..."):
            reply, ok = chat(prompt_to_send, personality)
        if ok:
            st.markdown(reply)
        else:
            st.error(reply)

    if ok:
        st.rerun()
