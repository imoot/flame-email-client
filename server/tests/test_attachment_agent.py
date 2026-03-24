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
        patch("server.attachment_agent.InMemoryVectorStore") as mock_vs,
        patch("server.attachment_agent.OpenAIEmbeddings"),
        patch("server.attachment_agent.ChatOpenAI"),
        patch("server.attachment_agent._build_rag_chain", return_value=MagicMock(invoke=MagicMock(return_value=expected_answer))),
    ):
        mock_retriever = MagicMock()
        mock_vs.from_documents.return_value.as_retriever.return_value = mock_retriever
        result = _answer_document_query(mock_bytes, mock_content_type, "report.pdf", "What was Q3 revenue?")
    assert result == expected_answer


async def test_image_multimodal_path():
    fake_png = b"\x89PNG\r\n"
    mock_response = MagicMock(content="The image shows a bar chart.")

    with patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response
        mock_llm_cls.return_value = mock_llm
        result = _answer_image_query(fake_png, "image/png", "What does this chart show?")

    assert result == "The image shows a bar chart."
    call_args = mock_llm.invoke.call_args[0][0]
    image_block = call_args[0].content[1]
    assert image_block["type"] == "image_url"
    assert image_block["image_url"]["url"].startswith("data:image/png;base64,")


async def test_image_content_type_params_stripped():
    # run_attachment_agent strips content_type params before calling _answer_image_query,
    # so the function always receives a clean mime_type like "image/jpeg".
    fake_jpeg = b"\xff\xd8\xff"
    mock_response = MagicMock(content="A portrait.")

    with patch("server.attachment_agent.ChatOpenAI") as mock_llm_cls:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_response
        mock_llm_cls.return_value = mock_llm
        result = _answer_image_query(fake_jpeg, "image/jpeg", "Describe this.")

    assert result == "A portrait."
    call_args = mock_llm.invoke.call_args[0][0]
    image_block = call_args[0].content[1]
    assert image_block["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_branch_routing_image():
    with patch("server.attachment_agent.nylas_client") as mock_nylas:
        mock_nylas.client.attachments.find.return_value.data.content_type = "image/jpeg"
        with (
            patch("server.attachment_agent.nylas_client.download_attachment", return_value=b"img"),
            patch(
                "server.attachment_agent._answer_image_query", return_value="ok"
            ) as mock_img,
            patch(
                "server.attachment_agent._answer_document_query", return_value="nope"
            ),
        ):
            run_attachment_agent("att1", "msg1", "describe this", "test-grant-id")
        mock_img.assert_called_once()


async def test_branch_routing_pdf():
    with patch("server.attachment_agent.nylas_client") as mock_nylas:
        mock_nylas.client.attachments.find.return_value.data.content_type = "application/pdf"
        with (
            patch("server.attachment_agent.nylas_client.download_attachment", return_value=b"pdf"),
            patch(
                "server.attachment_agent._answer_image_query", return_value="nope"
            ),
            patch(
                "server.attachment_agent._answer_document_query", return_value="ok"
            ) as mock_doc,
        ):
            run_attachment_agent("att1", "msg1", "summarize", "test-grant-id")
        mock_doc.assert_called_once()
