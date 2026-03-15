"""
SQL Validator Agent for Text-to-SQL Agentic System.

This module provides the SQLValidatorAgent that validates SQL statements for
security and read-only compliance. It implements multiple layers of validation
including regex pattern matching and LLM-based validation to ensure only safe
SELECT queries are executed.
"""

import re
from dataclasses import dataclass
from typing import List, Optional
from openai import AzureOpenAI

from config.settings import Settings
from utils.logger import setup_logger


logger = setup_logger(__name__)


@dataclass
class ValidationResult:
    """
    Result of SQL validation.
    
    Attributes:
        is_valid: Whether the SQL passed all validation checks
        validated_sql: The validated SQL statement (if valid)
        error_message: Error message explaining validation failure (if invalid)
        violations: List of specific security violations detected
    """
    is_valid: bool
    validated_sql: Optional[str]
    error_message: Optional[str]
    violations: List[str]


class SQLValidatorAgent:
    """
    Agent that validates SQL for security and read-only compliance.
    
    This agent implements defense-in-depth validation using both regex patterns
    and LLM-based validation to ensure only safe SELECT queries are executed.
    It rejects write operations, SQL injection patterns, stored procedures,
    multiple statements, and SQL comments.
    """
    
    # Write operation keywords to reject
    WRITE_KEYWORDS = [
        'INSERT', 'UPDATE', 'DELETE', 'DROP', 'ALTER', 'TRUNCATE',
        'EXEC', 'EXECUTE', 'CREATE', 'GRANT', 'REVOKE'
    ]
    
    # Stored procedure prefixes to reject
    STORED_PROC_PATTERNS = ['xp_', 'sp_']
    
    def __init__(self, llm_client: AzureOpenAI, settings: Settings):
        """
        Initialize the SQL Validator Agent.
        
        Args:
            llm_client: Azure OpenAI client for LLM-based validation
            settings: System configuration settings
        """
        self.llm_client = llm_client
        self.settings = settings
        logger.info("SQLValidatorAgent initialized")
    
    def validate_sql(self, sql: str) -> ValidationResult:
        """
        Validate SQL statement for security and read-only compliance.
        
        Performs multiple validation checks:
        1. Verifies SQL starts with SELECT (case-insensitive)
        2. Rejects write operation keywords
        3. Rejects stored procedure patterns
        4. Rejects multiple statements (semicolon check)
        5. Rejects SQL comments
        6. Uses LLM-based validation for additional safety
        
        Args:
            sql: The SQL statement to validate
        
        Returns:
            ValidationResult: Validation result with status and any violations
        """
        logger.info(f"Validating SQL: {sql[:100]}...")
        
        violations = []
        
        # Normalize SQL for checking (strip whitespace, convert to uppercase for checks)
        sql_stripped = sql.strip()
        sql_upper = sql_stripped.upper()
        
        # Check 1: Must start with SELECT
        if not sql_upper.startswith('SELECT'):
            violations.append("SQL must start with SELECT statement")
            logger.warning("Validation failed: SQL does not start with SELECT")
        
        # Check 2: Reject write operation keywords
        for keyword in self.WRITE_KEYWORDS:
            # Use word boundary regex to avoid false positives
            pattern = r'\b' + re.escape(keyword) + r'\b'
            if re.search(pattern, sql_upper):
                violations.append(f"SQL contains write operation: {keyword}")
                logger.warning(f"Validation failed: Found write operation keyword: {keyword}")
        
        # Check 3: Reject stored procedure patterns
        for proc_pattern in self.STORED_PROC_PATTERNS:
            # Check for stored procedure calls (case-insensitive)
            pattern = r'\b' + re.escape(proc_pattern)
            if re.search(pattern, sql, re.IGNORECASE):
                violations.append(f"SQL contains stored procedure call: {proc_pattern}")
                logger.warning(f"Validation failed: Found stored procedure pattern: {proc_pattern}")
        
        # Check 4: Reject multiple statements (semicolon check)
        # Remove trailing semicolon if present, then check for any remaining semicolons
        sql_no_trailing = sql_stripped.rstrip(';')
        if ';' in sql_no_trailing:
            violations.append("SQL contains multiple statements (semicolon detected)")
            logger.warning("Validation failed: Multiple statements detected")
        
        # Check 5: Reject SQL comments
        # Check for single-line comments (--)
        if '--' in sql:
            violations.append("SQL contains comment pattern: --")
            logger.warning("Validation failed: Single-line comment detected")
        
        # Check for multi-line comments (/* */)
        if '/*' in sql or '*/' in sql:
            violations.append("SQL contains comment pattern: /* */")
            logger.warning("Validation failed: Multi-line comment detected")
        
        # If regex validation found violations, return failure
        if violations:
            error_message = "Security validation failed: " + "; ".join(violations)
            logger.info(f"Validation result: FAILED - {len(violations)} violations")
            return ValidationResult(
                is_valid=False,
                validated_sql=None,
                error_message=error_message,
                violations=violations
            )
        
        # Perform LLM-based validation for additional safety
        try:
            llm_validation = self._llm_validate(sql)
        except Exception as e:
            logger.error(f"LLM validation encountered an error: {e}", exc_info=True)
            # On error, fail safe - reject the SQL
            llm_validation = {
                'is_valid': False,
                'reason': 'LLM validation failed due to error',
                'violations': ['LLM validation error']
            }
        
        if not llm_validation['is_valid']:
            violations.extend(llm_validation['violations'])
            error_message = "LLM validation failed: " + llm_validation['reason']
            logger.info(f"Validation result: FAILED - LLM validation rejected SQL")
            return ValidationResult(
                is_valid=False,
                validated_sql=None,
                error_message=error_message,
                violations=violations
            )
        
        # All validation passed
        logger.info("Validation result: PASSED")
        return ValidationResult(
            is_valid=True,
            validated_sql=sql_stripped,
            error_message=None,
            violations=[]
        )
    
    def _llm_validate(self, sql: str) -> dict:
        """
        Perform LLM-based validation of SQL statement.
        
        Uses the LLM to perform additional validation checks that might
        catch obfuscated or complex malicious patterns that regex might miss.
        Implements retry logic with exponential backoff for transient errors.
        
        Args:
            sql: The SQL statement to validate
        
        Returns:
            dict: Validation result with is_valid, reason, and violations
        """
        system_prompt = """You are a SQL security validator. Your role is to validate that SQL statements are safe, read-only SELECT queries.

IMPORTANT: The following are ALLOWED and SAFE in SELECT queries:
- GROUP BY clauses
- HAVING clauses
- JOIN operations (INNER JOIN, LEFT JOIN, RIGHT JOIN)
- Aggregate functions (SUM, COUNT, AVG, MIN, MAX)
- Subqueries
- Common Table Expressions (CTEs with WITH clause)
- WHERE conditions
- ORDER BY clauses
- TOP/LIMIT clauses

Your responsibilities:
1. Verify the SQL is a SELECT statement
2. Ensure there are no write operations (INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, GRANT, REVOKE, EXEC, EXECUTE)
3. Ensure there are no stored procedure calls (xp_, sp_ prefixes)
4. Ensure there are no multiple statements
5. Ensure there are no SQL injection attempts or malicious patterns
6. Ensure there are no comments (-- or /* */)

Return a JSON object with:
{
    "is_valid": true or false,
    "reason": "explanation if invalid",
    "violations": ["list of specific violations"]
}

Only reject SQL if it contains actual security threats, not legitimate SELECT query features."""
        
        user_prompt = f"""Validate this SQL statement for security and read-only compliance:

{sql}

Return only the JSON object."""
        
        max_retries = 3
        base_delay = 1.0  # seconds
        
        for attempt in range(max_retries):
            try:
                response = self.llm_client.chat.completions.create(
                    model=self.settings.AZURE_OPENAI_DEPLOYMENT,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=self.settings.LLM_TEMPERATURE,
                    max_tokens=500
                )
                
                response_text = response.choices[0].message.content.strip()
                
                # Parse JSON response
                import json
                validation_result = json.loads(response_text)
                
                logger.info(f"LLM validation result: {validation_result}")
                
                return validation_result
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse LLM validation response as JSON: {e}", exc_info=True)
                # On JSON parse error, fail safe - reject the SQL
                return {
                    'is_valid': False,
                    'reason': 'LLM validation response parsing failed',
                    'violations': ['Invalid validation response format']
                }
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
                        f"Transient error during LLM validation (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay} seconds...",
                        exc_info=True
                    )
                    time.sleep(delay)
                else:
                    # Permanent error or max retries reached
                    logger.error(f"LLM validation error: {e}", exc_info=True)
                    # On error, fail safe - reject the SQL
                    return {
                        'is_valid': False,
                        'reason': 'LLM validation failed due to error',
                        'violations': ['LLM validation error']
                    }
        
        # Should not reach here, but just in case
        logger.error("LLM validation failed: max retries exceeded", exc_info=True)
        return {
            'is_valid': False,
            'reason': 'LLM validation failed after maximum retry attempts',
            'violations': ['Max retries exceeded']
        }
