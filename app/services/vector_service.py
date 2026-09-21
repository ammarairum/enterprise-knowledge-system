import chromadb
from sentence_transformers import SentenceTransformer


model = SentenceTransformer("all-MiniLM-L6-v2")

client = chromadb.PersistentClient(path="chroma_db")

collection = client.get_or_create_collection(
    name="company_policies"
)


def store_chunks(chunks):

    ids = []
    documents = []
    embeddings = []
    metadatas = []

    for chunk in chunks:
        text = chunk["text"]

        embedding = model.encode(text).tolist()

        source = chunk["source"]
        safe_source = source.replace(".pdf", "").replace(" ", "_")

        vector_id = f"{safe_source}_chunk_{chunk['chunk_id']}"

        ids.append(vector_id)
        documents.append(text)
        embeddings.append(embedding)

        metadatas.append({
            "page": chunk["page"],
            "source": chunk["source"],
            "chunk_id": chunk["chunk_id"]
        })
    
    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas
    )
    
    return len(ids)

def search_chunks(query, n_results=3):

    query_embedding = model.encode(query)
    query_embedding = query_embedding.tolist()

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results
    )

    return results

def filter_relevant_chunks(results, max_distance=1.30):

    relevant_chunks = []

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]
    ids = results["ids"][0]

    for chunk_id, document, metadata, distance in zip(
        ids, documents, metadatas, distances
    ):

        if distance <= max_distance:

            relevant_chunks.append({
                "chunk_id": chunk_id,
                "text": document,
                "metadata": metadata,
                "distance": distance
            })

    return relevant_chunks

def get_collection_count():
    return collection.count()
