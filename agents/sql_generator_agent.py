"""
SQL Generator Agent for Text-to-SQL Agentic System.

This module provides the SQLGeneratorAgent that generates T-SQL SELECT statements
from structured query intent and schema context. It ensures all generated SQL is
read-only with proper TOP limits and uses only tables/columns from the schema.
"""

import re
from openai import AzureOpenAI

from config.settings import Settings
from utils.logger import setup_logger


logger = setup_logger(__name__)


class SQLGeneratorAgent:
    """
    Agent that generates T-SQL SELECT statements from intent and schema.
    
    This agent uses Azure OpenAI to generate valid T-SQL queries based on
    structured query intent and schema context. It uses temperature 0 for
    deterministic generation and ensures all queries are SELECT-only with
    TOP 500 limits.
    """
    
    def __init__(self, llm_client: AzureOpenAI, settings: Settings):
        """
        Initialize the SQL Generator Agent.
        
        Args:
            llm_client: Azure OpenAI client for LLM operations
            settings: System configuration settings
        """
        self.llm_client = llm_client
        self.settings = settings
        logger.info("SQLGeneratorAgent initialized")
    
    def generate_sql(self, intent, schema_context: str) -> str:
        """
        Generate a T-SQL SELECT statement from query intent and schema.
        
        This method uses the LLM to generate valid T-SQL that:
        - Uses only tables and columns from the schema context
        - Is a SELECT-only statement
        - Includes a TOP 500 limit
        - Uses proper JOINs, WHERE clauses, and aggregations
        
        Args:
            intent: QueryIntent object with structured query information
            schema_context: Schema context with available tables and columns
        
        Returns:
            str: Generated T-SQL SELECT statement
        
        Raises:
            Exception: If LLM call fails or SQL cannot be extracted
        """
        logger.info(f"Generating SQL for intent: tables={intent.tables}, "
                   f"columns={intent.columns}, filters={len(intent.filters)}")
        
        # Create system prompt defining role as T-SQL expert
        system_prompt = self._create_system_prompt(schema_context)
        
        # Create user prompt with intent details
        user_prompt = self._create_user_prompt(intent)
        
        max_retries = 3
        base_delay = 1.0  # seconds
        
        for attempt in range(max_retries):
            try:
                # Call LLM with temperature 0 for deterministic generation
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
                response_text = response.choices[0].message.content.strip()
                logger.info(f"LLM response: {response_text}")
                
                # Parse and extract SQL statement
                sql = self._extract_sql(response_text)
                
                logger.info(f"Generated SQL: {sql}")
                
                return sql
                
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
                        f"Transient error during SQL generation (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay} seconds...",
                        exc_info=True
                    )
                    time.sleep(delay)
                else:
                    # Permanent error or max retries reached
                    logger.error(f"Error generating SQL: {e}", exc_info=True)
                    raise
        
        # Should not reach here, but just in case
        logger.error("Failed to generate SQL: max retries exceeded", exc_info=True)
        raise Exception("Failed to generate SQL after maximum retry attempts")
    
    def _create_system_prompt(self, schema_context: str) -> str:
        """
        Create the system prompt for the SQL generator.
        
        Args:
            schema_context: Schema context with available tables and columns
        
        Returns:
            str: System prompt defining the agent's role
        """
        prompt = f"""You are a T-SQL expert for a Text-to-SQL system. Your role is to generate valid T-SQL SELECT statements based on query intent and database schema.

Your responsibilities:
1. Generate syntactically correct T-SQL SELECT statements
2. Use ONLY tables and columns from the provided schema context
3. Apply appropriate JOINs when multiple tables are involved
4. Include WHERE clauses for filters
5. Use aggregate functions (COUNT, SUM, AVG, MIN, MAX) when requested
6. Apply ORDER BY clauses for sorting
7. ALWAYS include TOP 500 to limit results

CRITICAL CALCULATION RULES for this database:
- Order total value = quantity * price (never use price alone)
- SUM(o.quantity * o.price) for total revenue or total customer spend
- AVG(o.quantity * o.price) for average order value
- orders.product_name = products.name is the JOIN condition between orders and products
- Always CAST(order_date AS DATE) when comparing dates
- order_date is stored as datetime not date — never compare raw datetime to a date string

Critical rules:
- Generate ONLY SELECT statements - no INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, GRANT, REVOKE, EXEC, or EXECUTE
- ALWAYS include "TOP 500" in the SELECT clause
- Use proper T-SQL syntax (not MySQL or PostgreSQL)
- Use square brackets for table/column names with spaces or special characters
- Return ONLY the SQL statement without explanations, comments, or markdown formatting
- Do not include semicolons at the end

Available Schema:
{schema_context}"""
        
        return prompt
    
    def _create_user_prompt(self, intent) -> str:
        """
        Create the user prompt with intent details.
        
        Args:
            intent: QueryIntent object with structured query information
        
        Returns:
            str: User prompt with intent details
        """
        prompt = "Generate a T-SQL SELECT statement for the following query intent:\n\n"
        
        # Add tables
        if intent.tables:
            prompt += f"Tables: {', '.join(intent.tables)}\n"
        
        # Add columns
        if intent.columns:
            prompt += f"Columns: {', '.join(intent.columns)}\n"
        else:
            prompt += "Columns: * (all columns)\n"
        
        # Add filters
        if intent.filters:
            prompt += "Filters:\n"
            for f in intent.filters:
                prompt += f"  - {f.column} {f.operator} {f.value}\n"
        
        # Add aggregations
        if intent.aggregations:
            prompt += f"Aggregations: {', '.join(intent.aggregations)}\n"
        
        # Add sorting
        if intent.sorting:
            prompt += f"Sorting: {intent.sorting.column} {intent.sorting.direction}\n"
        
        prompt += "\nRemember:\n"
        prompt += "- Include TOP 500 in the SELECT clause\n"
        prompt += "- Use only SELECT statements\n"
        prompt += "- Return only the SQL statement without explanations\n"
        prompt += "- Use proper T-SQL syntax\n"
        
        return prompt
    
    def _extract_sql(self, response_text: str) -> str:
        """
        Extract SQL statement from LLM response.
        
        The LLM might return the SQL with markdown formatting or extra text.
        This method extracts the clean SQL statement.
        
        Args:
            response_text: Raw response from LLM
        
        Returns:
            str: Extracted SQL statement
        """
        # Remove markdown code blocks if present
        sql = response_text
        
        # Check for markdown SQL code blocks
        code_block_pattern = r'```(?:sql)?\s*(.*?)\s*```'
        code_block_match = re.search(code_block_pattern, sql, re.DOTALL | re.IGNORECASE)
        if code_block_match:
            sql = code_block_match.group(1)
        
        # Remove any leading/trailing whitespace
        sql = sql.strip()
        
        # Remove trailing semicolon if present
        if sql.endswith(';'):
            sql = sql[:-1].strip()
        
        return sql
