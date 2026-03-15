"""
Schema extraction module for Text-to-SQL Agentic System.

This module extracts complete database schema information from INFORMATION_SCHEMA
and formats it for embedding and vector search.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import logging

from database.connector import DatabaseConnector


logger = logging.getLogger(__name__)

# Module-level cache for schema
_schema_cache = None


class SchemaExtractionError(Exception):
    """Raised when schema extraction fails."""
    pass


@dataclass
class ColumnInfo:
    """Database column metadata."""
    name: str
    data_type: str
    is_nullable: bool


@dataclass
class ForeignKeyInfo:
    """Foreign key relationship."""
    column: str
    referenced_table: str
    referenced_column: str


@dataclass
class TableSchema:
    """Complete table schema."""
    table_name: str
    columns: List[ColumnInfo]
    primary_keys: List[str]
    foreign_keys: List[ForeignKeyInfo]


class SchemaExtractor:
    """
    Extracts complete database schema from INFORMATION_SCHEMA.
    
    Queries INFORMATION_SCHEMA to retrieve table names, column names, data types,
    primary keys, and foreign keys. Formats schema as structured text for embedding.
    Caches extracted schema for application lifetime.
    """
    
    def __init__(self, connector: DatabaseConnector):
        """
        Initialize schema extractor with database connector.
        
        Args:
            connector: DatabaseConnector instance for database access.
        """
        self.connector = connector
        self._schema_cache: Optional[Dict[str, TableSchema]] = None
        self._target_tables = ['customers', 'orders', 'products']
    
    def extract_schema(self) -> Dict[str, TableSchema]:
        """
        Extract schema for all target tables (customers, orders, products).
        
        Queries INFORMATION_SCHEMA to retrieve complete schema information
        including columns, data types, primary keys, and foreign keys.
        Results are cached for application lifetime.
        
        Returns:
            Dict[str, TableSchema]: Dictionary mapping table names to TableSchema objects.
            
        Raises:
            SchemaExtractionError: If schema extraction fails.
            
        Validates: Requirements 3.1, 3.2, 3.5
        """
        # Return cached schema if available
        if self._schema_cache is not None:
            logger.info("Returning cached schema")
            return self._schema_cache
        
        logger.info("Extracting database schema...")
        
        try:
            schemas = {}
            
            for table_name in self._target_tables:
                logger.info(f"Extracting schema for table: {table_name}")
                
                # Extract columns
                columns = self._extract_columns(table_name)
                
                # Extract primary keys
                primary_keys = self._extract_primary_keys(table_name)
                
                # Extract foreign keys
                foreign_keys = self._extract_foreign_keys(table_name)
                
                # Create TableSchema object
                table_schema = TableSchema(
                    table_name=table_name,
                    columns=columns,
                    primary_keys=primary_keys,
                    foreign_keys=foreign_keys
                )
                
                schemas[table_name] = table_schema
                logger.info(f"Successfully extracted schema for {table_name}")
            
            # Cache the extracted schema
            self._schema_cache = schemas
            logger.info(f"Schema extraction complete. Extracted {len(schemas)} tables.")
            
            return schemas
            
        except Exception as e:
            logger.error(f"Schema extraction failed: {str(e)}")
            raise SchemaExtractionError(
                "Failed to extract database schema. Please verify database permissions."
            ) from e
    
    def _extract_columns(self, table_name: str) -> List[ColumnInfo]:
        """
        Extract column information for a table.
        
        Args:
            table_name: Name of the table.
            
        Returns:
            List[ColumnInfo]: List of column information.
            
        Raises:
            SchemaExtractionError: If column extraction fails.
        """
        query = text("""
            SELECT 
                COLUMN_NAME,
                DATA_TYPE,
                IS_NULLABLE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_NAME = :table_name
            ORDER BY ORDINAL_POSITION
        """)
        
        try:
            with self.connector.get_session() as session:
                result = session.execute(query, {"table_name": table_name})
                columns = []
                
                for row in result:
                    column = ColumnInfo(
                        name=row[0],
                        data_type=row[1],
                        is_nullable=(row[2] == 'YES')
                    )
                    columns.append(column)
                
                return columns
        except Exception as e:
            logger.error(f"Failed to extract columns for table {table_name}: {e}", exc_info=True)
            raise SchemaExtractionError(f"Failed to extract columns for table {table_name}") from e
    
    def _extract_primary_keys(self, table_name: str) -> List[str]:
        """
        Extract primary key columns for a table.
        
        Args:
            table_name: Name of the table.
            
        Returns:
            List[str]: List of primary key column names.
            
        Raises:
            SchemaExtractionError: If primary key extraction fails.
        """
        query = text("""
            SELECT COLUMN_NAME
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_NAME = :table_name
            AND CONSTRAINT_NAME LIKE 'PK_%'
            ORDER BY ORDINAL_POSITION
        """)
        
        try:
            with self.connector.get_session() as session:
                result = session.execute(query, {"table_name": table_name})
                primary_keys = [row[0] for row in result]
                return primary_keys
        except Exception as e:
            logger.error(f"Failed to extract primary keys for table {table_name}: {e}", exc_info=True)
            raise SchemaExtractionError(f"Failed to extract primary keys for table {table_name}") from e
    
    def _extract_foreign_keys(self, table_name: str) -> List[ForeignKeyInfo]:
        """
        Extract foreign key relationships for a table.
        
        Args:
            table_name: Name of the table.
            
        Returns:
            List[ForeignKeyInfo]: List of foreign key relationships.
            
        Raises:
            SchemaExtractionError: If foreign key extraction fails.
        """
        query = text("""
            SELECT 
                kcu.COLUMN_NAME,
                ccu.TABLE_NAME AS REFERENCED_TABLE,
                ccu.COLUMN_NAME AS REFERENCED_COLUMN
            FROM INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS rc
            INNER JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
                ON rc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
            INNER JOIN INFORMATION_SCHEMA.CONSTRAINT_COLUMN_USAGE ccu
                ON rc.UNIQUE_CONSTRAINT_NAME = ccu.CONSTRAINT_NAME
            WHERE kcu.TABLE_NAME = :table_name
        """)
        
        try:
            with self.connector.get_session() as session:
                result = session.execute(query, {"table_name": table_name})
                foreign_keys = []
                
                for row in result:
                    fk = ForeignKeyInfo(
                        column=row[0],
                        referenced_table=row[1],
                        referenced_column=row[2]
                    )
                    foreign_keys.append(fk)
                
                return foreign_keys
        except Exception as e:
            logger.error(f"Failed to extract foreign keys for table {table_name}: {e}", exc_info=True)
            raise SchemaExtractionError(f"Failed to extract foreign keys for table {table_name}") from e
    
    def format_table_schema(self, table: TableSchema) -> str:
        """
        Format single table schema as structured text for embedding.
        
        Formats schema information including table name, columns with data types,
        primary keys, and foreign keys into a structured text representation
        suitable for embedding and vector search.
        
        Args:
            table: TableSchema object to format.
            
        Returns:
            str: Formatted schema text.
            
        Validates: Requirements 3.3
        """
        # Start with table name
        formatted = f"Table: {table.table_name}\n"
        
        # Add columns with data types
        column_strs = []
        for col in table.columns:
            nullable = "NULL" if col.is_nullable else "NOT NULL"
            column_strs.append(f"{col.name} ({col.data_type}, {nullable})")
        
        formatted += f"Columns: {', '.join(column_strs)}\n"
        
        # Add primary keys
        if table.primary_keys:
            formatted += f"Primary Key: {', '.join(table.primary_keys)}\n"
        else:
            formatted += "Primary Key: None\n"
        
        # Add foreign keys
        if table.foreign_keys:
            fk_strs = []
            for fk in table.foreign_keys:
                fk_strs.append(
                    f"{fk.column} -> {fk.referenced_table}.{fk.referenced_column}"
                )
            formatted += f"Foreign Keys: {', '.join(fk_strs)}\n"
        else:
            formatted += "Foreign Keys: None\n"
        
        return formatted.strip()


def get_full_schema(connector: DatabaseConnector) -> dict:
    """
    Get complete schema with sample rows. Uses module-level cache.
    
    Returns dict with structure:
    {
        "table_name": {
            "columns": [{"name": "col", "type": "int", "nullable": False}, ...],
            "sample_rows": [{...}, {...}, {...}]
        }
    }
    
    Args:
        connector: DatabaseConnector instance
        
    Returns:
        dict: Complete schema with sample rows
    """
    global _schema_cache
    
    if _schema_cache is not None:
        logger.info("Returning cached full schema")
        return _schema_cache
    
    logger.info("Building full schema with sample rows...")
    
    try:
        schema_dict = {}
        
        # Query INFORMATION_SCHEMA for all columns
        sql = text("""
            SELECT 
                TABLE_NAME,
                COLUMN_NAME,
                DATA_TYPE,
                IS_NULLABLE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'dbo'
            AND TABLE_NAME IN ('customers', 'orders', 'products')
            ORDER BY TABLE_NAME, ORDINAL_POSITION
        """)
        
        with connector.get_session() as session:
            result = session.execute(sql)
            
            # Group by table
            current_table = None
            columns = []
            
            for row in result:
                table_name = row[0]
                column_name = row[1]
                data_type = row[2]
                is_nullable = (row[3] == 'YES')
                
                if current_table != table_name:
                    # Save previous table
                    if current_table:
                        schema_dict[current_table] = {"columns": columns, "sample_rows": []}
                    
                    # Start new table
                    current_table = table_name
                    columns = []
                
                columns.append({
                    "name": column_name,
                    "type": data_type,
                    "nullable": is_nullable
                })
            
            # Save last table
            if current_table:
                schema_dict[current_table] = {"columns": columns, "sample_rows": []}
        
        # Fetch sample rows for each table
        for table_name in schema_dict.keys():
            sample_sql = text(f"SELECT TOP 3 * FROM {table_name}")
            
            with connector.get_session() as session:
                result = session.execute(sample_sql)
                column_names = list(result.keys())
                
                sample_rows = []
                for row in result:
                    row_dict = {}
                    for i, col_name in enumerate(column_names):
                        value = row[i]
                        # Convert datetime to string for JSON serialization
                        if hasattr(value, 'isoformat'):
                            value = value.isoformat()
                        row_dict[col_name] = value
                    sample_rows.append(row_dict)
                
                schema_dict[table_name]["sample_rows"] = sample_rows
        
        # Cache the result
        _schema_cache = schema_dict
        logger.info(f"Full schema cached: {len(schema_dict)} tables with sample rows")
        
        return schema_dict
        
    except Exception as e:
        logger.error(f"Failed to build full schema: {str(e)}")
        raise


def get_sample_rows(connector: DatabaseConnector, table_name: str, n: int = 2) -> list:
    """
    Get sample rows for a specific table.
    
    Args:
        connector: DatabaseConnector instance
        table_name: Name of the table
        n: Number of sample rows to return
        
    Returns:
        list: Sample rows as dictionaries
    """
    schema = get_full_schema(connector)
    return schema.get(table_name, {}).get("sample_rows", [])[:n]
