"""
Text embeddings for semantic search. Runs locally with FastEmbed, so it needs
no API key and costs nothing per call.
"""
from fastembed import TextEmbedding

# 384 dimensions, matches vector(384) in the DB (migrations 0008-0009).
# Chosen over bge-base (768 dims) because bge-base peaked at 542 MB RAM, above
# Render's 512 MB free instance; bge-small peaked at 278 MB (measured 2026-11-30).
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMS = 384

# Loaded on first use (takes a few seconds), then reused for every request.
_embedding_model = None


def get_embedding_model() -> TextEmbedding:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL)
    return _embedding_model


def generate_embedding(text: str) -> list[float]:
    """
    Turn text into a vector for semantic search.

    Inputs:  text (any length; the model truncates past ~512 tokens).
    Outputs: list of 384 floats, matching the vector(384) column in embeddings.
    Model:   FastEmbed BAAI/bge-small-en-v1.5 (quantized ONNX), runs locally.
    Cost:    $0 per call; the model loads once (~2 s), then ~90 ms per 1,000-char chunk on CPU.
    """
    vectors = list(get_embedding_model().embed([text]))
    return vectors[0].tolist()
