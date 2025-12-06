"""
Base Agent

Provides common LLM initialization and chain creation utilities
for all policy agents with intelligent rate limit handling.
"""
from typing import Type, TypeVar, Any
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from utils.rate_limit import RateLimitHandler

T = TypeVar("T", bound=BaseModel)

"""
gpt-4o-mini is faster, but always misses rules -> multiple iterations
gpt-4.1-mini is fast and smart
gpt-5-nano doesn't work ???
"""
DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_TEMPERATURE = 0.2


class BaseAgent:
    """Base class for all policy agents with shared LLM initialization and rate limit handling."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        temperature: float = DEFAULT_TEMPERATURE,
        max_retries: int = 5,
        base_wait: float = 1.0,
        max_wait: float = 60.0,
    ):
        self.model_name = model_name
        self.temperature = temperature
        self.llm = ChatOpenAI(
            model=model_name,
            temperature=temperature,
            timeout=(5, 30),  # (connect_timeout, read_timeout) in seconds; -> To fit in the 5 minutes req.
        )
        # Initialize rate limit handler with configurable parameters
        self.rate_limit_handler = RateLimitHandler(
            max_retries=max_retries,
            base_wait=base_wait,
            max_wait=max_wait,
        )

    def create_chain(
        self,
        output_schema: Type[T],
        system_prompt: str,
        user_prompt: str
    ):
        """
        Create a chain with structured output.

        Note: This chain does NOT have built-in retry logic.
        Use invoke_with_retry() to invoke chains with rate limit handling.

        Args:
            output_schema: Pydantic model for structured output
            system_prompt: System prompt template
            user_prompt: User prompt template

        Returns:
            A chain that produces structured output
        """
        structured_llm = self.llm.with_structured_output(output_schema)
        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("human", user_prompt)
        ])
        return prompt | structured_llm

    def invoke_with_retry(self, chain, input_dict: dict[str, Any]) -> Any:
        """
        Invoke a chain with rate limit retry handling.

        This method wraps chain.invoke() with intelligent retry logic that:
        - Parses wait times from API rate limit error messages
        - Applies exponential backoff for subsequent attempts
        - Logs retry attempts for debugging

        Args:
            chain: The LangChain chain to invoke
            input_dict: Input dictionary to pass to chain.invoke()

        Returns:
            The result of chain.invoke(input_dict)

        Raises:
            RateLimitError: If all retries are exhausted
            Other exceptions: Pass through non-retryable exceptions
        """
        return self.rate_limit_handler.execute_with_retry(
            chain.invoke,
            input_dict
        )