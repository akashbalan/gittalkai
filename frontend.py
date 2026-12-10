
import streamlit as st
import requests
import validators

API_URL = "http://127.0.0.1:5020"

st.title("GITTALK - Git Can Now Talk")

# Build nested repository structure
def build_tree(file_list):
    tree = {}

    for file_path in file_list:
        parts = file_path.split("/")
        current = tree

        for part in parts[:-1]:
            current = current.setdefault(part, {})

        current[parts[-1]] = None

    return tree


# Display repository files
def display_tree(structure, parent_path=""):

    for name, content in structure.items():

        full_path = f"{parent_path}/{name}" if parent_path else name

        if content is None:

            if st.button(f"📄 {name}", key=full_path):

                response = requests.post(
                    f"{API_URL}/file_summary",
                    json={"file_name": full_path},
                    timeout=120
                )

                if response.ok:
                    st.subheader(f"Summary: {full_path}")
                    st.write(response.json().get("file_summary"))
                else:
                    st.error(response.json().get("error"))

        else:
            with st.expander(f"📁 {name}"):
                display_tree(content, full_path)


# Repository URL
input_url = st.text_input(
    "Enter GitHub Repository URL",
    placeholder="https://github.com/user/repository"
)


# Index repository
if st.button("Index Repository"):

    if not validators.url(input_url):
        st.error("Invalid URL")

    elif not input_url.startswith("https://github.com/"):
        st.error("Please enter a GitHub repository URL")

    else:
        with st.spinner("Indexing repository..."):

            try:
                response = requests.post(
                    # f"{API_URL}/index",
                    "http://127.0.0.1:5020/index"
                    json={"repo_url": input_url},
                    timeout=300
                )

                if response.ok:
                    result = response.json()

                    st.session_state["file_list"] = result["file_list"]
                    st.success(result["message"])

                    st.write("Total Files:", result["total_files"])
                    st.write("Total Chunks:", result["total_chunks"])

                else:
                    st.error(response.json().get("error"))

            except requests.ConnectionError:
                st.error("Cannot connect to Flask backend. Start backend.py first.")

            except requests.RequestException as e:
                st.error(str(e))


# Display repository structure
if "file_list" in st.session_state:

    st.subheader("Repository Structure")

    tree = build_tree(st.session_state["file_list"])
    display_tree(tree)

    st.divider()

    # Repository summary
    if st.button("Generate Repository Summary"):

        with st.spinner("Generating summary..."):

            response = requests.get(
                f"{API_URL}/repo_summary",
                timeout=180
            )

            if response.ok:
                st.subheader("Repository Summary")
                st.write(response.json()["repo_summary"])
            else:
                st.error(response.json().get("error"))

    st.divider()

    # Ask questions
    st.subheader("Ask Questions About Your Repository")

    question = st.text_input(
        "Enter your question",
        placeholder="What does this project do?"
    )

    if st.button("Ask"):

        if question.strip():

            with st.spinner("Searching repository..."):

                response = requests.post(
                    f"{API_URL}/ask",
                    json={"question": question},
                    timeout=180
                )

                if response.ok:
                    st.write(response.json()["answer"])
                else:
                    st.error(response.json().get("error"))

        else:
            st.warning("Please enter a question.")