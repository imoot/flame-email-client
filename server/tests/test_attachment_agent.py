import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from server.attachment_agent import (
    _answer_document_query,
    _answer_image_query,
    run_attachment_agent,
)


async def test_document_rag_pipeline():
    mock_bytes = b"%PDF-fake content"
    mock_content_type = "application/pdf"
    mock_elements = [MagicMock(__str__=lambda s: "Revenue was $5M in Q3.")]
    mock_chunks = [MagicMock(__str__=lambda s: "Revenue was $5M in Q3.")]
    expected_answer = "Q3 revenue was $5M."

    with (
        patch("server.attachment_agent.partition", return_value=mock_elements),
        patch("server.attachment_agent.chunk_by_title", return_value=mock_chunks),
        patch("server.attachment_agent.FAISS") as mock_faiss,
        patch("server.attachment_agent.OpenAIEmbeddings"),
        patch("server.attachment_agent.ChatOpenAI"),
        patch("server.attachment_agent._build_rag_chain", return_value=MagicMock(ainvoke=AsyncMock(return_value=expected_answer))),
    ):
        mock_retriever = MagicMock()
        mock_faiss.from_documents.return_value.as_retriever.return_value = mock_retriever
        result = await _answer_document_query(mock_bytes, mock_content_type, "What was Q3 revenue?")
    assert result == expected_answer


async def test_image_multimodal_path():
    fake_png = b"\x89PNG\r\n"
    mock_response = MagicMock(content="The image shows a bar chart.")

    with patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = mock_response
        mock_llm_cls.return_value = mock_llm
        result = await _answer_image_query(fake_png, "image/png", "What does this chart show?")

    assert result == "The image shows a bar chart."
    call_args = mock_llm.ainvoke.call_args[0][0]
    image_block = call_args[0].content[1]
    assert image_block["type"] == "image_url"
    assert image_block["image_url"]["url"].startswith("data:image/png;base64,")


async def test_image_content_type_params_stripped():
    fake_jpeg = b"\xff\xd8\xff"
    mock_response = MagicMock(content="A portrait.")

    with patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls:
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = mock_response
        mock_llm_cls.return_value = mock_llm
        result = await _answer_image_query(fake_jpeg, 'image/jpeg; name="portrait.jpg"', "Describe this.")

    assert result == "A portrait."
    call_args = mock_llm.ainvoke.call_args[0][0]
    image_block = call_args[0].content[1]
    assert image_block["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_branch_routing_image():
    with patch("server.attachment_agent.nylas_client") as mock_nylas:
        mock_nylas.client.attachments.find.return_value.data.content_type = "image/jpeg"
        with (
            patch("server.attachment_agent.nylas_client.download_attachment", return_value=b"img"),
            patch(
                "server.attachment_agent._answer_image_query", new=AsyncMock(return_value="ok")
            ) as mock_img,
            patch(
                "server.attachment_agent._answer_document_query", new=AsyncMock(return_value="nope")
            ),
        ):
            await run_attachment_agent("att1", "msg1", "describe this")
        mock_img.assert_called_once()


async def test_branch_routing_pdf():
    with patch("server.attachment_agent.nylas_client") as mock_nylas:
        mock_nylas.client.attachments.find.return_value.data.content_type = "application/pdf"
        with (
            patch("server.attachment_agent.nylas_client.download_attachment", return_value=b"pdf"),
            patch(
                "server.attachment_agent._answer_image_query", new=AsyncMock(return_value="nope")
            ),
            patch(
                "server.attachment_agent._answer_document_query", new=AsyncMock(return_value="ok")
            ) as mock_doc,
        ):
            await run_attachment_agent("att1", "msg1", "summarize")
        mock_doc.assert_called_once()
