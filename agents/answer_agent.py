"""
Answer Agent for Text-to-SQL Agentic System.

This module provides the AnswerAgent that converts SQL query results into
natural language responses. It summarizes data with counts and insights,
indicates truncation when applicable, and handles empty results appropriately.
"""

import json
from typing import List, Dict, Any
from openai import AzureOpenAI

from config.settings import Settings
from utils.logger import setup_logger


logger = setup_logger(__name__)


class AnswerAgent:
    """
    Agent that converts SQL results to natural language responses.
    
    This agent uses Azure OpenAI to generate conversational, insightful
    responses from query results. It limits input to the first 50 rows,
    indicates truncation when applicable, and handles empty results with
    appropriate messages.
    """
    
    def __init__(self, llm_client: AzureOpenAI, settings: Settings):
        """
        Initialize the Answer Agent.
        
        Args:
            llm_client: Azure OpenAI client for LLM operations
            settings: System configuration settings
        """
        self.llm_client = llm_client
        self.settings = settings
        logger.info("AnswerAgent initialized")
    
    def generate_answer(self, query: str, sql: str, results: List[Dict[str, Any]], 
                       is_truncated: bool) -> str:
        """
        Generate a natural language answer from SQL query results.
        
        This method converts structured query results into a conversational
        response that summarizes the data with relevant insights. It:
        - Limits input to first 50 rows maximum
        - Indicates when results are truncated
        - Handles empty results with appropriate messages
        - Provides conversational, insightful responses
        
        Args:
            query: The original natural language query from the user
            sql: The SQL query that was executed
            results: List of result rows (dictionaries with column-value pairs)
            is_truncated: Whether the results exceed 50 rows
        
        Returns:
            str: Natural language response summarizing the results
        
        Raises:
            Exception: If LLM call fails
        """
        logger.info(f"Generating answer for query: {query}")
        logger.info(f"Result count: {len(results)}, is_truncated: {is_truncated}")
        
        # Handle empty results
        if not results or len(results) == 0:
            logger.info("No results found, returning empty results message")
            return self._generate_empty_results_message(query)
        
        # Limit to first 50 rows maximum
        limited_results = results[:self.settings.MAX_ANSWER_ROWS]
        actual_truncated = is_truncated or len(results) > self.settings.MAX_ANSWER_ROWS
        
        logger.info(f"Using {len(limited_results)} rows for answer generation")
        
        # Create system prompt defining role as data analyst
        system_prompt = self._create_system_prompt()
        
        # Create user prompt with query, SQL, and results
        user_prompt = self._create_user_prompt(query, sql, limited_results, actual_truncated)
        
        max_retries = 3
        base_delay = 1.0  # seconds
        
        for attempt in range(max_retries):
            try:
                # Call LLM to generate natural language response
                response = self.llm_client.chat.completions.create(
                    model=self.settings.AZURE_OPENAI_DEPLOYMENT,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=self.settings.LLM_TEMPERATURE,
                    max_tokens=1000
                )
                
                # Extract response content
                answer = response.choices[0].message.content.strip()
                logger.info(f"Generated answer: {answer[:100]}...")
                
                return answer
                
            except Exception as e:
                # Check if this is a transient error (rate limit, network issue)
                error_str = str(e).lower()
                is_transient = any(
                    keyword in error_str 
                    for keyword in ['rate limit', 'timeout', 'connection', 'network', 'throttl']
                )
                
                if is_transient and attempt < max_retries - 1:
                    # Exponential backoff
                    import time
                    delay = base_delay * (2 ** attempt)
                    logger.warning(
                        f"Transient error during answer generation (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay} seconds...",
                        exc_info=True
                    )
                    time.sleep(delay)
                else:
                    # Permanent error or max retries reached
                    logger.error(f"Error generating answer: {e}", exc_info=True)
                    raise
        
        # Should not reach here, but just in case
        logger.error("Failed to generate answer: max retries exceeded", exc_info=True)
        raise Exception("Failed to generate answer after maximum retry attempts")
    
    def _create_system_prompt(self) -> str:
        """
        Create the system prompt for the answer generator.
        
        Returns:
            str: System prompt defining the agent's role as data analyst
        """
        return """You are a data analyst assistant for a Text-to-SQL system. Your role is to convert SQL query results into clear, conversational natural language responses.

Your responsibilities:
1. Summarize query results in a natural, conversational tone
2. Provide relevant insights, counts, and data points
3. Highlight interesting patterns or findings in the data
4. Be concise but informative
5. Use proper formatting for readability (bullet points, numbers, etc.)
6. Indicate when results are truncated or limited

Guidelines:
- Write in a friendly, professional tone
- Focus on answering the user's original question
- Include specific data points and numbers from the results
- If results are truncated, clearly mention this at the end
- For empty results, explain that no matching data was found
- Do not include SQL syntax or technical jargon in your response
- Do not apologize or use phrases like "I'm sorry" or "Unfortunately"
- Be direct and factual"""
    
    def _create_user_prompt(self, query: str, sql: str, results: List[Dict[str, Any]], 
                           is_truncated: bool) -> str:
        """
        Create the user prompt with query, SQL, and results.
        
        Args:
            query: The original natural language query
            sql: The SQL query that was executed
            results: List of result rows (limited to 50)
            is_truncated: Whether results are truncated
        
        Returns:
            str: User prompt with all context for answer generation
        """
        # Format results as JSON for clarity
        results_json = json.dumps(results, indent=2, default=str)
        
        prompt = f"""Generate a natural language answer for the following query and results:

Original Question: {query}

SQL Query Executed:
{sql}

Results ({len(results)} rows):
{results_json}
"""
        
        if is_truncated:
            prompt += f"\nNote: Results are limited to the first {self.settings.MAX_ANSWER_ROWS} rows. The full result set contains more data."
        
        prompt += """

Please provide a clear, conversational response that:
1. Directly answers the user's question
2. Summarizes the key findings from the data
3. Includes relevant counts, totals, or statistics
4. Mentions if results are truncated (if applicable)
5. Is easy to understand for non-technical users

Response:"""
        
        return prompt
    
    def _generate_empty_results_message(self, query: str) -> str:
        """
        Generate an appropriate message for empty results.
        
        Args:
            query: The original natural language query
        
        Returns:
            str: Message explaining that no matching data was found
        """
        return f"No matching data was found for your query: '{query}'. This could mean:\n\n" \
               "• The specified criteria don't match any records in the database\n" \
               "• The tables or columns referenced don't contain the requested information\n" \
               "• The filters applied are too restrictive\n\n" \
               "Try adjusting your query or using different search criteria."
