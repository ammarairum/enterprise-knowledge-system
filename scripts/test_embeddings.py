from sentence_transformers import SentenceTransformer
from sentence_transformers import util

model = SentenceTransformer("all-MiniLM-L6-v2")

sentence_1 = "Employees receive 25 days of annual leave."

sentence_2 = "Staff members are entitled to vacation days."

sentence_3 = "Employees must use strong passwords."

embedding_1 = model.encode(sentence_1)
embedding_2 = model.encode(sentence_2)
embedding_3 = model.encode(sentence_3)

similarity_1_2 = util.cos_sim(embedding_1, embedding_2)
similarity_1_3 = util.cos_sim(embedding_1, embedding_3)


print("Leave vs Vacation:", similarity_1_2)
print("Leave vs Password:", similarity_1_3)