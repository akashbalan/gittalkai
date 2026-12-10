from flask import Flask, request, jsonify
import os
from dotenv import load_dotenv
from github import Github
from urllib.parse import urlparse

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_groq import ChatGroq

load_dotenv()

app = Flask(__name__)  

groq_api_key = os.getenv("GROQ_API_KEY")
github_token = os.getenv("GITHUB_ACCESS_TOKEN")

llm = ChatGroq(
    groq_api_key=groq_api_key,
    model="llama-3.1-8b-instant"
)

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

repo = None
vectorstore = None
retriever = None
repo_docs = []
file_map = {}


# Fetch all repository files recursively
def load_all_files(repo, path=""):
    documents = []
    contents = repo.get_contents(path)

    for content in contents:

        if content.type == "dir":
            documents.extend(load_all_files(repo, content.path))

        elif content.type == "file":
            try:
                # Skip very large files
                if content.size > 1000000:
                    continue

                file_data = content.decoded_content.decode("utf-8")

                file_map[content.path] = file_data

                documents.append(
                    Document(
                        page_content=file_data,
                        metadata={"source": content.path}
                    )
                )

            except (UnicodeDecodeError, Exception):
                continue

    return documents


# Index repository
@app.route("/index", methods=["POST"])
def index_repo():
    global repo, vectorstore, retriever, repo_docs, file_map

    data = request.get_json(silent=True) or {}
    # x=data["A"]
    # y=data.get("A","")
    # {"repo_url":"http://gitjll"}
    repo_url = data.get("repo_url", "").strip()

    if not repo_url:
        return jsonify({"error": "Repository URL required"}), 400

    try:
        parsed_url = urlparse(repo_url)

        if parsed_url.hostname != "github.com":
            return jsonify({"error": "Enter a valid GitHub URL"}), 400
        #url=https://github.com/GURPREETKAURJETHRA/Multi-PDFs_ChatApp_AI-Agent.git
        parts = parsed_url.path.strip("/").split("/")
        #parts=["GURPREETKAURJETHRA","Multi-PDFs_ChatApp_AI-Agent"]
        # a="45"
        # len(a)
        if len(parts) != 2:
            return jsonify({"error": "Invalid repository URL"}), 400

        owner_repo = "/".join(parts)  .removesuffix(".git")
        #owner_repo="GURPREETKAURJETHRA/Multi-PDFs_ChatApp_AI-Agent"

        github = Github(github_token)
        repo = github.get_repo(owner_repo)

        file_map = {}
        repo_docs = []

        repo_docs = load_all_files(repo)

        if not repo_docs:
            return jsonify({"error": "No readable files found"}), 400

        # Split documents into chunks
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200
        )

        split_docs = splitter.split_documents(repo_docs)

        vectorstore = FAISS.from_documents(
            split_docs,
            embeddings
        )

        retriever = vectorstore.as_retriever(
            search_kwargs={"k": 4}
        )

        return jsonify({
            "message": "Repository indexed successfully!",
            "total_files": len(repo_docs),
            "total_chunks": len(split_docs),
            "file_list": list(file_map.keys())
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Generate complete repository summary
@app.route("/repo_summary", methods=["GET"])
def repo_summary():

    if not repo_docs:
        return jsonify({"error": "Repository not indexed"}), 400

    combined_text = "\n\n".join(
        [
            f"FILE: {doc.metadata['source']}\n{doc.page_content}"
            for doc in repo_docs
        ]
    )

    response = llm.invoke(f"""
You are a senior software engineer.

Summarize this repository.

Explain:
- What the project does
- Main components
- Architecture
- How files interact

Repository Code:
{combined_text[:30000]}
""")

    return jsonify({
        "repo_summary": response.content
    })


# Generate individual file summary
@app.route("/file_summary", methods=["POST"])
def file_summary():

    data = request.get_json(silent=True) or {}
    file_name = data.get("file_name")

    if file_name not in file_map:
        return jsonify({"error": "File not found"}), 404

    file_code = file_map[file_name]

    response = llm.invoke(f"""
You are a senior software engineer.

Explain what this file does.

File Name: {file_name}

Code:
{file_code}
""")

    return jsonify({
        "file_summary": response.content
    })


# Ask questions using RAG
@app.route("/ask", methods=["POST"])
def ask_question():

    if retriever is None:
        return jsonify({"error": "Repository not indexed"}), 400

    data = request.get_json(silent=True) or {}
    question = data.get("question", "").strip()

    if not question:
        return jsonify({"error": "Question required"}), 400

    prompt = ChatPromptTemplate.from_template("""
Answer the question using ONLY the repository context.

If the answer is not available in the context, say so.

Question:
{question}

Context:
{context}
""")

    rag_chain = (
        {
            "context": retriever,
            "question": RunnablePassthrough()
        }
        | prompt
        | llm
    )

    response = rag_chain.invoke(question)

    return jsonify({
        "answer": response.content
    })


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Welcome to GITTALK API"
    })


if __name__ == "__main__":
    app.run(debug=True, port=5020)
