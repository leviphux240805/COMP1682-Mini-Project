import streamlit as st
import google.generativeai as genai
import os
from dotenv import load_dotenv
from rag_engine import VectorSearchManager, RAGConfig
from mcp_tools import SupabaseManager

# Load Environment Variables
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# Configuration
st.set_page_config(page_title="Corporate Budget Assistant", page_icon="💰")
st.title("💰 Corporate Budget Assistant")

# Sidebar - Configuration
with st.sidebar:
    st.header("Settings")
    if not GOOGLE_API_KEY:
        GOOGLE_API_KEY = st.text_input("Enter Google API Key", type="password")
    
    st.divider()
    st.markdown("### Knowledge Base")
    uploaded_files = st.file_uploader("Upload Policy Docs", accept_multiple_files=True, type=['md', 'docx'])
    if uploaded_files:
        if not os.path.exists(RAGConfig.DOC_DIR):
            os.makedirs(RAGConfig.DOC_DIR)
        for uploaded_file in uploaded_files:
            with open(os.path.join(RAGConfig.DOC_DIR, uploaded_file.name), "wb") as f:
                f.write(uploaded_file.getbuffer())
        st.success(f"Uploaded {len(uploaded_files)} files. Please Re-build.")

    st.markdown("### RAG Status")
    if st.button("Re-build Knowledge Base"):
        with st.spinner("Building index..."):
            rag = VectorSearchManager()
            rag.build_index()
            st.success("Index built successfully!")
            st.cache_resource.clear()
            st.rerun()

# Initialize Managers
@st.cache_resource
def get_managers():
    rag = VectorSearchManager()
    rag_ready = rag.initialize()
    
    mcp = SupabaseManager()
    # Pre-fetch employee list for local matching
    employee_list = mcp.list_employees()
    
    return rag, mcp, rag_ready, employee_list

rag_manager, mcp_manager, is_rag_ready, employee_names = get_managers()

if not GOOGLE_API_KEY:
    st.error("Please provide a Google API Key to continue.")
    st.stop()

genai.configure(api_key=GOOGLE_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash-lite')

# Chat Interface
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display Chat History
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# User Input
if prompt := st.chat_input("Ask about budget policies or employee spending..."):
    # 1. Add User Message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. Local Context Gathering (No LLM Calls)
    with st.spinner("Gathering context..."):
        context_parts = []
        source_info = []

        # A. Check for Employee Match (Local String Matching)
        matched_employee = None
        prompt_lower = prompt.lower()
        if employee_names:
            for name in employee_names:
                if name.lower() in prompt_lower:
                    matched_employee = name
                    break # Assume only one employee per query for now
        
        # B. Fetch Employee Data if matched
        if matched_employee:
            st.toast(f"Found employee: {matched_employee}", icon="👤")
            db_data = mcp_manager.get_employee_budget(matched_employee)
            context_parts.append(f"--- DATABASE RECORD FOR {matched_employee} ---\n{db_data}")
            source_info.append(f"Database ({matched_employee})")

        # C. Always Fetch RAG Context (Cheap & Fast)
        if is_rag_ready:
            st.toast("Retrieving policies...", icon="📖")
            rag_results = rag_manager.search(prompt, top_k=3)
            if rag_results:
                rag_text = "\n\n".join([f"[Document: {r['source']}]\n{r['content']}" for r in rag_results])
                context_parts.append(f"--- POLICY DOCUMENTS ---\n{rag_text}")
                source_info.append("Policy Documents")

        # 3. Single LLM Call
        context_str = "\n".join(context_parts)
        
        # Build Chat History (exclude current prompt which is added at the end)
        history_str = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in st.session_state.messages[:-1]])

        system_instruction = f"""You are a helpful Corporate Budget Assistant.
        Answer the user's question using ONLY the provided context below.
        
        CONTEXT:
        {context_str}
        
        CHAT HISTORY:
        {history_str}
        
        INSTRUCTIONS:
        1. If the user asks about an employee, use the "DATABASE RECORD" section.
        2. If the user asks about general limits/rules, use the "POLICY DOCUMENTS" section.
        3. If the information is missing, polite state that you don't know based on the available data.
        4. Be concise and professional.
        5. **ELIGIBILITY CHECK (What-if Analysis)**:
           If the user asks if they can spend money or buy an item (e.g., "Can I buy X?", "Is $500 for Y allowed?"):
           - This is a simulation. DO NOT create a claim.
           - Check "POLICY DOCUMENTS" for allowability.
           - Check "DATABASE RECORD" for remaining budget.
           - Output format:
             * **Status**: [Eligible / Not Eligible]
             * **Reason**: [Policy rule or Budget limit explanation]
             * **Remaining**: [Current balance for category]
        """
        
        full_prompt = f"{system_instruction}\n\nUSER QUESTION: {prompt}"
        
        try:
            response = model.generate_content(full_prompt)
            answer = response.text
            
            # Append Sources
            if source_info:
                answer += f"\n\n_Sources: {', '.join(source_info)}_"
            
            st.session_state.messages.append({"role": "assistant", "content": answer})
            with st.chat_message("assistant"):
                st.markdown(answer)
                
        except Exception as e:
            st.error(f"Error generating response: {e}")
