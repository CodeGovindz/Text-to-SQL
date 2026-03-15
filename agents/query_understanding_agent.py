"""
Query Understanding Agent for Text-to-SQL Agentic System.

This module provides the QueryUnderstandingAgent that analyzes natural language
queries and extracts structured intent information including entities, filters,
aggregations, and sorting requirements.
"""

import json
from dataclasses import dataclass
from typing import List, Optional
from openai import AzureOpenAI

from config.settings import Settings
from utils.logger import setup_logger


logger = setup_logger(__name__)


@dataclass
class FilterCondition:
    """
    Represents a filter condition in a query.
    
    Attributes:
        column: The column name to filter on
        operator: The comparison operator (=, >, <, >=, <=, LIKE, IN)
        value: The value to compare against
    """
    column: str
    operator: str
    value: any


@dataclass
class SortInfo:
    """
    Represents sorting information in a query.
    
    Attributes:
        column: The column name to sort by
        direction: The sort direction (ASC or DESC)
    """
    column: str
    direction: str


@dataclass
class QueryIntent:
    """
    Structured representation of query intent.
    
    Attributes:
        tables: List of table names referenced in the query
        columns: List of column names to retrieve
        filters: List of filter conditions to apply
        aggregations: List of aggregation functions (COUNT, SUM, AVG, etc.)
        sorting: Optional sorting information
        is_ambiguous: Whether the query is ambiguous and needs clarification
        clarification_needed: Optional message explaining what clarification is needed
    """
    tables: List[str]
    columns: List[str]
    filters: List[FilterCondition]
    aggregations: List[str]
    sorting: Optional[SortInfo]
    is_ambiguous: bool
    clarification_needed: Optional[str]


class QueryUnderstandingAgent:
    """
    Agent that analyzes natural language queries and extracts structured intent.
    
    This agent uses Azure OpenAI to parse user queries and identify requested
    entities, filters, aggregations, and sorting requirements. It uses temperature 0
    for deterministic output and returns structured intent information.
    """
    
    def __init__(self, llm_client: AzureOpenAI, settings: Settings):
        """
        Initialize the Query Understanding Agent.
        
        Args:
            llm_client: Azure OpenAI client for LLM operations
            settings: System configuration settings
        """
        self.llm_client = llm_client
        self.settings = settings
        logger.info("QueryUnderstandingAgent initialized")
    
    def analyze_query(self, query: str, schema_context: str = "") -> QueryIntent:
        """
        Analyze a natural language query and extract structured intent.
        
        This method uses the LLM to parse the user's query and identify:
        - Which tables are being queried
        - Which columns are requested
        - What filters should be applied
        - What aggregations are needed
        - How results should be sorted
        - Whether the query is ambiguous
        
        Args:
            query: The natural language query from the user
            schema_context: Optional schema context with available tables and columns
        
        Returns:
            QueryIntent: Structured intent information
        
        Raises:
            Exception: If LLM call fails or response cannot be parsed
        """
        logger.info(f"Analyzing query: {query}")
        
        # Create system prompt defining role as query analyzer
        system_prompt = self._create_system_prompt(schema_context)
        
        # Create user prompt with the query
        user_prompt = f"""Analyze this natural language query and extract structured intent:

Query: {query}

Return a JSON object with the following structure:
{{
    "tables": ["list of table names"],
    "columns": ["list of column names"],
    "filters": [
        {{"column": "column_name", "operator": "=|>|<|>=|<=|LIKE|IN", "value": "filter_value"}}
    ],
    "aggregations": ["COUNT|SUM|AVG|MIN|MAX"],
    "sorting": {{"column": "column_name", "direction": "ASC|DESC"}} or null,
    "is_ambiguous": true or false,
    "clarification_needed": "explanation of ambiguity" or null
}}

Important:
- Only include tables and columns that are mentioned in the schema context
- When user asks for "all customers" or "all orders", include the main identifying columns (name, email, city for customers; product_name, quantity, price for orders)
- Only mark as ambiguous if the query has TRULY unclear intent (e.g., "recent orders" without timeframe, "expensive products" without price threshold)
- DO NOT mark as ambiguous just because column selection could vary - make reasonable defaults
- Provide a clear clarification_needed message only if the query is genuinely unclear
- Use standard SQL operators for filters
- Return only the JSON object, no additional text"""
        
        max_retries = 3
        base_delay = 1.0  # seconds
        
        for attempt in range(max_retries):
            try:
                # Call LLM with temperature 0 for deterministic output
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
                
                # Parse JSON response
                intent_data = json.loads(response_text)
                
                # Convert to QueryIntent object
                query_intent = self._parse_intent_data(intent_data)
                
                logger.info(f"Parsed intent: tables={query_intent.tables}, "
                           f"columns={query_intent.columns}, "
                           f"is_ambiguous={query_intent.is_ambiguous}")
                
                return query_intent
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse LLM response as JSON: {e}", exc_info=True)
                # Return a default intent indicating ambiguity
                return QueryIntent(
                    tables=[],
                    columns=[],
                    filters=[],
                    aggregations=[],
                    sorting=None,
                    is_ambiguous=True,
                    clarification_needed="Unable to understand the query. Please rephrase."
                )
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
                        f"Transient error during query analysis (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay} seconds...",
                        exc_info=True
                    )
                    time.sleep(delay)
                else:
                    # Permanent error or max retries reached
                    logger.error(f"Error analyzing query: {e}", exc_info=True)
                    raise
        
        # Should not reach here, but just in case
        logger.error("Failed to analyze query: max retries exceeded", exc_info=True)
        raise Exception("Failed to analyze query after maximum retry attempts")
    
    def _create_system_prompt(self, schema_context: str) -> str:
        """
        Create the system prompt for the query analyzer.
        
        Args:
            schema_context: Schema context with available tables and columns
        
        Returns:
            str: System prompt defining the agent's role
        """
        prompt = """You are a query analyzer for a Text-to-SQL system. Your role is to analyze natural language queries and extract structured intent information.

Your responsibilities:
1. Identify which database tables are being queried
2. Identify which columns are being requested
3. Extract filter conditions (WHERE clauses)
4. Identify aggregation functions (COUNT, SUM, AVG, MIN, MAX)
5. Identify sorting requirements (ORDER BY)
6. Detect truly ambiguous queries that need clarification

Guidelines:
- Only reference tables and columns that exist in the provided schema context
- Be precise about filter operators (=, >, <, >=, <=, LIKE, IN)
- When users ask for "all customers" or "all orders", include reasonable default columns (name, email, city for customers)
- Only mark queries as ambiguous if they have genuinely unclear intent (e.g., "recent" without timeframe, "expensive" without threshold)
- DO NOT mark queries as ambiguous just because column selection could vary - make reasonable defaults
- Provide clear clarification messages only for truly ambiguous queries
- Return responses in valid JSON format only"""
        
        if schema_context:
            prompt += f"\n\nAvailable Schema:\n{schema_context}"
        
        return prompt
    
    def _parse_intent_data(self, intent_data: dict) -> QueryIntent:
        """
        Parse intent data from JSON into QueryIntent object.
        
        Args:
            intent_data: Dictionary containing intent information
        
        Returns:
            QueryIntent: Structured intent object
        """
        # Parse filters
        filters = []
        for filter_data in intent_data.get("filters", []):
            filters.append(FilterCondition(
                column=filter_data.get("column", ""),
                operator=filter_data.get("operator", "="),
                value=filter_data.get("value")
            ))
        
        # Parse sorting
        sorting = None
        sorting_data = intent_data.get("sorting")
        if sorting_data:
            sorting = SortInfo(
                column=sorting_data.get("column", ""),
                direction=sorting_data.get("direction", "ASC")
            )
        
        # Create QueryIntent object
        return QueryIntent(
            tables=intent_data.get("tables", []),
            columns=intent_data.get("columns", []),
            filters=filters,
            aggregations=intent_data.get("aggregations", []),
            sorting=sorting,
            is_ambiguous=intent_data.get("is_ambiguous", False),
            clarification_needed=intent_data.get("clarification_needed")
        )
