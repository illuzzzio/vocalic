from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth import CurrentUser
from backend.app.main import delete_knowledge_document


class DeleteKnowledgeDocumentTests(IsolatedAsyncioTestCase):
    @patch("backend.app.main._owned_agent", new_callable=AsyncMock)
    async def test_deletes_owned_document(self, owned_agent: AsyncMock) -> None:
        agent_id = uuid4()
        document_id = uuid4()
        document = object()
        session = AsyncMock(spec=AsyncSession)
        session.scalar.return_value = document

        response = await delete_knowledge_document(
            agent_id,
            document_id,
            CurrentUser(id="user-123"),
            session,
        )

        self.assertEqual(response.status_code, 204)
        owned_agent.assert_awaited_once()
        session.delete.assert_awaited_once_with(document)
        session.commit.assert_awaited_once()

    @patch("backend.app.main._owned_agent", new_callable=AsyncMock)
    async def test_returns_not_found_for_missing_document(self, owned_agent: AsyncMock) -> None:
        session = AsyncMock(spec=AsyncSession)
        session.scalar.return_value = None

        with self.assertRaises(HTTPException) as raised:
            await delete_knowledge_document(
                uuid4(),
                uuid4(),
                CurrentUser(id="user-123"),
                session,
            )

        self.assertEqual(raised.exception.status_code, 404)
        owned_agent.assert_awaited_once()
        session.delete.assert_not_awaited()
        session.commit.assert_not_awaited()
