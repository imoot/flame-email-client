import base64
import io
import os

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_community.vectorstores import FAISS
from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from unstructured.partition.auto import partition
from unstructured.chunking.title import chunk_by_title

from server import nylas_client

load_dotenv(override=True)


async def run_attachment_agent(attachment_id: str, message_id: str, query: str) -> str:
    attachment_meta = nylas_client.client.attachments.find(
        identifier=nylas_client.GRANT_ID,
        attachment_id=attachment_id,
        query_params={"message_id": message_id},
    )
    content_type = attachment_meta.data.content_type

    attachment_bytes = nylas_client.download_attachment(attachment_id, message_id)

    if content_type.startswith("image/"):
        return await _answer_image_query(attachment_bytes, content_type, query)
    else:
        return await _answer_document_query(attachment_bytes, content_type, query)


async def _answer_image_query(image_bytes: bytes, content_type: str, query: str) -> str:
    b64 = base64.b64encode(image_bytes).decode()
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    response = await llm.ainvoke([
        HumanMessage(content=[
            {"type": "text", "text": query},
            {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64}"}},
        ])
    ])
    return response.content


def _build_rag_chain(retriever):
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    prompt = ChatPromptTemplate.from_template("""
        Answer the user's question based on the following document context.
        If the context does not contain the answer, say so.

        Context:
        {context}

        Question: {question}
    """)
    chain = (
        {"context": retriever, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain


async def _answer_document_query(doc_bytes: bytes, content_type: str, query: str) -> str:
    file_stream = io.BytesIO(doc_bytes)
    elements = partition(file=file_stream, content_type=content_type)
    chunks = chunk_by_title(elements, max_characters=1000)
    docs = [Document(page_content=str(chunk)) for chunk in chunks]

    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = FAISS.from_documents(docs, embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

    chain = _build_rag_chain(retriever)
    return await chain.ainvoke(query)
