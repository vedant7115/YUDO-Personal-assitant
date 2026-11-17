"""
Text embeddings for semantic search. Runs locally with FastEmbed, so it needs
no API key and costs nothing per call.
"""
from fastembed import TextEmbedding

EMBEDDING_MODEL = "BAAI/bge-base-en-v1.5"  # 768 dimensions, matches vector(768) in the DB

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
    Outputs: list of 768 floats, matching the vector(768) column in embeddings.
    Model:   FastEmbed BAAI/bge-base-en-v1.5, runs locally.
    Cost:    $0 per call; the model loads once (~3-5 s), then ~50-150 ms per text on CPU.
    """
    vectors = list(get_embedding_model().embed([text]))
    return vectors[0].tolist()
