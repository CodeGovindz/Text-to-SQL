"""
Database plugin for Text-to-SQL Agentic System.

This module provides a Semantic Kernel plugin for executing read-only SQL queries
against Azure SQL Database with result limiting and error handling.
"""

from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import text
import logging
import re

from semantic_kernel.functions import kernel_function
from database.connector import DatabaseConnector
from config.settings import Settings


logger = logging.getLogger(__name__)


@dataclass
class QueryResult:
    """
    Result of a database query execution.
    
    Attributes:
        columns: List of column names in the result set.
        rows: List of dictionaries mapping column names to values.
        row_count: Number of rows returned.
        is_truncated: True if results were limited to MAX_DB_ROWS.
        error: Error message if query execution failed, None otherwise.
    """
    columns: List[str]
    rows: List[Dict[str, Any]]
    row_count: int
    is_truncated: bool
    error: Optional[str] = None


class DatabasePlugin:
    """
    Semantic Kernel plugin for database operations.
    
    Provides native functions for executing read-only SQL queries with
    automatic result limiting, error handling, and structured result formatting.
    """
    
    def __init__(self, connector: DatabaseConnector, settings: Settings):
        """
        Initialize database plugin.
        
        Args:
            connector: DatabaseConnector instance for database access.
            settings: Configuration settings containing MAX_DB_ROWS limit.
        """
        self.connector = connector
        self.settings = settings
        logger.info("DatabasePlugin initialized")
    
    @kernel_function(
        name="execute_query",
        description="Execute read-only SQL query against the database"
    )
    def execute_query(self, sql: str) -> QueryResult:
        """
        Execute SQL query and return structured results.
        
        Executes the provided SQL query using a read-only database session.
        Automatically applies LIMIT 500 if not already present. Converts
        results to a list of dictionaries with column names as keys.
        Implements retry logic with exponential backoff for transient errors.
        
        Args:
            sql: SQL SELECT statement to execute.
            
        Returns:
            QueryResult: Structured query result with columns, rows, metadata, and any errors.
        """
        logger.info(f"Executing query: {sql[:100]}...")  # Log first 100 chars
        
        max_retries = 3
        base_delay = 1.0  # seconds
        
        for attempt in range(max_retries):
            try:
                # Apply LIMIT if not already present
                sql_with_limit = self._apply_limit(sql)
                
                # Get read-only session
                session = self.connector.get_session()
                
                try:
                    # Execute query
                    result = session.execute(text(sql_with_limit))
                    
                    # Fetch results
                    rows_raw = result.fetchall()
                    
                    # Get column names
                    columns = list(result.keys())
                    
                    # Convert rows to list of dictionaries
                    rows = []
                    for row in rows_raw:
                        row_dict = {}
                        for i, column in enumerate(columns):
                            row_dict[column] = row[i]
                        rows.append(row_dict)
                    
                    # Determine if results were truncated
                    row_count = len(rows)
                    is_truncated = row_count >= self.settings.MAX_DB_ROWS
                    
                    logger.info(f"Query executed successfully: {row_count} rows returned")
                    
                    return QueryResult(
                        columns=columns,
                        rows=rows,
                        row_count=row_count,
                        is_truncated=is_truncated,
                        error=None
                    )
                    
                finally:
                    # Always close the session
                    session.close()
                    
            except SQLAlchemyError as e:
                # Check if this is a transient error (timeout, connection issue)
                error_str = str(e).lower()
                is_transient = any(
                    keyword in error_str 
                    for keyword in ['timeout', 'connection', 'network', 'deadlock', 'lock']
                )
                
                if is_transient and attempt < max_retries - 1:
                    # Exponential backoff
                    import time
                    delay = base_delay * (2 ** attempt)
                    logger.warning(
                        f"Transient database error (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay} seconds...",
                        exc_info=True
                    )
                    time.sleep(delay)
                else:
                    # Permanent error or max retries reached
                    error_message = self._sanitize_error(str(e))
                    logger.error(f"Query execution failed: {error_message}", exc_info=True)
                    
                    return QueryResult(
                        columns=[],
                        rows=[],
                        row_count=0,
                        is_truncated=False,
                        error=error_message
                    )
                    
            except Exception as e:
                # Handle unexpected errors
                error_message = f"Unexpected error during query execution: {str(e)}"
                logger.error(error_message, exc_info=True)
                
                return QueryResult(
                    columns=[],
                    rows=[],
                    row_count=0,
                    is_truncated=False,
                    error="An unexpected error occurred while executing the query"
                )
        
        # Should not reach here, but just in case
        logger.error("Query execution failed: max retries exceeded", exc_info=True)
        return QueryResult(
            columns=[],
            rows=[],
            row_count=0,
            is_truncated=False,
            error="Query execution failed after maximum retry attempts"
        )
    
    def _apply_limit(self, sql: str) -> str:
        """
        Apply LIMIT 500 to SQL if not already present.
        
        For T-SQL (SQL Server), checks for TOP clause and adds it if missing.
        
        Args:
            sql: Original SQL query.
            
        Returns:
            str: SQL with TOP clause applied.
        """
        # Remove leading/trailing whitespace
        sql_stripped = sql.strip()
        
        # Check if TOP clause already exists (case-insensitive)
        # Pattern: SELECT TOP n or SELECT TOP (n)
        top_pattern = re.compile(r'^\s*SELECT\s+TOP\s+\(?\d+\)?\s+', re.IGNORECASE)
        
        if top_pattern.search(sql_stripped):
            # TOP clause already present, return as-is
            logger.debug("TOP clause already present in SQL")
            return sql
        
        # Add TOP clause after SELECT
        # Pattern: Match SELECT and capture everything after it
        select_pattern = re.compile(r'^(\s*SELECT\s+)', re.IGNORECASE)
        
        if select_pattern.search(sql_stripped):
            # Insert TOP clause after SELECT
            sql_with_limit = select_pattern.sub(
                f'\\1TOP {self.settings.MAX_DB_ROWS} ',
                sql_stripped,
                count=1
            )
            logger.debug(f"Added TOP {self.settings.MAX_DB_ROWS} clause to SQL")
            return sql_with_limit
        else:
            # SQL doesn't start with SELECT (shouldn't happen after validation)
            logger.warning("SQL does not start with SELECT, returning as-is")
            return sql
    
    def _sanitize_error(self, error_message: str) -> str:
        """
        Sanitize database error message for user display.
        
        Removes internal details like file paths, connection strings,
        and other sensitive information while preserving useful error context.
        
        Args:
            error_message: Raw error message from database.
            
        Returns:
            str: Sanitized error message safe for user display.
        """
        # Common database error patterns to simplify
        error_patterns = {
            r'\(pyodbc\..*?\)': '',  # Remove pyodbc exception types
            r'\[SQL Server\]': '',   # Remove SQL Server prefix
            r'\[Microsoft\]\[ODBC Driver.*?\]': '',  # Remove ODBC driver info
            r'connection string.*?(?=\n|$)': 'connection error',  # Hide connection details
        }
        
        sanitized = error_message
        for pattern, replacement in error_patterns.items():
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
        
        # Trim excessive whitespace
        sanitized = ' '.join(sanitized.split())
        
        # If error is too long, truncate it
        max_length = 500
        if len(sanitized) > max_length:
            sanitized = sanitized[:max_length] + "..."
        
        return sanitized.strip()
