import os
from groq import Groq
from dotenv import load_dotenv
from fastembed import TextEmbedding

load_dotenv()

# Lazy-loaded FastEmbed model
_embedding_model = None


def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        # We use bge-base-en-v1.5 to match the 768 dimensionality previously used by Gemini
        _embedding_model = TextEmbedding(model_name="BAAI/bge-base-en-v1.5")
    return _embedding_model


# Initialize Groq for Generation
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY must be set in .env")

groq_client = Groq(api_key=GROQ_API_KEY)

# Configurable Groq Model with startup check
GROQ_MODEL = os.getenv("GROQ_MODEL")
if not GROQ_MODEL or not GROQ_MODEL.strip():
    import logging
    logging.getLogger("uvicorn.error").error("GROQ_MODEL environment variable is unset or empty! Defaulting to 'openai/gpt-oss-120b'.")
    GROQ_MODEL = "openai/gpt-oss-120b"


def generate_embedding(text: str) -> list[float]:
    """
    Turn text into a vector for semantic search.

    Inputs:  text (any length; the model truncates past ~512 tokens).
    Outputs: list of 768 floats, matching the vector(768) column in embeddings.
    Model:   FastEmbed BAAI/bge-base-en-v1.5, runs locally (replaced Gemini
             because of rate limits and credit issues).
    Cost:    $0 per call; the model loads once (~3-5 s), then ~50-150 ms per text on CPU.
    """
    model = get_embedding_model()
    embeddings = list(model.embed([text]))
    # Convert numpy array to list of floats
    return embeddings[0].tolist()


def generate_response(query: str, context: str) -> str:
    """
    Generate a RAG-grounded response using Groq (GROQ_MODEL).
    """
    system_prompt = (
        "You are YUDO, an advanced personal AI assistant. "
        "You have access to the user's private memory/context. "
        "If the context contains relevant information, use it to answer. "
        "If the context is empty or irrelevant to the query, answer the query as a helpful, friendly AI assistant."
    )
    
    context_section = f"Context:\n{context}\n\n" if context.strip() else ""
    full_prompt = f"{system_prompt}\n\n{context_section}User Query: {query}"

    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "user", "content": full_prompt}
        ]
    )
    return response.choices[0].message.content


def process_notes(query: str, notes_context: str) -> str:
    """
    Perform summarization, reasoning, or math based on user notes using Groq (GROQ_MODEL).
    """
    prompt = (
        f"You are YUDO, a personal AI assistant.\n"
        f"Perform the user's requested action (summarization, reasoning, or math) based purely on the notes.\n\n"
        f"Notes:\n{notes_context}\n\nUser Query: {query}\n\nAnswer clearly and concisely."
    )
    
    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )
    return response.choices[0].message.content

