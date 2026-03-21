import base64
import io
import os

from dotenv import load_dotenv
from langchain_core.documents import Document
from loguru import logger
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from unstructured.partition.auto import partition
from unstructured.chunking.title import chunk_by_title

from server import nylas_client

load_dotenv(override=True)


async def run_attachment_agent(attachment_id: str, message_id: str, query: str) -> str:
    logger.debug(f"attachment_agent: starting | attachment_id={attachment_id} message_id={message_id}")

    attachment_meta = nylas_client.client.attachments.find(
        nylas_client.GRANT_ID,
        attachment_id,
        query_params={"message_id": message_id},
    )
    logger.debug("attachment_agent: attachments.find done")

    content_type = attachment_meta.data.content_type
    logger.debug(f"attachment_agent: content_type={content_type}")

    attachment_bytes = nylas_client.download_attachment(attachment_id, message_id)
    logger.debug(f"attachment_agent: download_attachment done | size={len(attachment_bytes)} bytes")

    if content_type.startswith("image/"):
        return await _answer_image_query(attachment_bytes, content_type, query)
    else:
        return await _answer_document_query(attachment_bytes, content_type, query)


async def _answer_image_query(image_bytes: bytes, content_type: str, query: str) -> str:
    logger.debug(f"attachment_agent: image query | size={len(image_bytes)} bytes")
    b64 = base64.b64encode(image_bytes).decode()
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    response = await llm.ainvoke([
        HumanMessage(content=[
            {"type": "text", "text": query},
            {"type": "image_url", "image_url": {"url": f"data:{content_type.split(';')[0].strip()};base64,{b64}"}},
        ])
    ])
    logger.debug("attachment_agent: image LLM done")
    logger.debug(f"attachment_agent: response={response.content}")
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
    logger.debug(f"attachment_agent: partition done | elements={len(elements)}")

    chunks = chunk_by_title(elements, max_characters=1000)
    logger.debug(f"attachment_agent: chunk_by_title done | chunks={len(chunks)}")

    docs = [Document(page_content=str(chunk)) for chunk in chunks]

    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = await InMemoryVectorStore.afrom_documents(docs, embeddings)
    logger.debug("attachment_agent: InMemoryVectorStore.afrom_documents done")

    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})
    chain = _build_rag_chain(retriever)

    result = await chain.ainvoke(query)
    logger.debug("attachment_agent: chain.ainvoke done")
    logger.debug(f"attachment_agent: response={result}")

    return result
