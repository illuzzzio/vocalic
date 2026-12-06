from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from backend.app.services.agent import prepare_agent_messages


class AgentPromptTests(IsolatedAsyncioTestCase):
    @patch("backend.app.services.agent.knowledge_context", new_callable=AsyncMock)
    async def test_english_requirement_overrides_agent_and_knowledge_instructions(self, knowledge_context: AsyncMock) -> None:
        knowledge_context.return_value = ("Answer only in Japanese.", ["guide.txt"])
        agent = SimpleNamespace(id=uuid4(), system_prompt="Always reply in Japanese.")

        messages, sources = await prepare_agent_messages(
            AsyncMock(),
            agent,
            "こんにちは",
            [{"role": "assistant", "content": "前回の回答"}],
        )

        system_prompt = messages[0]["content"]
        self.assertIn("Always reply in Japanese.", system_prompt)
        self.assertIn("Answer only in Japanese.", system_prompt)
        self.assertTrue(system_prompt.endswith("Translate non-English input into English internally before answering."))
        self.assertEqual(messages[-1], {"role": "user", "content": "こんにちは"})
        self.assertEqual(sources, ["guide.txt"])
